import asyncio
import logging
from datetime import datetime
from typing import Dict, Optional

from state_manager import state

logger = logging.getLogger(__name__)


async def monitor_temperature():
    """Background task for temperature monitoring"""
    logger.info("Starting temperature monitoring")
    error_count = 0
    MAX_ERRORS = 3
    last_notification_temp = None
    
    try:
        # Ensure database is initialized in this worker process
        if state.db_manager.connection is None:
            await state.db_manager.initialize()
            
        # Safely determine the direction
        if state.target_temp is not None and state.current_temp is not None:
            direction = "heating" if state.target_temp > state.current_temp else "cooling"
        else:
            # Default direction based on available data
            if state.target_temp is not None:
                # If we only have target temp, assume we're heading toward it
                direction = "heating"  # Default assumption when we don't have current temp
            elif state.current_temp is not None:
                # If we only have current temp, assume room temperature as target
                room_temp = 22.0  # Standard room temperature
                direction = "heating" if room_temp > state.current_temp else "cooling"
            else:
                direction = "unknown"
                logger.warning("Cannot determine direction: both target_temp and current_temp are None")
        
        state.current_run_id = await state.db_manager.create_run(
            target_temp=state.target_temp or 0.0,
            direction=direction
        )
        logger.info(f"Started new monitoring run with ID: {state.current_run_id}")
        
        while state.monitoring and state.temp_sensor and not state._shutdown_event.is_set():
            try:
                temperature = await state.temp_sensor.async_read_data('Temperature')
                timestamp = datetime.now()
                
                logger.debug(f"Read temperature: {temperature}°C at {timestamp}")
                
                async with state.lock:
                    state.current_temp = temperature
                    state.last_update = timestamp
                    state.temperature_data.append(temperature)
                    state.timestamp_data.append(timestamp.timestamp())
                    state.error_message = None
                    error_count = 0
                    
                    # Log temperature to database
                    await state.db_manager.record_temperature(
                        state.current_run_id,
                        temperature
                    )
                    
                    # Handle notifications if enabled - use state instead of config
                    if state.notifications_enabled and state.target_temp is not None:
                        temp_diff = abs(temperature - state.target_temp)
                        logger.info(f"Checking notifications - enabled: {state.notifications_enabled}, "
                                    f"temp_diff: {temp_diff}, target: {state.target_temp}, "
                                    f"last_notification_temp: {last_notification_temp}")
                        
                        # Target temperature reached (within configured threshold)
                        target_reached_threshold = state.config_manager.threshold_config.target_reached
                        if temp_diff <= target_reached_threshold and (last_notification_temp is None or abs(temperature - last_notification_temp) > target_reached_threshold):
                            logger.info("Sending target reached notification")
                            success = await state.notification_manager.send_notification(
                                message=f"Target temperature reached: {temperature:.1f}°C",
                                title="Temperature Alert",
                                tags=["thermometer", "target-reached"],
                                priority="default"
                            )
                            logger.info(f"Notification sent successfully: {success}")
                            if not success:
                                logger.warning("Target reached notification failed to send; raising local alert anyway")

                            last_notification_temp = temperature
                            state.ui_alert = {
                                "audioId": "temp-alert",
                                "message": f"Target temperature reached! Current: {temperature:.1f}°C"
                            }
                            
                        # Approaching target (within configured threshold)
                        elif temp_diff <= state.config_manager.threshold_config.approaching and temp_diff > target_reached_threshold and (last_notification_temp is None or abs(temperature - last_notification_temp) > 1.0):
                            await state.notification_manager.send_notification(
                                message=f"Approaching target temperature! Current: {temperature:.1f}°C",
                                title="Temperature Warning",
                                tags=["thermometer", "approaching"],
                                priority="low"
                            )
                            last_notification_temp = temperature
                            state.ui_alert = {
                                "audioId": "temp-warning",
                                "message": f"Approaching target temperature! Current: {temperature:.1f}°C"
                            }
                            
                        # Temperature exceeded target by more than configured threshold
                        elif temperature > state.target_temp + state.config_manager.threshold_config.exceeded and (last_notification_temp is None or temperature - last_notification_temp > state.config_manager.threshold_config.exceeded):
                            await state.notification_manager.send_notification(
                                message=f"Temperature exceeded target by {(temperature - state.target_temp):.1f}°C! Current: {temperature:.1f}°C",
                                title="Temperature Alert",
                                tags=["thermometer", "exceeded"],
                                priority="high"
                            )
                            last_notification_temp = temperature
                            state.ui_alert = {
                                "audioId": "temp-alert",
                                "message": f"Temperature exceeded target by {(temperature - state.target_temp):.1f}°C! Current: {temperature:.1f}°C"
                            }
                
                logger.debug(f"Updated state and logged temperature: {state.current_temp}°C")
                await asyncio.sleep(1)
                
            except Exception as e:
                error_count += 1
                error_msg = f"Error reading temperature: {str(e)}"
                logger.error(error_msg, exc_info=True)
                
                async with state.lock:
                    state.error_message = error_msg
                
                if error_count >= MAX_ERRORS:
                    logger.error("Max errors reached, stopping monitoring")
                    if state.config_manager.ntfy_config.enabled:
                        await state.notification_manager.send_notification(
                            message="Temperature monitoring stopped due to errors",
                            title="Monitoring Error",
                            tags=["thermometer", "error"],
                            priority="high"
                        )
                    state.monitoring = False
                    break
                
                await asyncio.sleep(1)
    except Exception as e:
        logger.error(f"Error in monitoring task: {str(e)}", exc_info=True)
        if state.config_manager.ntfy_config.enabled:
            await state.notification_manager.send_notification(
                message=f"Monitoring error: {str(e)}",
                title="System Error",
                tags=["thermometer", "error"],
                priority="high"
            )
        raise
    finally:
        logger.info("Temperature monitoring stopped")


