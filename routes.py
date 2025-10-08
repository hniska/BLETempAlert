from fasthtml.common import (
    Div, Button, Form, Label, Input, Select, Option, Link,
    H2, H3, H4, P, Main, Section, Article, Script, Audio, Dialog, Titled, StreamingResponse
)
from typing import Optional
import asyncio
import json
from datetime import datetime
import logging

from starlette.responses import StreamingResponse

from state_manager import state, SensorManager, AlertManager
from device_utils import TEST_MODE as GLOBAL_TEST_MODE
from ui_components import (
    temp_monitor_ui, dual_temp_monitor_ui, dual_temp_displays_content,
    device_connection_ui, monitoring_controls, status_dialog, maximize_controls,
    dual_sensor_mode_controls, notification_controls, single_target_temp_form,
    dual_target_temp_form, dual_sensor_connection_ui, dual_monitoring_controls,
    multi_sensor_grid_ui, sensor_management_ui, alert_audio_elements,
    alert_dialog
)
from device_utils import create_ble_device, safe_scan, safe_connect
from monitoring import monitor_temperature, monitor_dual_sensors, monitor_sensors

logger = logging.getLogger(__name__)

def sse_message(content) -> str:
    """Convert FastHTML content to SSE message format"""
    if hasattr(content, '__html__'):
        # FastHTML component with __html__ method
        html_str = str(content.__html__())
    elif hasattr(content, '__str__'):
        # String or object with string representation
        html_str = str(content)
    else:
        # Fallback to string conversion
        html_str = str(content)
    
    return format_sse_event("message", html_str)

def format_sse_event(event: str, data: str) -> str:
    """Format a server-sent event according to the SSE spec with proper chunked encoding"""
    if not isinstance(data, str):
        data = str(data)

    payload_lines = data.splitlines()
    if not payload_lines:
        payload_lines = [""]

    message = [f"event: {event}"]
    message.extend(f"data: {line}" for line in payload_lines)
    message.append(f"id: {datetime.now().timestamp()}")
    message.append("retry: 15000")  # Optional retry interval
    message.extend(["", ""])  # Blank line to indicate the end of the message

    return "\n".join(message)

def render_dual_monitoring_section(sensor_manager: Optional[SensorManager]) -> Div:
    """Render the dual monitoring controls along with current status"""
    monitoring_active = bool(getattr(state, 'dual_monitoring', False))
    has_required_sensors = (
        sensor_manager is not None
        and len(sensor_manager.state.get_connected_sensors()) >= 2
    )

    if monitoring_active and has_required_sensors:
        status_body = dual_temp_monitor_ui(
            sensor1_temp=sensor_manager.state.current_temps.get("sensor_1"),
            sensor1_target=sensor_manager.state.target_temps.get("sensor_1"),
            sensor2_temp=sensor_manager.state.current_temps.get("sensor_2"),
            sensor2_target=sensor_manager.state.target_temps.get("sensor_2"),
            sensor1_name=sensor_manager.state.sensor_names.get("sensor_1", "Sensor 1"),
            sensor2_name=sensor_manager.state.sensor_names.get("sensor_2", "Sensor 2")
        )
    else:
        if not has_required_sensors:
            message = "Need to connect at least two sensors to start monitoring."
        else:
            message = "Dual monitoring is stopped. Start monitoring to view live temperatures."
        status_body = P(message)

    return Div(
        dual_monitoring_controls(monitoring_active=monitoring_active and has_required_sensors),
        Div(
            status_body,
            cls="card",
            id="dual-monitoring-status"
        ),
        id="dual-monitoring-container"
    )


async def get_dual_sensor_page():
    """Dual sensor page route"""
    # Initialize sensor manager if not already done
    if state.sensor_manager is None:
        state.sensor_manager = SensorManager()
        state.alert_manager = AlertManager()
    
    # Get current sensor state
    sensor_manager = state.sensor_manager
    
    # Get current temperatures
    sensor1_temp = sensor_manager.state.current_temps.get("sensor_1")
    sensor2_temp = sensor_manager.state.current_temps.get("sensor_2") 
    sensor1_target = sensor_manager.state.target_temps.get("sensor_1", 25.0)
    sensor2_target = sensor_manager.state.target_temps.get("sensor_2", 30.0)
    sensor1_name = sensor_manager.state.sensor_names.get("sensor_1", "Sensor 1")
    sensor2_name = sensor_manager.state.sensor_names.get("sensor_2", "Sensor 2")
    
    return Titled(
        "Temperature Monitor - Dual Sensor Mode",
        Link(rel="stylesheet", href="/static/css/style.css"),
        Script(src="https://unpkg.com/htmx.org@1.9.6"),
        Script(src="https://unpkg.com/htmx-ext-sse@2.2.1/sse.js"),
        *alert_audio_elements(),
        alert_dialog(),
        Main(
            Section(
                H2("Dual Sensor Temperature Monitor"),
                
                # Mode toggle
                dual_sensor_mode_controls(),
                
                # Dual sensor connection UI
                Div(
                    dual_sensor_connection_ui(state.found_devices, sensor_manager),
                    id="dual-sensor-container"
                ),

                # Enhanced monitoring controls and display
                render_dual_monitoring_section(sensor_manager),
                notification_controls(state.notifications_enabled),
                
                cls="container"
            )
        ),
        Script(src="/static/js/main.js")
    )

