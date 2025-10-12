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
    temp_monitor_ui,
    device_connection_ui, monitoring_controls, status_dialog, maximize_controls,
    font_size_controls,
    notification_controls, single_target_temp_form,
    multi_sensor_grid_ui, sensor_management_ui, alert_audio_elements,
    alert_dialog, multi_sensor_view, focus_mode_layout, sensor_setup_panel
)
from device_utils import create_ble_device, safe_scan, safe_connect
from monitoring import monitor_temperature, monitor_sensors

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

# render_dual_monitoring_section() - DEPRECATED: Removed in unified multi-sensor implementation


# get_dual_sensor_page() - DEPRECATED: Removed in unified multi-sensor implementation

def register_routes(rt):
    @rt("/")
    async def get(session, test: bool = False, no_dialogs: bool = False):
        """Main page route - unified multi-sensor interface"""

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
                    Div(
                        # Sensor setup panel (collapsible)
                        sensor_setup_panel(),

                        # Multi-sensor view with SSE updates
                        Div(
                            Div(
                                Article(  # Wrap the UI in Article to match SSE updates
                                    multi_sensor_view()
                                )
                            ),
                            id="multi-sensor-display",
                            cls="margin-bottom",
                            sse_swap="message"
                        ),
                        # Hidden div to listen for ui-alert events via htmx-sse
                        Div(
                            id="alert-receiver",
                            style="display:none;",
                            sse_swap="ui-alert"
                        ),
                        # Controls
                        Div(
                            font_size_controls(),
                            maximize_controls(),
                            notification_controls(state.notifications_enabled),
                            monitoring_controls(),
                            cls="controls-container"
                        ),
                        cls="container"
                    ),
                    hx_ext="sse",
                    sse_connect="/sensors/stream"
                )
            ),
            # Add back the alert handling JavaScript
            Script(src="/static/js/main.js"),
            Script(f"window.TEST = {{ enabled: {str(test_mode_active).lower()}, noBlockingDialogs: {str(bool(no_dialogs) and test_mode_active).lower()} }};") if test_mode_active else ""
        )


    @rt("/scan")
    async def post(session=None):
        """Handle device scanning for multi-sensor UI"""
        print("=== SCAN ENDPOINT CALLED ===", flush=True)
        logger.info("Starting device scan")
        try:
            print(f"Before scan - connection_states: {state.sensor_state.connection_states}", flush=True)
            print(f"Before scan - sensors: {list(state.sensor_state.sensors.keys())}", flush=True)
            
            state.temp_sensor = await create_ble_device()
            found_devices = await safe_scan(state.temp_sensor)
            
            # Even if no devices found, we'll still show the UI structure
            state.found_devices = found_devices
            logger.info(f"Found {len(found_devices)} devices: {[device.name for device in found_devices]}")
            
            print(f"After scan - connection_states: {state.sensor_state.connection_states}", flush=True)
            print(f"After scan - sensors dict: {state.sensor_state.sensors}", flush=True)
            
            # DEBUG: Check connection states before building sensor list
            logger.info(f"DEBUG: Connection states before building UI: {state.sensor_state.connection_states}")
            logger.info(f"DEBUG: Sensors dict: {list(state.sensor_state.sensors.keys())}")
            for sid in state.sensor_state.sensors.keys():
                is_conn = state.sensor_state.is_sensor_connected(sid)
                print(f"Sensor {sid} is_connected={is_conn}", flush=True)
                logger.info(f"DEBUG: Sensor {sid} connected={is_conn}")
            
            # Add toast for scan results
            if found_devices:
                logger.info("Action completed")
            else:
                logger.info("Action completed")
                
            # Return sensor management UI with updated device list
            return sensor_management_ui(
                sensors=[
                    {
                        'sensor_id': sid,
                        'name': state.sensor_state.sensor_names.get(sid, sid),
                        'target_temp': state.sensor_state.target_temps.get(sid),
                        'connected': state.sensor_state.is_sensor_connected(sid)
                    }
                    for sid in state.sensor_state.sensors.keys()
                ],
                available_devices=found_devices
            )
            
        except Exception as e:
            error_msg = f"Error during device scan: {str(e)}"
            logger.error(error_msg, exc_info=True)
            logger.info("Action completed")
            return sensor_management_ui(
                sensors=[
                    {
                        'sensor_id': sid,
                        'name': state.sensor_state.sensor_names.get(sid, sid),
                        'target_temp': state.sensor_state.target_temps.get(sid),
                        'connected': state.sensor_state.is_sensor_connected(sid)
                    }
                    for sid in state.sensor_state.sensors.keys()
                ],
                available_devices=[]
            )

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
                'target_temp': state.sensor_state.target_temps.get(sid),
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
                'target_temp': state.sensor_state.target_temps.get(sid),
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
                'target_temp': state.sensor_state.target_temps.get(sid),
                'connected': state.sensor_state.is_sensor_connected(sid)
            }
            for sid in state.sensor_state.sensors.keys()
        ]
        return sensor_management_ui(sensors, state.found_devices)

    @rt("/sensors/{sensor_id}/target/unset")
    async def post(sensor_id: str, session=None):
        """Unset target temperature for a specific sensor (remove from alerting)"""
        logger.info(f"Unsetting target for sensor {sensor_id}")

        try:
            # Validate sensor exists
            if sensor_id not in state.sensor_state.sensors:
                logger.warning(f"Sensor {sensor_id} not found")
                sensors = [
                    {
                        'sensor_id': sid,
                        'name': state.sensor_state.sensor_names.get(sid, sid),
                        'target_temp': state.sensor_state.target_temps.get(sid),
                        'connected': state.sensor_state.is_sensor_connected(sid)
                    }
                    for sid in state.sensor_state.sensors.keys()
                ]
                return sensor_management_ui(sensors, state.found_devices)

            # Set target to None
            state.sensor_state.target_temps[sensor_id] = None
            logger.info(f"Target temperature unset for {sensor_id}")

        except Exception as e:
            error_msg = f"Error unsetting target for sensor {sensor_id}: {str(e)}"
            logger.error(error_msg, exc_info=True)

        # Return updated sensor management UI
        sensors = [
            {
                'sensor_id': sid,
                'name': state.sensor_state.sensor_names.get(sid, sid),
                'target_temp': state.sensor_state.target_temps.get(sid),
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

            # Add sensor to state with None as default target
            state.sensor_state.add_sensor(
                sensor_id=sensor_id,
                name=sensor_name or f"Sensor {sensor_num}",
                target_temp=target_temp  # Will be None if not provided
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
                'target_temp': state.sensor_state.target_temps.get(sid),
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
                'target_temp': state.sensor_state.target_temps.get(sid),
                'connected': state.sensor_state.is_sensor_connected(sid)
            }
            for sid in state.sensor_state.sensors.keys()
        ]
        return sensor_management_ui(sensors, state.found_devices)

    @rt("/sensors/{sensor_id}/focus")
    async def post(sensor_id: str, session=None):
        """Change focused sensor for large display"""
        logger.info(f"Setting focus to sensor {sensor_id}")

        try:
            # Validate sensor exists
            if sensor_id not in state.sensor_state.sensors:
                logger.warning(f"Sensor {sensor_id} not found")
                return Div("Sensor not found", cls="card")

            # Update focused sensor
            state.focused_sensor_id = sensor_id
            logger.info(f"Focused sensor set to {sensor_id}")

            # Return updated focus mode layout
            connected = state.sensor_state.get_connected_sensors()
            if len(connected) > 1:
                return focus_mode_layout(connected)
            else:
                return multi_sensor_view()

        except Exception as e:
            error_msg = f"Error setting focus to sensor {sensor_id}: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return Div(f"Error: {str(e)}", cls="card")

    @rt("/sensors/alerts/mute-all")
    async def post(session=None):
        """Toggle global alert mute"""
        logger.info("Toggling global alert mute")

        try:
            # Toggle mute state
            state.alerts_muted = not state.alerts_muted
            logger.info(f"Global alerts muted: {state.alerts_muted}")

            # Return updated sensor setup panel
            return sensor_setup_panel()

        except Exception as e:
            error_msg = f"Error toggling global alert mute: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return Div(f"Error: {str(e)}", cls="card")

    @rt("/sensors/manage")
    async def get(session=None):
        """Display sensor management page"""
        sensors = [
            {
                'sensor_id': sid,
                'name': state.sensor_state.sensor_names.get(sid, sid),
                'target_temp': state.sensor_state.target_temps.get(sid),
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

                            logger.debug(f"Current temp: {current_temp}°C {last_update} {error_msg}")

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
                            is_focused = (sensor_id == state.focused_sensor_id)

                            sensor_data.append({
                                'sensor_id': sensor_id,
                                'name': sensor_name,
                                'current_temp': current_temp,
                                'target_temp': target_temp,
                                'last_update': last_update,
                                'is_focused': is_focused
                            })

                        # Generate UI based on sensor count (adaptive)
                        if len(sensor_data) == 1:
                            # Single sensor: use existing large display
                            display = temp_monitor_ui(
                                current_temp=sensor_data[0]['current_temp'],
                                target_temp=sensor_data[0]['target_temp'],
                                last_update=sensor_data[0]['last_update'],
                                error_message=None
                            )
                        else:
                            # Multiple sensors: use Focus Mode layout
                            display = focus_mode_layout([s['sensor_id'] for s in sensor_data])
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
        # Return the multi-sensor view to update the display
        return Div(
            Article(  # Wrap the UI in Article to match SSE updates
                multi_sensor_view()
            )
        )