async def monitor_dual_sensors():
    """Monitor temperatures from multiple connected sensors concurrently"""
    logger.info("Starting dual sensor monitoring")
    
    try:
        # Ensure database is initialized in this worker process
        if state.db_manager.connection is None:
            await state.db_manager.initialize()
            
        if state.sensor_manager is None:
            logger.error("Sensor manager not initialized")
            return
        
        connected_sensors = state.sensor_manager.state.get_connected_sensors()
        if len(connected_sensors) < 2:
            logger.error("Need at least 2 connected sensors for dual monitoring")
            return
        
        logger.info(f"Starting monitoring for sensors: {connected_sensors}")
        
        # Create database runs for each sensor
        for sensor_id in connected_sensors:
            sensor_name = state.sensor_manager.state.sensor_names.get(sensor_id, sensor_id)
            target_temp = state.sensor_manager.state.target_temps.get(sensor_id, 25.0)
            
            run_id = await state.db_manager.create_run(
                target_temp=target_temp,
                direction="heating",
                sensor_id=sensor_id
            )
            state.sensor_manager.state.start_sensor_run(sensor_id, run_id)
            logger.info(f"Started run {run_id} for sensor {sensor_id}")
        
        # Monitoring loop
        while (hasattr(state, 'dual_monitoring') and state.dual_monitoring and
               not state._shutdown_event.is_set()):
            try:
                # Get current connected sensors (create snapshot to avoid dict iteration errors)
                connected_sensors = list(state.sensor_manager.state.get_connected_sensors())

                # Read temperatures from all connected sensors concurrently
                tasks = []
                for sensor_id in connected_sensors:
                    if state.sensor_manager.state.is_sensor_connected(sensor_id):
                        task = asyncio.create_task(
                            state.sensor_manager.read_sensor_temperature(sensor_id)
                        )
                        tasks.append((sensor_id, task))
                
                # Wait for all temperature readings with timeout
                results = await asyncio.gather(
                    *[task for _, task in tasks], 
                    return_exceptions=True
                )
                
                timestamp = datetime.now()
                
                # Process results
                for i, (sensor_id, _) in enumerate(tasks):
                    result = results[i]
                    
                    if isinstance(result, Exception):
                        logger.error(f"Error reading sensor {sensor_id}: {result}")
                        continue
                    
                    if result is not None:
                        # Update sensor state
                        state.sensor_manager.state.update_temperature(
                            sensor_id, result, timestamp
                        )
                        
                        # Log to database
                        run_id = state.sensor_manager.state.active_runs.get(sensor_id)
                        if run_id:
                            await state.db_manager.record_temperature(
                                run_id, result, sensor_id=sensor_id
                            )
                        
                        logger.debug(f"Sensor {sensor_id}: {result}°C")
                
                # Wait before next reading
                await asyncio.sleep(1)
                
            except Exception as e:
                logger.error(f"Error in dual monitoring loop: {e}")
                await asyncio.sleep(1)
    
    except Exception as e:
        logger.error(f"Error in dual sensor monitoring: {e}")
        raise
    finally:
        # Stop monitoring runs
        if state.sensor_manager:
            for sensor_id in state.sensor_manager.state.active_runs.keys():
                state.sensor_manager.state.stop_sensor_run(sensor_id)
        
        if hasattr(state, 'dual_monitoring'):
            state.dual_monitoring = False
        
        logger.info("Dual sensor monitoring stopped")