def register_routes(rt):
    @rt("/")
    async def get(session, test: bool = False, no_dialogs: bool = False):
        """Main page route"""
        
        # Check if dual sensor mode is enabled
        if state.dual_sensor_mode:
            return await get_dual_sensor_page()
        
        device_list_content = device_connection_ui(
            state.found_devices,
            state.temp_sensor,
            state.connected_device_index
        )

        test_mode_active = bool(test) or GLOBAL_TEST_MODE
        return Titled(
            "Temperature Monitor",
            Link(rel="stylesheet", href="/static/css/style.css"),
            Script(src="https://unpkg.com/htmx.org@1.9.6"),
            Script(src="https://unpkg.com/htmx-ext-sse@2.2.1/sse.js"),
            *alert_audio_elements(),
            alert_dialog(),
            Main(
                Section(
                    device_list_content,
                    Div(
                        # Temperature display with SSE updates
                        Div(
                            Div( 
                                Article(  # Wrap the UI in Article to match SSE updates
                                    temp_monitor_ui(
                                        state.current_temp,
                                        state.target_temp,
                                        state.last_update,
                                        state.error_message
                                    )
                                )
                            ),
                            id="temperature-display",
                            cls="margin-bottom",
                            sse_swap="message"
                        ),
                        # Hidden div to listen for ui-alert events via htmx-sse
                        Div(
                            id="alert-receiver",
                            style="display:none;",
                            sse_swap="ui-alert"
                        ),
                        hx_ext="sse",
                        sse_connect="/temperature-stream",
                    ),
                    # Add maximize control before notifications
                    maximize_controls(),
                    dual_sensor_mode_controls(),
                    notification_controls(state.notifications_enabled),
                    single_target_temp_form(),
                    monitoring_controls(),
                    cls="controls-container",
                ),
                cls="container"
            ),
            # Add back the alert handling JavaScript
            Script(src="/static/js/main.js"),
            Script(f"window.TEST = {{ enabled: {str(test_mode_active).lower()}, noBlockingDialogs: {str(bool(no_dialogs) and test_mode_active).lower()} }};") if test_mode_active else ""
        )


    @rt("/scan")
    async def post(session=None):
        """Handle device scanning"""
        logger.info("Starting device scan")
        try:
            state.temp_sensor = await create_ble_device()
            found_devices = await safe_scan(state.temp_sensor)
            
            # Even if no devices found, we'll still show the UI structure
            state.found_devices = found_devices
            logger.info(f"Found {len(found_devices)} devices: {[device.name for device in found_devices]}")
            
            # Add toast for scan results
            if found_devices:
                logger.info("Action completed")
            else:
                logger.info("Action completed")
                
            return device_connection_ui(found_devices)
            
        except Exception as e:
            error_msg = f"Error during device scan: {str(e)}"
            logger.error(error_msg, exc_info=True)
            logger.info("Action completed")
            return device_connection_ui([])

    @rt("/connect")
    async def post(device_index: Optional[str] = None, session=None):
        """Handle device connection with proper cleanup"""
        logger.info(f"Connect endpoint called with device_index: {device_index}")
        
        try:
            if device_index is None:
                msg = "No device selected"
                logger.warning(msg)
                logger.info("Action completed")
                return device_connection_ui(state.found_devices)
                
            device_idx = int(device_index)
            if device_idx >= len(state.found_devices):
                msg = f"Invalid device index: {device_idx}"
                logger.error(msg)
                logger.info("Action completed")
                return device_connection_ui(state.found_devices)
                
            device = state.found_devices[device_idx]
            logger.info(f"Attempting to connect to device: {device.name}")
            temp_sensor = await create_ble_device()
            logger.debug(f"Created new device instance: {temp_sensor}")
            
            connected_device = await safe_connect(device)
            logger.debug(f"Connection attempt result: {connected_device}")
            
            if connected_device:
                logger.info(f"Successfully connected to device: {device.name}")
                await state.set_connected_device(connected_device, device_idx)
                logger.info("Action completed")
                return device_connection_ui(
                    state.found_devices,
                    connected_device,
                    device_idx
                )
            else:
                msg = f"Failed to connect to device: {device.name}"
                logger.error(msg)
                logger.info("Action completed")
                return device_connection_ui(state.found_devices)
                
        except Exception as e:
            error_msg = f"Error connecting: {str(e)}"
            logger.error(error_msg, exc_info=True)
            logger.info("Action completed")
            return device_connection_ui(state.found_devices)

    @rt("/disconnect")
    async def post(session=None):
        """Handle device disconnection"""
        logger.info("Disconnecting device")
        try:
            await state.disconnect_current_device()
            logger.info("Device disconnected successfully")
            logger.info("Action completed")
            return device_connection_ui(state.found_devices)
        except Exception as e:
            error_msg = f"Error disconnecting device: {str(e)}"
            logger.error(error_msg, exc_info=True)
            logger.info("Action completed")
            return device_connection_ui(state.found_devices)

    @rt("/sensors/{sensor_id}/connect")
    async def post(sensor_id: str, device_index: Optional[str] = None, session=None):
        """Connect a specific sensor by ID"""
        logger.info(f"Connecting sensor {sensor_id} to device index {device_index}")

        try:
            # Extract device index from form data if not provided directly
            if device_index is None:
                logger.warning("No device index provided")
            else:
                device_idx = int(device_index)
                if device_idx >= len(state.found_devices):
                    logger.error(f"Invalid device index: {device_idx}")
                else:
                    device = state.found_devices[device_idx]
                    logger.info(f"Connecting sensor {sensor_id} to device: {device.name}")

                    # Connect the device
                    connected_device = await safe_connect(device)

                    if connected_device:
                        # Add to sensor state
                        state.sensor_state.sensors[sensor_id] = connected_device
                        state.sensor_state.set_connection_state(sensor_id, "connected")

                        # Update sensor name if not already set
                        if sensor_id not in state.sensor_state.sensor_names or state.sensor_state.sensor_names[sensor_id] == sensor_id:
                            state.sensor_state.sensor_names[sensor_id] = device.name

                        logger.info(f"Successfully connected sensor {sensor_id}")

        except Exception as e:
            error_msg = f"Error connecting sensor {sensor_id}: {str(e)}"
            logger.error(error_msg, exc_info=True)

        # Return updated sensor management UI
        sensors = [
            {
                'sensor_id': sid,
                'name': state.sensor_state.sensor_names.get(sid, sid),
                'target_temp': state.sensor_state.target_temps.get(sid, 25.0),
                'connected': state.sensor_state.is_sensor_connected(sid)
            }
            for sid in state.sensor_state.sensors.keys()
        ]
        return sensor_management_ui(sensors, state.found_devices)

    @rt("/sensors/{sensor_id}/disconnect")
    async def post(sensor_id: str, session=None):
        """Disconnect a specific sensor"""
        logger.info(f"Disconnecting sensor {sensor_id}")

        try:
            sensor = state.sensor_state.sensors.get(sensor_id)
            if sensor:
                await sensor.disconnect()
                state.sensor_state.sensors[sensor_id] = None
                state.sensor_state.set_connection_state(sensor_id, "disconnected")
                logger.info(f"Disconnected sensor {sensor_id}")

        except Exception as e:
            error_msg = f"Error disconnecting sensor {sensor_id}: {str(e)}"
            logger.error(error_msg, exc_info=True)

        # Return updated sensor management UI
        sensors = [
            {
                'sensor_id': sid,
                'name': state.sensor_state.sensor_names.get(sid, sid),
                'target_temp': state.sensor_state.target_temps.get(sid, 25.0),
                'connected': state.sensor_state.is_sensor_connected(sid)
            }
            for sid in state.sensor_state.sensors.keys()
        ]
        return sensor_management_ui(sensors, state.found_devices)

    @rt("/sensors/{sensor_id}/target")
    async def post(sensor_id: str, target_temp: float, session=None):
        """Set target temperature for a specific sensor"""
        logger.info(f"Setting target for sensor {sensor_id}: {target_temp}°C")

        try:
            state.sensor_state.target_temps[sensor_id] = target_temp
            logger.info(f"Target temperature set for {sensor_id}: {target_temp}°C")

        except Exception as e:
            error_msg = f"Error setting target for sensor {sensor_id}: {str(e)}"
            logger.error(error_msg, exc_info=True)

        # Return updated sensor management UI
        sensors = [
            {
                'sensor_id': sid,
                'name': state.sensor_state.sensor_names.get(sid, sid),
                'target_temp': state.sensor_state.target_temps.get(sid, 25.0),
                'connected': state.sensor_state.is_sensor_connected(sid)
            }
            for sid in state.sensor_state.sensors.keys()
        ]
        return sensor_management_ui(sensors, state.found_devices)

    @rt("/sensors/add")
    async def post(sensor_name: Optional[str] = None, target_temp: Optional[float] = None, session=None):
        """Add a new sensor slot to the system"""
        logger.info(f"Adding new sensor: {sensor_name}")

        try:
            # Generate sensor ID
            existing_ids = list(state.sensor_state.sensors.keys())
            sensor_num = len([s for s in existing_ids if s.startswith("sensor_")]) + 1
            sensor_id = f"sensor_{sensor_num}"

            # Add sensor to state
            state.sensor_state.add_sensor(
                sensor_id=sensor_id,
                name=sensor_name or f"Sensor {sensor_num}",
                target_temp=target_temp or 25.0
            )

            logger.info(f"Added sensor {sensor_id}")

        except Exception as e:
            error_msg = f"Error adding sensor: {str(e)}"
            logger.error(error_msg, exc_info=True)

        # Return updated sensor management UI
        sensors = [
            {
                'sensor_id': sid,
                'name': state.sensor_state.sensor_names.get(sid, sid),
                'target_temp': state.sensor_state.target_temps.get(sid, 25.0),
                'connected': state.sensor_state.is_sensor_connected(sid)
            }
            for sid in state.sensor_state.sensors.keys()
        ]
        return sensor_management_ui(sensors, state.found_devices)

    @rt("/sensors/{sensor_id}/remove")
    async def post(sensor_id: str, session=None):
        """Remove a sensor from the system"""
        logger.info(f"Removing sensor {sensor_id}")

        try:
            # Don't allow removing "main" sensor
            if sensor_id == "main":
                logger.warning("Cannot remove main sensor")
            else:
                # Disconnect if connected
                sensor = state.sensor_state.sensors.get(sensor_id)
                if sensor:
                    await sensor.disconnect()

                # Remove from state
                state.sensor_state.remove_sensor(sensor_id)

                logger.info(f"Removed sensor {sensor_id}")

        except Exception as e:
            error_msg = f"Error removing sensor {sensor_id}: {str(e)}"
            logger.error(error_msg, exc_info=True)

        # Return updated sensor management UI
        sensors = [
            {
                'sensor_id': sid,
                'name': state.sensor_state.sensor_names.get(sid, sid),
                'target_temp': state.sensor_state.target_temps.get(sid, 25.0),
                'connected': state.sensor_state.is_sensor_connected(sid)
            }
            for sid in state.sensor_state.sensors.keys()
        ]
        return sensor_management_ui(sensors, state.found_devices)

    @rt("/sensors/manage")
    async def get(session=None):
        """Display sensor management page"""
        sensors = [
            {
                'sensor_id': sid,
                'name': state.sensor_state.sensor_names.get(sid, sid),
                'target_temp': state.sensor_state.target_temps.get(sid, 25.0),
                'connected': state.sensor_state.is_sensor_connected(sid)
            }
            for sid in state.sensor_state.sensors.keys()
        ]
        return sensor_management_ui(sensors, state.found_devices)

    @rt("/set-target")
    async def post(target_temp: float):
        """Handle setting target temperature"""
        logger.info(f"Setting target temperature to {target_temp}°C")
        state.target_temp = target_temp
        return Article(
            temp_monitor_ui(state.current_temp, state.target_temp, state.last_update)
        )


    @rt("/toggle-monitoring")
    async def post(session=None):
        """Handle toggling monitoring state"""
        async with state.lock:
            if not state.monitoring:
                # Check if any sensors are connected
                connected_sensors = state.sensor_state.get_connected_sensors()
                if not connected_sensors:
                    logger.warning("No sensors connected")
                    logger.info("Action completed")
                    return monitoring_controls()

                state.monitoring = True
                # Use unified monitoring function
                monitoring_task = asyncio.create_task(monitor_sensors())
                state.add_task(monitoring_task)
                logger.info(f"Started monitoring for {len(connected_sensors)} sensor(s)")
                logger.info("Action completed")
            else:
                state.monitoring = False
                logger.info("Stopped monitoring")
                logger.info("Action completed")

            return monitoring_controls()

    @rt("/temperature-stream")
    async def get():
        """Server-sent events endpoint for real temperature updates"""
        logger.info("Real temperature SSE endpoint called")
        
        async def real_event_generator():
            last_temp = None
            logger.info("Real event generator starting")

            try:
                while not state._shutdown_event.is_set():
                    try:
                        if state.monitoring:
                            # Create local copies under lock to prevent resource leaks
                            async with state.lock:
                                current_temp = state.current_temp
                                target_temp = state.target_temp
                                last_update = state.last_update
                                error_msg = state.error_message

                            logger.info(f"Current temp: {current_temp}°C {last_update} {error_msg}")

                            # Generate the updated display HTML outside the lock
                            display = temp_monitor_ui(
                                current_temp=current_temp,
                                target_temp=target_temp,
                                last_update=last_update,
                                error_message=error_msg
                            )

                            # Convert the display to HTML FT component
                            html_content = Article(display)

                            # Check for UI alerts
                            if state.ui_alert:
                                alert_info = state.ui_alert
                                state.ui_alert = None  # Clear the alert
                                logger.info(f"Emitting ui-alert: {alert_info}")
                                yield format_sse_event(
                                    "ui-alert",
                                    json.dumps(alert_info)
                                )

                            yield sse_message(html_content)
                        else:
                            # Send idle frame when monitoring is stopped
                            idle_display = temp_monitor_ui(
                                current_temp=None,
                                target_temp=state.target_temp,
                                last_update=None,
                                error_message=None
                            )
                            yield sse_message(Article(idle_display))
                            await asyncio.sleep(2)
                            continue

                        await asyncio.sleep(2)

                    except asyncio.CancelledError:
                        logger.info("Real generator cancelled")
                        break
                    except Exception as e:
                        logger.error(f"Error in real generator: {str(e)}", exc_info=True)
                        yield sse_message(f"Error: {str(e)}")
                        continue
            finally:
                logger.info("Real event generator stopped")

        return StreamingResponse(real_event_generator(), media_type="text/event-stream")

    @rt("/test-temperature-stream")
    async def get():
        """Test SSE endpoint that generates dummy temperature values"""
        logger.info("Test SSE endpoint called")
        
        async def test_event_generator():
            import math
            temp = 20.0
            counter = 0
            
            try:
                while not state._shutdown_event.is_set():
                    try:
                        # Generate a sine wave temperature pattern
                        current_temp = temp + 2 * math.sin(counter / 10)
                        current_time = datetime.now()
                        
                        async with state.lock:
                            # Update state
                            state.current_temp = current_temp
                            state.last_update = current_time
                            
                            # Generate the updated display HTML
                            display = temp_monitor_ui(
                                current_temp=current_temp,
                                target_temp=state.target_temp,
                                last_update=current_time,
                                error_message=None
                            )
                            
                            # Convert the display to HTML FT component
                            html_content = Article(display)

                            # Log the HTML content for debugging
                            logger.debug(f"Generated HTML content: {html_content}")
                            
                            # Send the HTML content as SSE message
                            yield sse_message(html_content)
                        
                        counter += 1
                        await asyncio.sleep(1)
                        
                    except asyncio.CancelledError:
                        logger.info("Test generator cancelled")
                        break
                    except Exception as e:
                        logger.error(f"Error in test generator: {str(e)}", exc_info=True)
                        yield sse_message(f"Error: {str(e)}")
                        continue
            finally:
                logger.info("Test event generator stopped")
                # Ensure we clean up properly

        return StreamingResponse(test_event_generator(), media_type="text/event-stream")

    @rt("/sensors/stream")
    async def get():
        """Multi-sensor SSE endpoint for all connected sensors"""
        logger.info("Multi-sensor SSE endpoint called")

        async def sensor_stream_generator():
            logger.info("Multi-sensor stream generator starting")

            try:
                while state.monitoring and not state._shutdown_event.is_set():
                    try:
                        # Get all connected sensors
                        connected_sensors = state.sensor_state.get_connected_sensors()

                        if not connected_sensors:
                            yield sse_message(Div("No sensors connected", cls="card"))
                            await asyncio.sleep(2)
                            continue

                        # Build sensor data for UI
                        sensor_data = []
                        for sensor_id in connected_sensors:
                            current_temp = state.sensor_state.current_temps.get(sensor_id)
                            target_temp = state.sensor_state.target_temps.get(sensor_id)
                            sensor_name = state.sensor_state.sensor_names.get(sensor_id, sensor_id)
                            last_update = state.sensor_state.last_updates.get(sensor_id)

                            sensor_data.append({
                                'sensor_id': sensor_id,
                                'name': sensor_name,
                                'current_temp': current_temp,
                                'target_temp': target_temp,
                                'last_update': last_update
                            })

                        # Generate UI based on sensor count (adaptive)
                        display = multi_sensor_grid_ui(sensor_data)
                        html_content = Article(display)

                        # Check for UI alerts
                        if state.ui_alert:
                            alert_info = state.ui_alert
                            state.ui_alert = None  # Clear the alert
                            logger.info(f"Emitting ui-alert: {alert_info}")
                            yield format_sse_event("ui-alert", json.dumps(alert_info))

                        yield sse_message(html_content)
                        await asyncio.sleep(2)

                    except asyncio.CancelledError:
                        logger.info("Multi-sensor stream cancelled")
                        break
                    except Exception as e:
                        logger.error(f"Error in multi-sensor stream: {str(e)}", exc_info=True)
                        yield sse_message(Div(f"Error: {str(e)}", cls="card"))
                        continue
            finally:
                logger.info("Multi-sensor stream stopped")

        return StreamingResponse(sensor_stream_generator(), media_type="text/event-stream")

    @rt("/dual-temperature-stream")
    async def get():
        """SSE endpoint for dual sensor temperature updates"""
        logger.info("Dual sensor SSE endpoint called")

        async def dual_event_generator():
            try:
                while not state._shutdown_event.is_set():
                    try:
                        if (state.sensor_manager and
                            hasattr(state, 'dual_monitoring') and state.dual_monitoring):

                            async with state.lock:
                                sensor_1_temp = state.sensor_manager.state.current_temps.get("sensor_1")
                                sensor_2_temp = state.sensor_manager.state.current_temps.get("sensor_2")
                                sensor_1_target = state.sensor_manager.state.target_temps.get("sensor_1")
                                sensor_2_target = state.sensor_manager.state.target_temps.get("sensor_2")

                            # Generate updated temperature displays (just the grid, not the full component)
                            html_content = dual_temp_displays_content(
                                sensor1_temp=sensor_1_temp,
                                sensor1_target=sensor_1_target,
                                sensor2_temp=sensor_2_temp,
                                sensor2_target=sensor_2_target,
                            )

                            # Check for UI alerts
                            if state.ui_alert:
                                alert_info = state.ui_alert
                                state.ui_alert = None
                                logger.info(f"Emitting ui-alert (dual): {alert_info}")
                                yield format_sse_event("ui-alert", json.dumps(alert_info))

                            yield sse_message(html_content)
                        else:
                            # Send idle frame when monitoring is stopped
                            idle_content = dual_temp_displays_content(None, None, None, None)
                            yield sse_message(idle_content)
                            await asyncio.sleep(2)
                            continue

                        await asyncio.sleep(1)

                    except asyncio.CancelledError:
                        logger.info("Dual sensor generator cancelled")
                        break
                    except Exception as e:
                        logger.error(f"Error in dual sensor generator: {str(e)}", exc_info=True)
                        yield sse_message(f"Error: {str(e)}")
                        continue
            finally:
                logger.info("Dual sensor event generator stopped")

        return StreamingResponse(dual_event_generator(), media_type="text/event-stream")

    @rt("/toggle-notifications")
    async def post(notifications_enabled: Optional[str] = None):
        """Handle toggling notifications"""
        # Convert string form value to boolean
        enabled = notifications_enabled == "on"
        logger.info(f"Toggling notifications: {enabled} (raw value: {notifications_enabled})")
        
        try:
            # Update both state and config
            state.notifications_enabled = enabled
            state.config_manager.update_ntfy_config(enabled=enabled)
            logger.info(f"Updated notification state: {state.notifications_enabled}")
            return ""  # Empty response as we're using hx-swap="none"
        except Exception as e:
            logger.error(f"Error toggling notifications: {e}", exc_info=True)
            return "Error updating notification settings"

    @rt("/status-stream")
    async def get():
        async def status_generator():
            while True:
                status = {
                    "message": state.error_message,
                    "type": "error" if state.error_message else "info",
                    "connection": state.temp_sensor is not None
                }
                yield sse_message(status_dialog())
                await asyncio.sleep(1)
        return StreamingResponse(status_generator(), media_type="text/event-stream")

    @rt("/toggle-maximize")
    async def post(maximized: Optional[str] = None):
        """Handle toggling maximized state"""
        state.maximized = maximized == "on"
        # Match the HTML structure: <div><article>content</article></div>
        return Div(
            Article(  # Wrap the UI in Article to match SSE updates
                temp_monitor_ui(
                    state.current_temp,
                    state.target_temp,
                    state.last_update,
                    state.error_message
                )
            )
        )

    @rt("/toggle-dual-sensor-mode")
    async def post(session=None):
        """Toggle dual sensor mode"""
        try:
            state.dual_sensor_mode = not state.dual_sensor_mode
            logger.info(f"Dual sensor mode toggled to: {state.dual_sensor_mode}")

            # Reload the page to show the correct mode
            # Using JavaScript redirect to reload the page
            return Script("window.location.href = '/'")
        except Exception as e:
            logger.error(f"Error toggling dual sensor mode: {e}", exc_info=True)
            # Return an error message to the user
            return Div("Error switching modes. Please try again.")

    @rt("/dual-scan")
    async def post(session=None):
        """Handle device scanning for dual sensor mode"""
        logger.info("Starting dual sensor device scan")
        try:
            # Initialize sensor manager if not already done
            if state.sensor_manager is None:
                state.sensor_manager = SensorManager()
                state.alert_manager = AlertManager()

            # Scan for devices
            state.temp_sensor = await create_ble_device()
            found_devices = await safe_scan(state.temp_sensor)
            state.found_devices = found_devices
            logger.info(f"Found {len(found_devices)} devices: {[device.name for device in found_devices]}")

            # Return updated dual sensor connection UI
            return dual_sensor_connection_ui(state.found_devices, state.sensor_manager)

        except Exception as e:
            error_msg = f"Error during dual sensor scan: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return dual_sensor_connection_ui([])

    @rt("/sensor-connect/{sensor_id}")
    async def post(sensor_id: str, device_index: Optional[str] = None, session=None):
        """Connect a sensor in dual sensor mode"""
        logger.info(f"Connecting {sensor_id} with device_index={device_index}")

        try:
            if device_index is None:
                logger.warning(f"No device index provided for {sensor_id}")
                return dual_sensor_connection_ui(state.found_devices, state.sensor_manager)

            device_idx = int(device_index)
            if device_idx >= len(state.found_devices):
                logger.error(f"Invalid device index: {device_idx}")
                return dual_sensor_connection_ui(state.found_devices, state.sensor_manager)

            device = state.found_devices[device_idx]
            logger.info(f"Connecting {sensor_id} to device: {device.name}")

            # Connect the device
            connected_device = await safe_connect(device)

            if connected_device:
                # Initialize sensor manager if needed
                if state.sensor_manager is None:
                    state.sensor_manager = SensorManager()

                # Add to sensor manager
                state.sensor_manager.sensors[sensor_id] = connected_device
                state.sensor_manager.state.sensors[sensor_id] = connected_device
                state.sensor_manager.state.set_connection_state(sensor_id, "connected")

                # Set sensor name
                state.sensor_manager.state.sensor_names[sensor_id] = device.name

                logger.info(f"Successfully connected {sensor_id}")

        except Exception as e:
            error_msg = f"Error connecting {sensor_id}: {str(e)}"
            logger.error(error_msg, exc_info=True)

        # Return updated UI
        return dual_sensor_connection_ui(state.found_devices, state.sensor_manager)

    @rt("/sensor-disconnect/{sensor_id}")
    async def post(sensor_id: str, session=None):
        """Disconnect a sensor in dual sensor mode"""
        logger.info(f"Disconnecting {sensor_id}")

        try:
            if state.sensor_manager:
                sensor = state.sensor_manager.sensors.get(sensor_id)
                if sensor:
                    await sensor.disconnect()
                    state.sensor_manager.sensors.pop(sensor_id, None)
                    state.sensor_manager.state.sensors.pop(sensor_id, None)
                    state.sensor_manager.state.set_connection_state(sensor_id, "disconnected")
                    logger.info(f"Disconnected {sensor_id}")

        except Exception as e:
            error_msg = f"Error disconnecting {sensor_id}: {str(e)}"
            logger.error(error_msg, exc_info=True)

        # Return updated UI
        return dual_sensor_connection_ui(state.found_devices, state.sensor_manager)

    @rt("/connect-all-sensors")
    async def post(session=None):
        """Connect all available sensors in dual sensor mode"""
        logger.info("Connecting all available sensors")

        try:
            if not state.found_devices:
                logger.warning("No devices found to connect")
                return dual_sensor_connection_ui([], state.sensor_manager)

            if state.sensor_manager is None:
                state.sensor_manager = SensorManager()

            # Get list of connected sensor IDs
            connected_sensors = set(state.sensor_manager.state.get_connected_sensors())

            # Get devices already in use
            used_devices = set()
            for sensor_id in ["sensor_1", "sensor_2"]:
                if sensor_id in connected_sensors:
                    sensor_device = state.sensor_manager.sensors.get(sensor_id)
                    if sensor_device and hasattr(sensor_device, 'name'):
                        for i, device in enumerate(state.found_devices):
                            if device.name == sensor_device.name:
                                used_devices.add(i)
                                break

            # Connect sensors to first available devices
            sensor_ids = ["sensor_1", "sensor_2"]
            available_device_indices = [i for i in range(len(state.found_devices)) if i not in used_devices]

            for sensor_id in sensor_ids:
                if sensor_id in connected_sensors:
                    logger.info(f"{sensor_id} already connected, skipping")
                    continue

                if not available_device_indices:
                    logger.info("No more available devices to connect")
                    break

                device_idx = available_device_indices.pop(0)
                device = state.found_devices[device_idx]

                logger.info(f"Connecting {sensor_id} to {device.name}")
                connected_device = await safe_connect(device)

                if connected_device:
                    state.sensor_manager.sensors[sensor_id] = connected_device
                    state.sensor_manager.state.sensors[sensor_id] = connected_device
                    state.sensor_manager.state.set_connection_state(sensor_id, "connected")
                    state.sensor_manager.state.sensor_names[sensor_id] = device.name
                    logger.info(f"Successfully connected {sensor_id}")

        except Exception as e:
            logger.error(f"Error connecting all sensors: {str(e)}", exc_info=True)

        return dual_sensor_connection_ui(state.found_devices, state.sensor_manager)

    @rt("/disconnect-all-sensors")
    async def post(session=None):
        """Disconnect all sensors in dual sensor mode"""
        logger.info("Disconnecting all sensors")

        try:
            if state.sensor_manager:
                # Get all connected sensor IDs
                connected_sensors = list(state.sensor_manager.state.get_connected_sensors())

                for sensor_id in connected_sensors:
                    sensor = state.sensor_manager.sensors.get(sensor_id)
                    if sensor:
                        logger.info(f"Disconnecting {sensor_id}")
                        await sensor.disconnect()
                        state.sensor_manager.sensors.pop(sensor_id, None)
                        state.sensor_manager.state.sensors.pop(sensor_id, None)
                        state.sensor_manager.state.set_connection_state(sensor_id, "disconnected")
                        logger.info(f"Disconnected {sensor_id}")

        except Exception as e:
            logger.error(f"Error disconnecting all sensors: {str(e)}", exc_info=True)

        return dual_sensor_connection_ui(state.found_devices, state.sensor_manager)

    @rt("/sensor-set-target/{sensor_id}")
    async def post(sensor_id: str, target_temp: float, session=None):
        """Set target temperature for a sensor in dual sensor mode"""
        logger.info(f"Setting target for {sensor_id}: {target_temp}°C")

        try:
            if state.sensor_manager:
                state.sensor_manager.state.target_temps[sensor_id] = target_temp
                logger.info(f"Target set for {sensor_id}: {target_temp}°C")

        except Exception as e:
            error_msg = f"Error setting target for {sensor_id}: {str(e)}"
            logger.error(error_msg, exc_info=True)

        # Get current temperature for display
        current_temp = state.sensor_manager.state.current_temps.get(sensor_id) if state.sensor_manager else None

        # Return updated temperature display with temporary visual feedback
        temp_display = P(
            f"{current_temp:.1f}°C" if current_temp is not None else "N/A",
            style="font-size: 2.5rem; font-weight: bold; margin: 0; text-align: center;"
        )

        target_form = Form(
            Div(
                Input(
                    type="number",
                    step="0.1",
                    name="target_temp",
                    value=str(target_temp),
                    placeholder="25.0",
                    style="width: 80px; display: inline-block; margin-right: 0.5rem;"
                ),
                Button(
                    "✓ Set",  # Checkmark shows success
                    type="submit",
                    cls="primary",
                    style="padding: 0.25rem 0.5rem; font-size: 0.875rem;",
                    id=f"{sensor_id}-set-button"
                ),
                style="display: flex; align-items: center; gap: 0.5rem;"
            ),
            hx_post=f"/sensor-set-target/{sensor_id}",
            hx_target=f"#{sensor_id}-temp-display"
        )

        # Add script to revert button text after 1 second
        script = Script(f"""
            setTimeout(() => {{
                const btn = document.getElementById('{sensor_id}-set-button');
                if (btn) {{
                    btn.textContent = 'Set';
                }}
            }}, 1000);
        """)

        return Div(
            temp_display,
            Div(
                Label("Target:", style="font-size: 0.875rem; margin-right: 0.5rem;"),
                target_form,
                style="display: flex; align-items: center; justify-content: center; margin-top: 0.5rem;"
            ),
            script,
            id=f"{sensor_id}-temp-display",
            style="text-align: center; margin-bottom: 1rem;"
        )

    @rt("/start-dual-monitoring")
    async def post():
        """Start dual sensor monitoring"""
        if state.sensor_manager and len(state.sensor_manager.state.get_connected_sensors()) >= 2:
            state.dual_monitoring = True
            task = asyncio.create_task(monitor_dual_sensors())
            state.add_task(task)

            # Re-render the monitoring section with live display
            return render_dual_monitoring_section(state.sensor_manager)
        return render_dual_monitoring_section(state.sensor_manager)

    @rt("/stop-dual-monitoring")
    async def post():
        """Stop dual sensor monitoring"""
        state.dual_monitoring = False
        return render_dual_monitoring_section(state.sensor_manager)

    @rt("/unified-temperature-stream")
    async def get():
        """Bridge SSE endpoint for unified UI compatibility"""
        logger.info("Unified temperature SSE bridge endpoint called")
        
        async def unified_bridge_generator():
            """Generate unified-compatible SSE stream from existing state"""
            from unified_state import UnifiedSensorState, SensorConfig
            from unified_components import sensor_grid
            
            # Create a unified state bridge
            unified_state = UnifiedSensorState()
            
            # Add sensor based on current state
            if state.current_temp is not None:
                config = SensorConfig(
                    min_temp=getattr(state, 'min_temp', 20.0),
                    max_temp=getattr(state, 'max_temp', 25.0), 
                    alert_enabled=True
                )
                unified_state.add_sensor("main_sensor", "Temperature Sensor", config)
            
            logger.info("Unified bridge generator starting")
            
            try:
                while state.monitoring and not state._shutdown_event.is_set():
                    try:
                        # Get current state data
                        async with state.lock:
                            current_temp = state.current_temp
                            last_update = state.last_update
                            error_msg = state.error_message
                        
                        # Update unified state if we have temperature data
                        if current_temp is not None and "main_sensor" in unified_state.sensors:
                            await unified_state.update_temperature("main_sensor", current_temp)
                            
                            # Update connection status
                            unified_state.set_sensor_connection("main_sensor", error_msg is None)
                        
                        # Generate updated sensor grid
                        if unified_state.get_sensor_count() > 0:
                            updated_grid = sensor_grid(unified_state)
                            
                            # Send using proper SSE format
                            if hasattr(updated_grid, '__html__'):
                                html_str = str(updated_grid.__html__())
                            else:
                                html_str = str(updated_grid)
                            
                            yield sse_message(html_str)
                        else:
                            # No sensors configured yet
                            yield sse_message('<div id="sensor-grid">No sensors configured</div>')
                        
                        await asyncio.sleep(2)
                        
                    except asyncio.CancelledError:
                        logger.info("Unified bridge generator cancelled")
                        break
                    except Exception as e:
                        logger.error(f"Error in unified bridge: {str(e)}", exc_info=True)
                        error_html = f'<div style="color: red;">Error: {str(e)}</div>'
                        yield format_sse_event("error", error_html)
                        await asyncio.sleep(5)
                        
            except Exception as e:
                logger.error(f"Unified bridge exception: {str(e)}", exc_info=True)
                yield sse_message(f"Bridge Error: {str(e)}")
                        
        return StreamingResponse(
            unified_bridge_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*"
            }
        )