async def monitor_sensors():
    """Unified background task for monitoring 1 to N sensors concurrently

    This function replaces both monitor_temperature() and monitor_dual_sensors()
    with a single unified implementation that handles any number of sensors.
    """
    logger.info("Starting unified sensor monitoring")

    # Per-sensor error tracking
    error_counts: Dict[str, int] = {}
    MAX_ERRORS = 3
    last_notification_temps: Dict[str, Optional[float]] = {}

    try:
        # Ensure database is initialized
        if state.db_manager.connection is None:
            await state.db_manager.initialize()

        # Get all connected sensors from unified state
        connected_sensors = state.sensor_state.get_connected_sensors()

        if not connected_sensors:
            logger.warning("No connected sensors to monitor")
            return

        logger.info(f"Starting monitoring for {len(connected_sensors)} sensor(s): {connected_sensors}")

        # Create database run for each sensor
        for sensor_id in connected_sensors:
            sensor = state.sensor_state.sensors.get(sensor_id)
            target_temp = state.sensor_state.target_temps.get(sensor_id, 25.0)
            current_temp = state.sensor_state.current_temps.get(sensor_id)

            # Determine direction
            if current_temp is not None and target_temp is not None:
                direction = "heating" if target_temp > current_temp else "cooling"
            else:
                direction = "heating"  # Default

            run_id = await state.db_manager.create_run(
                target_temp=target_temp,
                direction=direction,
                sensor_id=sensor_id
            )
            state.sensor_state.start_sensor_run(sensor_id, run_id)
            logger.info(f"Started run {run_id} for sensor {sensor_id}")
            error_counts[sensor_id] = 0
            last_notification_temps[sensor_id] = None

        # Main monitoring loop
        while state.monitoring and not state._shutdown_event.is_set():
            try:
                # Get currently connected sensors (may change during monitoring)
                connected_sensors = state.sensor_state.get_connected_sensors()

                if not connected_sensors:
                    logger.warning("No connected sensors, stopping monitoring")
                    break

                # Create concurrent read tasks for all sensors
                tasks = []
                for sensor_id in connected_sensors:
                    sensor = state.sensor_state.sensors.get(sensor_id)
                    if sensor:
                        task = asyncio.create_task(
                            sensor.async_read_data('Temperature')
                        )
                        tasks.append((sensor_id, task))

                # Wait for all reads to complete
                results = await asyncio.gather(
                    *[task for _, task in tasks],
                    return_exceptions=True
                )

                timestamp = datetime.now()

                # Process each result
                for i, (sensor_id, _) in enumerate(tasks):
                    result = results[i]

                    if isinstance(result, Exception):
                        # Handle error for this sensor
                        error_counts[sensor_id] = error_counts.get(sensor_id, 0) + 1
                        error_msg = f"Error reading sensor {sensor_id}: {str(result)}"
                        logger.error(error_msg, exc_info=result)

                        # Update sensor connection state
                        state.sensor_state.set_connection_state(sensor_id, "error")

                        # Stop this sensor if too many errors
                        if error_counts[sensor_id] >= MAX_ERRORS:
                            logger.error(f"Max errors reached for sensor {sensor_id}, marking as disconnected")
                            state.sensor_state.set_connection_state(sensor_id, "disconnected")

                            # Send notification
                            if state.notifications_enabled:
                                sensor_name = state.sensor_state.sensor_names.get(sensor_id, sensor_id)
                                await state.notification_manager.send_notification(
                                    message=f"Sensor {sensor_name} monitoring stopped due to errors",
                                    title="Sensor Error",
                                    tags=["thermometer", "error"],
                                    priority="high"
                                )

                        continue

                    # Successful read
                    temperature = result
                    error_counts[sensor_id] = 0  # Reset error count

                    # Update state
                    state.sensor_state.update_temperature(sensor_id, temperature, timestamp)

                    # Update rolling buffer for main sensor (backward compatibility)
                    if sensor_id == "main":
                        async with state.lock:
                            state.temperature_data.append(temperature)
                            state.timestamp_data.append(timestamp.timestamp())
                            state.error_message = None

                    # Log to database
                    run_id = state.sensor_state.active_runs.get(sensor_id)
                    if run_id:
                        await state.db_manager.record_temperature(
                            run_id, temperature, sensor_id=sensor_id
                        )

                    # Handle notifications and alerts (per-sensor)
                    target_temp = state.sensor_state.target_temps.get(sensor_id)
                    if target_temp is not None:
                        # Check for alerts using AlertManager
                        temp_diff = abs(temperature - target_temp)
                        direction = "heating" if target_temp > temperature else "cooling"

                        alert = state.alert_manager.check_sensor_alert(
                            sensor_id=sensor_id,
                            current_temp=temperature,
                            target_temp=target_temp,
                            threshold=state.config_manager.threshold_config.alert_threshold,
                            direction=direction
                        )

                        if alert and state.notifications_enabled:
                            sensor_name = state.sensor_state.sensor_names.get(sensor_id, sensor_id)
                            await state.notification_manager.send_notification(
                                message=f"{sensor_name}: Temperature alert! Current: {temperature:.1f}°C, Target: {target_temp:.1f}°C (diff: {temp_diff:.1f}°C)",
                                title="Temperature Alert",
                                tags=["thermometer", "alert"],
                                priority=alert['priority']
                            )
                            state.ui_alert = {
                                "audioId": "temp-alert",
                                "message": f"{sensor_name}: Temperature alert! Current: {temperature:.1f}°C",
                                "sensor_id": sensor_id
                            }

                        # Also send simpler notifications for target reached
                        if state.notifications_enabled:
                            last_notif = await handle_sensor_notifications(
                                sensor_id=sensor_id,
                                temperature=temperature,
                                target_temp=target_temp,
                                last_notification_temp=last_notification_temps.get(sensor_id)
                            )
                            if last_notif is not None:
                                last_notification_temps[sensor_id] = last_notif

                    logger.debug(f"Sensor {sensor_id}: {temperature}°C")

                # Check for differential alerts (cross-sensor) if we have multiple sensors
                if len(connected_sensors) >= 2 and state.alert_manager:
                    temps = state.sensor_state.get_all_current_temperatures()
                    if len(temps) >= 2:
                        differential_alert = state.alert_manager.check_differential_alert(
                            temperatures=temps,
                            max_difference=state.config_manager.threshold_config.differential
                        )
                        if differential_alert and state.notifications_enabled:
                            await state.notification_manager.send_notification(
                                message=f"Large temperature difference detected: {differential_alert['difference']:.1f}°C",
                                title="Differential Alert",
                                tags=["thermometer", "differential"],
                                priority="high"
                            )

                await asyncio.sleep(1)

            except asyncio.CancelledError:
                logger.info("Monitoring cancelled")
                break
            except Exception as e:
                logger.error(f"Error in monitoring loop: {str(e)}", exc_info=True)
                await asyncio.sleep(1)

    except Exception as e:
        logger.error(f"Error in monitoring task: {str(e)}", exc_info=True)
        if state.notifications_enabled:
            await state.notification_manager.send_notification(
                message=f"Monitoring error: {str(e)}",
                title="System Error",
                tags=["thermometer", "error"],
                priority="high"
            )
        raise
    finally:
        # Stop all sensor runs
        for sensor_id in list(state.sensor_state.active_runs.keys()):
            state.sensor_state.stop_sensor_run(sensor_id)
        logger.info("Sensor monitoring stopped")


async def handle_sensor_notifications(
    sensor_id: str,
    temperature: float,
    target_temp: float,
    last_notification_temp: Optional[float]
) -> Optional[float]:
    """Handle notifications for a single sensor

    Args:
        sensor_id: ID of the sensor
        temperature: Current temperature
        target_temp: Target temperature
        last_notification_temp: Temperature at last notification

    Returns:
        Updated last_notification_temp if notification was sent, None otherwise
    """
    temp_diff = abs(temperature - target_temp)
    sensor_name = state.sensor_state.sensor_names.get(sensor_id, sensor_id)

    # Target temperature reached (within configured threshold)
    target_reached_threshold = state.config_manager.threshold_config.target_reached
    if temp_diff <= target_reached_threshold and (last_notification_temp is None or abs(temperature - last_notification_temp) > target_reached_threshold):
        await state.notification_manager.send_notification(
            message=f"{sensor_name}: Target temperature reached: {temperature:.1f}°C",
            title="Temperature Alert",
            tags=["thermometer", "target-reached"],
            priority="default"
        )
        state.ui_alert = {
            "audioId": "temp-alert",
            "message": f"{sensor_name}: Target temperature reached! Current: {temperature:.1f}°C",
            "sensor_id": sensor_id
        }
        return temperature

    # Approaching target (within configured threshold)
    elif temp_diff <= state.config_manager.threshold_config.approaching and temp_diff > target_reached_threshold and (last_notification_temp is None or abs(temperature - last_notification_temp) > 1.0):
        await state.notification_manager.send_notification(
            message=f"{sensor_name}: Approaching target temperature! Current: {temperature:.1f}°C",
            title="Temperature Warning",
            tags=["thermometer", "approaching"],
            priority="low"
        )
        state.ui_alert = {
            "audioId": "temp-warning",
            "message": f"{sensor_name}: Approaching target temperature! Current: {temperature:.1f}°C",
            "sensor_id": sensor_id
        }
        return temperature

    # Temperature exceeded target by more than configured threshold
    elif temperature > target_temp + state.config_manager.threshold_config.exceeded and (last_notification_temp is None or temperature - last_notification_temp > state.config_manager.threshold_config.exceeded):
        await state.notification_manager.send_notification(
            message=f"{sensor_name}: Temperature exceeded target by {(temperature - target_temp):.1f}°C! Current: {temperature:.1f}°C",
            title="Temperature Alert",
            tags=["thermometer", "exceeded"],
            priority="high"
        )
        state.ui_alert = {
            "audioId": "temp-alert",
            "message": f"{sensor_name}: Temperature exceeded target by {(temperature - target_temp):.1f}°C! Current: {temperature:.1f}°C",
            "sensor_id": sensor_id
        }
        return temperature

    return None
