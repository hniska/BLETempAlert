---
date: 2025-10-06 16:20:00
topic: "Unified Multi-Sensor Implementation"
status: draft
type: implementation_plan
jj_commit: ee74f0be
---

# Unified Multi-Sensor Implementation Plan

**Date**: 2025-10-06 16:20:00
**Status**: Draft
**JJ Commit**: ee74f0be

## Overview

This plan merges the working single-sensor implementation with the incomplete dual-sensor code to create a unified multi-sensor system that supports N sensors (1, 2, 3, or more). The single-sensor implementation currently works, but the dual-sensor implementation is incomplete (missing routes, no notifications, no locking). We will refactor to a single unified architecture where single-sensor mode is treated as a special case of multi-sensor with one sensor.

## Current State Analysis

### What Works Today:
- ✅ **Single-sensor monitoring** (`monitoring.py:10-152`)
  - Device connection and disconnection
  - Temperature reading every 1 second
  - Database logging with run tracking
  - 3-level notification system (target reached, approaching, exceeded)
  - Error handling with max retry count
  - UI updates via SSE streams
  - State locking for thread safety

### What Exists But Doesn't Work:
- ⚠️ **Dual-sensor components** (`state_manager.py:114-423`)
  - MultiSensorState class - exists and is tested
  - SensorManager class - exists and is tested
  - AlertManager class - exists and is tested but **never called**
  - `monitor_dual_sensors()` function - exists but has no notifications
  - Dual-sensor UI components - exist but routes are missing
  - Tests in `tests/unit/test_dual_sensor_state.py` - import from non-existent `temperature_monitor.py`

### Missing Implementation:
- ❌ Routes referenced in UI but not implemented:
  - `POST /dual-scan` (referenced in `ui_components.py:228`)
  - `POST /sensor-connect/{sensor_id}` (referenced in `ui_components.py:147`)
  - `POST /sensor-disconnect/{sensor_id}` (referenced in `ui_components.py:148`)
  - `POST /sensor-set-target/{sensor_id}` (referenced in `ui_components.py:180`)
  - `POST /connect-all-sensors` (referenced in `ui_components.py:242`)
  - `POST /disconnect-all-sensors` (referenced in `ui_components.py:248`)

### Key Discoveries:
- State uses two parallel systems: scalar values for single (`state.current_temp`) vs dicts for dual (`state.sensor_manager.state.current_temps`)
- MultiSensorState has a lock (`state_manager.py:125`) but it's **never used**
- AlertManager has sophisticated logic (cooldowns, priority levels, differential alerts) but is **never called**
- Dual-sensor monitoring has no notification integration (`monitoring.py:155-251`)
- Database already supports `sensor_id` parameter as optional (`database_manager.py`)

## Desired End State

### Success Criteria:

#### Automated Verification:
- [ ] All existing single-sensor tests pass: `pytest tests/unit/test_config_manager.py tests/unit/test_database_manager.py`
- [ ] All multi-sensor state tests pass: `pytest tests/unit/test_dual_sensor_state.py` (after fixing imports)
- [ ] New integration tests pass: `pytest tests/integration/test_multi_sensor_monitoring.py`
- [ ] Type checking passes: `python -m mypy state_manager.py monitoring.py routes.py`
- [ ] Linting passes: `python -m pylint state_manager.py monitoring.py routes.py`

#### Manual Verification:
- [ ] Can add/remove/rename sensors dynamically via UI
- [ ] Single sensor mode works identically to current implementation
- [ ] Multi-sensor mode supports 2-5 sensors simultaneously
- [ ] Notifications work for each sensor independently
- [ ] Differential alerts trigger when sensors diverge
- [ ] SSE updates show all sensor temperatures in real-time
- [ ] Database logs all sensor data with proper sensor_id tags
- [ ] Error handling works per-sensor (one sensor error doesn't stop others)
- [ ] UI gracefully handles sensor disconnections and reconnections

### System Behavior:
- Application starts in single-sensor mode by default
- User can add additional sensors via UI (becomes multi-sensor mode)
- Each sensor has independent:
  - Target temperature
  - Alert thresholds
  - Notification settings
  - Error state and retry count
  - Database run tracking
- All sensors monitored concurrently in single monitoring loop
- UI adapts layout based on number of sensors (1 sensor = large display, 2+ = grid)

## What We're NOT Doing

To prevent scope creep:

- ❌ Changing database schema (already supports sensor_id)
- ❌ Rewriting the BLE device layer (device_utils.py)
- ❌ Changing the notification delivery mechanism
- ❌ Adding new notification channels (only using existing ntfy)
- ❌ Building sensor groups or hierarchies
- ❌ Adding historical data visualization
- ❌ Implementing advanced alert rules or conditions
- ❌ Supporting wireless sensor addition (still requires USB/BLE scan)
- ❌ Changing test mode implementation
- ❌ Modifying configuration file format (backward compatible)

## Implementation Approach

We will use a **3-phase incremental approach** where each phase is independently testable and deployable:

1. **Phase 1: State Unification** - Merge state representations without changing functionality
2. **Phase 2: Core Multi-Sensor** - Complete routes, merge monitoring, add locking
3. **Phase 3: Feature Complete** - Notifications, alerts, polished UI

Each phase maintains backward compatibility with existing single-sensor functionality.

---

## Phase 1: State Unification (Foundation)

### Overview
Unify the state representation to use dictionary-based storage for all sensors, treating single-sensor as a special case with `sensor_id="main"`. This phase changes the internal representation but maintains identical external behavior.

### Changes Required:

#### 1. State Manager - Unify State Representation
**File**: `state_manager.py`
**Changes**: Refactor AppState to use MultiSensorState internally

**Current** (`state_manager.py:21-29`):
```python
self.current_temp: Optional[float] = None
self.target_temp: Optional[float] = None
self.temp_sensor: Optional[Any] = None
self.connected_device_name: Optional[str] = None
self.connected_device_index: Optional[int] = None
```

**New**:
```python
# Use MultiSensorState for all sensor management
self.sensor_state = MultiSensorState()

# Backward compatibility properties for single sensor
@property
def current_temp(self) -> Optional[float]:
    """Get main sensor temperature (backward compat)"""
    return self.sensor_state.current_temps.get("main")

@current_temp.setter
def current_temp(self, value: Optional[float]) -> None:
    """Set main sensor temperature (backward compat)"""
    if value is not None:
        self.sensor_state.update_temperature("main", value, datetime.now())

@property
def target_temp(self) -> Optional[float]:
    """Get main sensor target (backward compat)"""
    return self.sensor_state.target_temps.get("main")

@target_temp.setter
def target_temp(self, value: Optional[float]) -> None:
    """Set main sensor target (backward compat)"""
    if value is not None:
        self.sensor_state.target_temps["main"] = value

@property
def temp_sensor(self) -> Optional[Any]:
    """Get main sensor device (backward compat)"""
    return self.sensor_state.sensors.get("main")

@temp_sensor.setter
def temp_sensor(self, value: Optional[Any]) -> None:
    """Set main sensor device (backward compat)"""
    if value is not None:
        self.sensor_state.sensors["main"] = value
        self.sensor_state.set_connection_state("main", "connected")
    else:
        self.sensor_state.sensors.pop("main", None)
        self.sensor_state.set_connection_state("main", "disconnected")
```

**Integration Points**:
- All routes.py code continues to work via properties
- monitoring.py single-sensor code unchanged
- UI components unchanged

#### 2. State Manager - Initialize Main Sensor
**File**: `state_manager.py`
**Changes**: Add main sensor initialization in AppState.__init__

**Location**: After manager initialization (`state_manager.py:51`)

```python
# Initialize default "main" sensor for single-sensor mode
self.sensor_state.add_sensor(
    sensor_id="main",
    name="Main Sensor",
    target_temp=25.0  # Default target from config
)
```

#### 3. State Manager - Add Locking to MultiSensorState
**File**: `state_manager.py`
**Changes**: Use the existing lock in MultiSensorState methods

**Current** (`state_manager.py:134-137`):
```python
def update_temperature(self, sensor_id: str, temperature: float, timestamp: datetime) -> None:
    """Update temperature for a specific sensor"""
    self.current_temps[sensor_id] = temperature
    self.last_updates[sensor_id] = timestamp
```

**New**:
```python
async def update_temperature(self, sensor_id: str, temperature: float, timestamp: datetime) -> None:
    """Update temperature for a specific sensor (thread-safe)"""
    async with self.lock:
        self.current_temps[sensor_id] = temperature
        self.last_updates[sensor_id] = timestamp
```

Apply similar locking to:
- `add_sensor()` (`state_manager.py:127`)
- `set_connection_state()` (`state_manager.py:139`)
- `remove_sensor()` (`state_manager.py:181`)
- All methods that mutate state

#### 4. Fix Test Imports
**File**: `tests/unit/test_dual_sensor_state.py`
**Changes**: Fix import statement

**Current** (`tests/unit/test_dual_sensor_state.py:9`):
```python
from temperature_monitor import MultiSensorState, SensorManager, AlertManager
```

**New**:
```python
from state_manager import MultiSensorState, SensorManager, AlertManager
```

#### 5. Update Monitoring - Add Async Support for State Updates
**File**: `monitoring.py`
**Changes**: Update to use async state update methods

**Current** (`monitoring.py:51-56`):
```python
async with state.lock:
    state.current_temp = temperature
    state.last_update = timestamp
    state.temperature_data.append(temperature)
    state.timestamp_data.append(timestamp.timestamp())
    state.error_message = None
```

**New**:
```python
# Property setter handles locking internally now
state.current_temp = temperature
state.last_update = timestamp
state.temperature_data.append(temperature)
state.timestamp_data.append(timestamp.timestamp())
state.error_message = None
```

Note: This works because the property setter on `current_temp` will handle the locking through `sensor_state.update_temperature()`

### Success Criteria:

#### Automated Verification:
- [ ] Single-sensor tests pass: `pytest tests/unit/test_config_manager.py tests/unit/test_database_manager.py -v`
- [ ] Multi-sensor state tests pass: `pytest tests/unit/test_dual_sensor_state.py -v`
- [ ] Type checking passes: `python -m mypy state_manager.py`
- [ ] Application starts without errors: `make run-test`

#### Manual Verification:
- [ ] Single-sensor mode works exactly as before:
  - Scan for devices
  - Connect to device
  - Start monitoring
  - See temperature updates
  - Receive notifications
  - Stop monitoring
  - Disconnect device
- [ ] No regressions in existing functionality
- [ ] Database logs show `sensor_id="main"` for new entries
- [ ] Error handling still works (try disconnecting device during monitoring)

---

## Phase 2: Core Multi-Sensor Logic

### Overview
Merge the two monitoring functions, complete missing routes, and enable full multi-sensor support with proper concurrent monitoring.

### Changes Required:

#### 1. Monitoring - Merge into Unified Function
**File**: `monitoring.py`
**Changes**: Create new `monitor_sensors()` that handles 1 to N sensors

**New function** (replaces both `monitor_temperature` and `monitor_dual_sensors`):

```python
async def monitor_sensors() -> None:
    """Unified background task for monitoring 1 to N sensors concurrently"""
    logger.info("Starting unified sensor monitoring")

    # Per-sensor error tracking
    error_counts: Dict[str, int] = {}
    MAX_ERRORS = 3
    last_notification_temps: Dict[str, Optional[float]] = {}

    try:
        # Ensure database is initialized
        if state.db_manager.connection is None:
            await state.db_manager.initialize()

        # Get all connected sensors
        connected_sensors = state.sensor_state.get_connected_sensors()

        if not connected_sensors:
            logger.warning("No connected sensors to monitor")
            return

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
                # Read all sensors concurrently
                connected_sensors = state.sensor_state.get_connected_sensors()

                if not connected_sensors:
                    logger.warning("No connected sensors, stopping monitoring")
                    break

                # Create concurrent read tasks
                tasks = []
                for sensor_id in connected_sensors:
                    sensor = state.sensor_state.sensors.get(sensor_id)
                    if sensor:
                        task = asyncio.create_task(
                            sensor.async_read_data('Temperature')
                        )
                        tasks.append((sensor_id, task))

                # Wait for all reads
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

                        # Update sensor state
                        await state.sensor_state.set_connection_state(sensor_id, "error")

                        # Stop this sensor if too many errors
                        if error_counts[sensor_id] >= MAX_ERRORS:
                            logger.error(f"Max errors reached for sensor {sensor_id}, marking as disconnected")
                            await state.sensor_state.set_connection_state(sensor_id, "disconnected")

                            # Send notification
                            if state.notifications_enabled:
                                await state.notification_manager.send_notification(
                                    message=f"Sensor {sensor_id} monitoring stopped due to errors",
                                    title="Sensor Error",
                                    tags=["thermometer", "error"],
                                    priority="high"
                                )

                        continue

                    # Successful read
                    temperature = result
                    error_counts[sensor_id] = 0  # Reset error count

                    # Update state
                    await state.sensor_state.update_temperature(sensor_id, temperature, timestamp)

                    # Log to database
                    run_id = state.sensor_state.active_runs.get(sensor_id)
                    if run_id:
                        await state.db_manager.record_temperature(
                            run_id, temperature, sensor_id=sensor_id
                        )

                    # Handle notifications (per-sensor)
                    if state.notifications_enabled:
                        target_temp = state.sensor_state.target_temps.get(sensor_id)
                        if target_temp is not None:
                            await handle_sensor_notifications(
                                sensor_id=sensor_id,
                                temperature=temperature,
                                target_temp=target_temp,
                                last_notification_temp=last_notification_temps.get(sensor_id),
                                state=state
                            )
                            # Update last notification temp if needed
                            # (handled inside handle_sensor_notifications)

                    logger.debug(f"Sensor {sensor_id}: {temperature}°C")

                # Check for differential alerts (cross-sensor)
                if state.alert_manager and len(connected_sensors) >= 2:
                    temps = state.sensor_state.get_all_current_temperatures()
                    differential_alert = state.alert_manager.check_differential_alert(
                        temperatures=temps,
                        max_difference=5.0  # TODO: Make configurable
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
    last_notification_temp: Optional[float],
    state: Any
) -> None:
    """Handle notifications for a single sensor (extracted for clarity)"""
    temp_diff = abs(temperature - target_temp)
    sensor_name = state.sensor_state.sensor_names.get(sensor_id, sensor_id)

    # Target temperature reached (within 0.5°C)
    if temp_diff <= 0.5 and (last_notification_temp is None or abs(temperature - last_notification_temp) > 0.5):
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

    # Approaching target (within 2.0°C)
    elif temp_diff <= 2.0 and temp_diff > 0.5 and (last_notification_temp is None or abs(temperature - last_notification_temp) > 1.0):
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

    # Temperature exceeded target by more than 2.0°C
    elif temperature > target_temp + 2.0 and (last_notification_temp is None or temperature - last_notification_temp > 2.0):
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
```

#### 2. Routes - Update Toggle Monitoring
**File**: `routes.py`
**Changes**: Update to use new unified monitoring function

**Current** (`routes.py:291-308`):
```python
@rt("/toggle-monitoring")
async def post(session=None):
    """Handle toggling monitoring state"""
    async with state.lock:
        if not state.monitoring:
            if state.connected_device_name is None:
                return monitoring_controls()

            state.monitoring = True
            monitoring_task = asyncio.create_task(monitor_temperature())
            state.add_task(monitoring_task)
        else:
            state.monitoring = False

        return monitoring_controls()
```

**New**:
```python
@rt("/toggle-monitoring")
async def post(session=None):
    """Handle toggling monitoring state"""
    async with state.lock:
        if not state.monitoring:
            # Check if any sensors are connected
            connected_sensors = state.sensor_state.get_connected_sensors()
            if not connected_sensors:
                logger.warning("No sensors connected")
                return monitoring_controls()

            state.monitoring = True
            # Use unified monitoring function
            monitoring_task = asyncio.create_task(monitor_sensors())
            state.add_task(monitoring_task)
            logger.info(f"Started monitoring for {len(connected_sensors)} sensor(s)")
        else:
            state.monitoring = False
            logger.info("Stopped monitoring")

        return monitoring_controls()
```

#### 3. Routes - Add Multi-Sensor Management Routes
**File**: `routes.py`
**Changes**: Add missing routes for multi-sensor operations

**Add after `/disconnect` route** (`routes.py:278`):

```python
@rt("/sensors/scan")
async def post(session=None):
    """Scan for available sensors (multi-sensor version)"""
    logger.info("Scanning for sensors (multi-sensor mode)")
    try:
        # Create sensor manager if needed
        if state.sensor_manager is None:
            state.sensor_manager = SensorManager()
            state.alert_manager = AlertManager()

        # Discover sensors
        found_devices = await state.sensor_manager.discover_sensors()
        state.found_devices = found_devices

        logger.info(f"Found {len(found_devices)} devices")

        return device_connection_ui(found_devices)

    except Exception as e:
        error_msg = f"Error scanning for sensors: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return device_connection_ui([])


@rt("/sensors/{sensor_id}/connect")
async def post(sensor_id: str, device_index: Optional[str] = None, session=None):
    """Connect a specific sensor by ID"""
    logger.info(f"Connecting sensor {sensor_id} to device index {device_index}")

    try:
        if device_index is None:
            logger.warning("No device index provided")
            return {"error": "No device selected"}

        device_idx = int(device_index)
        if device_idx >= len(state.found_devices):
            logger.error(f"Invalid device index: {device_idx}")
            return {"error": "Invalid device index"}

        device = state.found_devices[device_idx]
        logger.info(f"Connecting sensor {sensor_id} to device: {device.name}")

        # Connect via SensorManager
        if state.sensor_manager is None:
            state.sensor_manager = SensorManager()

        # Connect the device
        connected_device = await safe_connect(device)

        if connected_device:
            # Add to sensor state
            state.sensor_state.sensors[sensor_id] = connected_device
            await state.sensor_state.set_connection_state(sensor_id, "connected")

            # Update sensor name
            state.sensor_state.sensor_names[sensor_id] = device.name

            logger.info(f"Successfully connected sensor {sensor_id}")
            return {"success": True, "sensor_id": sensor_id, "device_name": device.name}
        else:
            logger.error(f"Failed to connect sensor {sensor_id}")
            return {"error": "Connection failed"}

    except Exception as e:
        error_msg = f"Error connecting sensor {sensor_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {"error": error_msg}


@rt("/sensors/{sensor_id}/disconnect")
async def post(sensor_id: str, session=None):
    """Disconnect a specific sensor"""
    logger.info(f"Disconnecting sensor {sensor_id}")

    try:
        sensor = state.sensor_state.sensors.get(sensor_id)
        if sensor:
            await sensor.disconnect()
            state.sensor_state.sensors.pop(sensor_id, None)
            await state.sensor_state.set_connection_state(sensor_id, "disconnected")
            logger.info(f"Disconnected sensor {sensor_id}")

        return {"success": True}

    except Exception as e:
        error_msg = f"Error disconnecting sensor {sensor_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {"error": error_msg}


@rt("/sensors/{sensor_id}/target")
async def post(sensor_id: str, target_temp: float, session=None):
    """Set target temperature for a specific sensor"""
    logger.info(f"Setting target for sensor {sensor_id}: {target_temp}°C")

    try:
        state.sensor_state.target_temps[sensor_id] = target_temp
        logger.info(f"Target temperature set for {sensor_id}: {target_temp}°C")

        return {"success": True, "sensor_id": sensor_id, "target_temp": target_temp}

    except Exception as e:
        error_msg = f"Error setting target for sensor {sensor_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {"error": error_msg}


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
        return {"success": True, "sensor_id": sensor_id}

    except Exception as e:
        error_msg = f"Error adding sensor: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {"error": error_msg}


@rt("/sensors/{sensor_id}/remove")
async def post(sensor_id: str, session=None):
    """Remove a sensor from the system"""
    logger.info(f"Removing sensor {sensor_id}")

    try:
        # Don't allow removing "main" sensor
        if sensor_id == "main":
            return {"error": "Cannot remove main sensor"}

        # Disconnect if connected
        sensor = state.sensor_state.sensors.get(sensor_id)
        if sensor:
            await sensor.disconnect()

        # Remove from state
        state.sensor_state.remove_sensor(sensor_id)

        logger.info(f"Removed sensor {sensor_id}")
        return {"success": True}

    except Exception as e:
        error_msg = f"Error removing sensor {sensor_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {"error": error_msg}
```

#### 4. Routes - Update SSE Stream for Multi-Sensor
**File**: `routes.py`
**Changes**: Make temperature-stream work for all sensors

**Current** (`routes.py:310-364`):
Uses `state.current_temp` (single sensor only)

**New**: Add multi-sensor SSE endpoint:

```python
@rt("/sensors/stream")
async def get():
    """Server-sent events for all sensor updates"""
    logger.info("Multi-sensor SSE endpoint called")

    async def sensor_stream_generator():
        logger.info("Multi-sensor stream generator starting")

        try:
            while state.monitoring and not state._shutdown_event.is_set():
                try:
                    # Get all connected sensors
                    connected_sensors = state.sensor_state.get_connected_sensors()

                    if not connected_sensors:
                        yield sse_message("No sensors connected")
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

                    # Generate UI based on sensor count
                    if len(sensor_data) == 1:
                        # Single sensor - use existing large display
                        display = temp_monitor_ui(
                            current_temp=sensor_data[0]['current_temp'],
                            target_temp=sensor_data[0]['target_temp'],
                            last_update=sensor_data[0]['last_update'],
                            error_message=None
                        )
                    else:
                        # Multi-sensor - use grid display
                        display = multi_sensor_grid_ui(sensor_data)

                    html_content = Article(display)

                    # Check for UI alerts
                    if state.ui_alert:
                        alert_info = state.ui_alert
                        state.ui_alert = None
                        yield format_sse_event("ui-alert", json.dumps(alert_info))

                    yield sse_message(html_content)
                    await asyncio.sleep(2)

                except asyncio.CancelledError:
                    logger.info("Sensor stream cancelled")
                    break
                except Exception as e:
                    logger.error(f"Error in sensor stream: {str(e)}", exc_info=True)
                    yield sse_message(f"Error: {str(e)}")
                    continue
        finally:
            logger.info("Multi-sensor stream stopped")

    return StreamingResponse(sensor_stream_generator(), media_type="text/event-stream")
```

#### 5. UI Components - Add Multi-Sensor Grid
**File**: `ui_components.py`
**Changes**: Add new UI component for N sensors

**Add after `dual_temp_monitor_ui`** (~line 323):

```python
def multi_sensor_grid_ui(sensor_data: List[Dict[str, Any]]) -> Div:
    """Generate grid UI for N sensors (2+)

    Args:
        sensor_data: List of dicts with keys: sensor_id, name, current_temp, target_temp, last_update
    """

    # Determine grid columns based on count
    sensor_count = len(sensor_data)
    if sensor_count <= 2:
        grid_cols = "1fr 1fr"
    elif sensor_count <= 4:
        grid_cols = "1fr 1fr"
    else:
        grid_cols = "1fr 1fr 1fr"

    # Font size based on count
    if sensor_count <= 2:
        temp_font_size = "4rem"
    elif sensor_count <= 4:
        temp_font_size = "3rem"
    else:
        temp_font_size = "2rem"

    # Create card for each sensor
    sensor_cards = []
    for sensor in sensor_data:
        sensor_cards.append(
            Article(
                H4(sensor['name']),
                P(
                    f"{sensor['current_temp']:.1f}°C" if sensor['current_temp'] is not None else "N/A",
                    style=f"font-size: {temp_font_size}; font-weight: bold; margin: 0; text-align: center;",
                    id=f"{sensor['sensor_id']}-temp-value"
                ),
                P(
                    f"Target: {sensor['target_temp']:.1f}°C" if sensor['target_temp'] is not None else "No target",
                    style="font-size: 1rem; color: var(--muted-color); text-align: center;"
                ),
                P(
                    f"Updated: {sensor['last_update']}" if sensor['last_update'] else "",
                    style="font-size: 0.75rem; color: var(--muted-color); text-align: center;"
                ),
                cls="card",
                style="text-align: center;",
                id=f"{sensor['sensor_id']}-display"
            )
        )

    return Div(
        H3("Multi-Sensor Monitoring"),
        Div(
            *sensor_cards,
            cls="grid",
            style=f"grid-template-columns: {grid_cols}; gap: 1rem;",
            id="sensor-grid"
        ),
        id="multi-sensor-display"
    )
```

### Success Criteria:

#### Automated Verification:
- [ ] All tests pass: `pytest tests/ -v`
- [ ] New routes accessible: `curl -X POST http://localhost:5000/sensors/scan`
- [ ] Monitoring function works: `pytest tests/integration/test_multi_sensor_monitoring.py`
- [ ] Type checking passes: `python -m mypy monitoring.py routes.py`

#### Manual Verification:
- [ ] Can add sensor via UI (new "Add Sensor" button)
- [ ] Can connect multiple sensors (2-3 sensors simultaneously)
- [ ] Start monitoring shows all sensors updating
- [ ] Each sensor logs to database independently
- [ ] Disconnecting one sensor doesn't stop others
- [ ] Notifications work per-sensor
- [ ] SSE stream updates all sensor displays
- [ ] Grid layout shows all sensors appropriately

---

## Phase 3: Feature Complete (Alerts & Polish)

### Overview
Integrate the AlertManager for sophisticated multi-sensor alerts, add differential alerts, and polish the UI for production use.

### Changes Required:

#### 1. State Manager - Initialize AlertManager
**File**: `state_manager.py`
**Changes**: Create AlertManager in AppState.__init__

**Location**: After sensor_state initialization

```python
# Initialize alert manager for multi-sensor alerts
self.alert_manager = AlertManager()
```

#### 2. Monitoring - Integrate AlertManager
**File**: `monitoring.py`
**Changes**: Use AlertManager for notification logic

**Replace** the simple notification logic in `handle_sensor_notifications` with AlertManager calls:

```python
async def handle_sensor_notifications(
    sensor_id: str,
    temperature: float,
    target_temp: float,
    last_notification_temp: Optional[float],
    state: Any
) -> Optional[float]:
    """Handle notifications using AlertManager

    Returns: Updated last_notification_temp if alert was sent
    """

    if not state.alert_manager or not state.notifications_enabled:
        return last_notification_temp

    # Check for sensor alert using AlertManager
    alert = state.alert_manager.check_sensor_alert(
        sensor_id=sensor_id,
        current_temp=temperature,
        target_temp=target_temp,
        threshold=2.0,  # TODO: Make configurable
        direction="heating"  # TODO: Get from run data
    )

    if alert:
        sensor_name = state.sensor_state.sensor_names.get(sensor_id, sensor_id)

        # Send notification based on alert priority
        if alert['priority'] == 'high':
            audio_id = "temp-alert"
            title = "Temperature Alert"
        elif alert['priority'] == 'medium':
            audio_id = "temp-warning"
            title = "Temperature Warning"
        else:
            audio_id = "temp-warning"
            title = "Temperature Notice"

        await state.notification_manager.send_notification(
            message=f"{sensor_name}: Temperature {temperature:.1f}°C (target: {target_temp:.1f}°C)",
            title=title,
            tags=["thermometer", alert['type']],
            priority=alert['priority']
        )

        state.ui_alert = {
            "audioId": audio_id,
            "message": f"{sensor_name}: {alert['type'].replace('_', ' ').title()}! Current: {temperature:.1f}°C",
            "sensor_id": sensor_id
        }

        return temperature  # Update last notification temp

    return last_notification_temp
```

#### 3. Configuration - Add Multi-Sensor Config
**File**: `config/config.toml`
**Changes**: Add multi-sensor alert configuration

```toml
[multi_sensor]
# Multi-sensor alert settings
enabled = true
max_differential = 5.0  # Maximum allowed temperature difference between sensors (°C)
alert_threshold = 2.0   # Temperature difference to trigger alerts (°C)
alert_cooldown = 60     # Seconds between repeat alerts for same sensor

[sensors.main]
# Main sensor (backward compatibility)
name = "Main Sensor"
target_temp = 25.0
enabled = true

# Additional sensors can be added here
# [sensors.sensor_2]
# name = "Secondary Sensor"
# target_temp = 30.0
# enabled = true
```

#### 4. UI Components - Add Sensor Management UI
**File**: `ui_components.py`
**Changes**: Add UI for adding/removing sensors

**Add new component**:

```python
def sensor_management_ui(sensor_state: MultiSensorState) -> Div:
    """UI for managing sensors (add/remove)"""

    # List current sensors
    sensor_list = []
    for sensor_id, sensor_name in sensor_state.sensor_names.items():
        if sensor_id == "main":
            continue  # Don't show remove button for main

        is_connected = sensor_state.is_sensor_connected(sensor_id)
        status_color = "var(--form-element-valid-border-color)" if is_connected else "var(--muted-color)"

        sensor_list.append(
            Div(
                Div(
                    P(f"● {sensor_name}", style=f"color: {status_color}; margin: 0;"),
                    Button(
                        "Remove",
                        cls="secondary",
                        style="font-size: 0.75rem; padding: 0.25rem 0.5rem;",
                        hx_post=f"/sensors/{sensor_id}/remove",
                        hx_target="#sensor-management",
                        hx_confirm=f"Remove {sensor_name}?"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center;"
                ),
                style="margin-bottom: 0.5rem;"
            )
        )

    # Add sensor form
    add_form = Form(
        Div(
            Input(
                type="text",
                name="sensor_name",
                placeholder="Sensor name",
                style="margin-right: 0.5rem;"
            ),
            Input(
                type="number",
                step="0.1",
                name="target_temp",
                placeholder="25.0",
                value="25.0",
                style="width: 80px; margin-right: 0.5rem;"
            ),
            Button(
                "Add Sensor",
                type="submit",
                cls="primary",
                style="padding: 0.5rem 1rem;"
            ),
            style="display: flex; align-items: center;"
        ),
        hx_post="/sensors/add",
        hx_target="#sensor-management"
    )

    return Div(
        H4("Sensor Management"),
        Div(*sensor_list) if sensor_list else P("No additional sensors", style="color: var(--muted-color);"),
        add_form,
        cls="card",
        id="sensor-management"
    )
```

#### 5. Routes - Add Sensor Management to Main Page
**File**: `routes.py`
**Changes**: Include sensor management UI in main page

**Update main route** (`routes.py:96`):

```python
@rt("/")
async def get(session):
    """Main page route"""

    # Always show multi-sensor capable UI
    device_list_content = device_connection_ui(
        state.found_devices,
        state.temp_sensor,
        state.connected_device_index
    )

    return Titled(
        "Temperature Monitor - Multi-Sensor",
        Link(rel="stylesheet", href="/static/css/style.css"),
        Script(src="https://unpkg.com/htmx.org@1.9.6"),
        Script(src="https://unpkg.com/htmx-ext-sse@2.2.1/sse.js"),
        # Audio elements
        Audio(id="temp-alert", src="/static/alarm.mp3", style="display: none", preload="auto"),
        Audio(id="temp-warning", src="/static/rooster.mp3", style="display: none", preload="auto"),
        # Alert dialog
        Dialog(
            Article(
                H3("Temperature Alert!"),
                P(id="alert-message"),
                Div(
                    Button("Dismiss", id="dismiss-alert", cls="primary", style=BUTTON_STYLE),
                    Button("Mute Alerts", id="mute-alerts", cls="secondary", style=BUTTON_STYLE),
                    cls="grid",
                    style="gap: 0.5rem;"
                )
            ),
            id="alert-dialog",
            role="alertdialog"
        ),
        Main(
            Section(
                device_list_content,

                # Sensor management
                sensor_management_ui(state.sensor_state),

                # Temperature display with SSE updates
                Div(
                    Div(
                        Article(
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
                    sse_swap="message",
                    hx_ext="sse",
                    sse_connect="/sensors/stream"
                ),

                notification_controls(state.notifications_enabled),
                monitoring_controls(),
                cls="controls-container"
            ),
            cls="container"
        ),
        Script(src="/static/js/main.js")
    )
```

### Success Criteria:

#### Automated Verification:
- [ ] All tests pass: `pytest tests/ -v`
- [ ] AlertManager tests pass: `pytest tests/unit/test_dual_sensor_state.py::TestAlertManager -v`
- [ ] Configuration loads: `python -c "from config_manager import ConfigManager; c = ConfigManager(); print(c)"`
- [ ] Type checking passes: `python -m mypy state_manager.py monitoring.py routes.py ui_components.py`
- [ ] No linting errors: `python -m pylint state_manager.py monitoring.py routes.py`

#### Manual Verification:
- [ ] Can add up to 5 sensors via UI
- [ ] Each sensor can be named independently
- [ ] Alerts trigger per-sensor with correct priority
- [ ] Differential alerts trigger when sensors diverge >5°C
- [ ] Alert cooldown prevents spam (60s minimum between alerts)
- [ ] UI adapts to sensor count (1 = large, 2-4 = grid, 5+ = compact grid)
- [ ] Can remove sensors without affecting others
- [ ] Configuration persists across restarts
- [ ] All sensors log to database with correct sensor_id
- [ ] Performance is acceptable with 5 sensors (CPU usage reasonable)

---

## Testing Strategy

### Unit Tests

#### New Tests to Add:

**File**: `tests/unit/test_unified_state.py`
```python
"""Tests for unified state management"""

import pytest
from state_manager import AppState

class TestUnifiedState:
    def test_backward_compatible_properties(self):
        """Test that single-sensor properties still work"""
        state = AppState()

        # Set via property
        state.current_temp = 25.5

        # Read via property
        assert state.current_temp == 25.5

        # Verify it's in the underlying dict
        assert state.sensor_state.current_temps.get("main") == 25.5

    def test_multi_sensor_access(self):
        """Test direct multi-sensor access"""
        state = AppState()

        # Add a second sensor
        state.sensor_state.add_sensor("sensor_2", "Test Sensor", 30.0)
        state.sensor_state.update_temperature("sensor_2", 28.0, datetime.now())

        # Main sensor still accessible
        assert state.current_temp is not None

        # Second sensor accessible via dict
        assert state.sensor_state.current_temps["sensor_2"] == 28.0
```

**File**: `tests/integration/test_multi_sensor_monitoring.py`
```python
"""Integration tests for multi-sensor monitoring"""

import pytest
import asyncio
from unittest.mock import AsyncMock, patch

@pytest.mark.asyncio
async def test_concurrent_sensor_monitoring():
    """Test that multiple sensors are monitored concurrently"""
    # Setup mock sensors
    # Start monitoring
    # Verify all sensors update
    # Verify concurrent reads (not sequential)
    pass

@pytest.mark.asyncio
async def test_sensor_error_isolation():
    """Test that one sensor error doesn't stop others"""
    # Setup 3 sensors
    # Make one fail
    # Verify other 2 continue
    pass

@pytest.mark.asyncio
async def test_differential_alerts():
    """Test cross-sensor differential alerts"""
    # Setup 2 sensors with 10°C difference
    # Verify differential alert triggers
    pass
```

### Integration Tests

**Manual Test Plan**:

1. **Single Sensor Backward Compatibility**
   - Start app in normal mode
   - Scan and connect one sensor
   - Start monitoring
   - Verify temperature updates
   - Verify notifications work
   - Stop monitoring
   - Disconnect

2. **Multi-Sensor Basic Flow**
   - Start app
   - Add second sensor via UI
   - Scan for devices
   - Connect both sensors to different devices
   - Start monitoring
   - Verify both sensors update independently
   - Stop monitoring

3. **Error Handling**
   - Connect 3 sensors
   - Start monitoring
   - Physically disconnect one sensor (pull USB)
   - Verify error logged
   - Verify other 2 sensors continue
   - Verify notification sent about failed sensor

4. **Alerts**
   - Setup 2 sensors with different targets
   - Monitor until one reaches target
   - Verify notification for that sensor only
   - Continue until both reach targets
   - Verify separate notifications

5. **Differential Alerts**
   - Setup 2 sensors with same target
   - Heat one sensor (ice/warm water)
   - Wait for >5°C difference
   - Verify differential alert notification

### Performance Testing

**Load Test**:
- Monitor 5 sensors simultaneously for 1 hour
- Verify CPU usage stays under 50%
- Verify memory doesn't grow unbounded
- Verify database size growth is linear
- Verify UI remains responsive

## Performance Considerations

### Concurrency
- All sensor reads happen in parallel using `asyncio.gather()`
- Expected speedup: N sensors take ~same time as 1 sensor (not N times longer)
- Trade-off: Slightly higher CPU usage during reads

### Database
- Each sensor writes ~1 row/second to database
- With 5 sensors: ~432,000 rows/day
- Need database cleanup strategy (TODO: Add to config)

### Memory
- Rolling buffer limited to 3600 samples per sensor
- With 5 sensors: ~5 * 3600 * 8 bytes = 144 KB
- Negligible memory impact

### UI Updates
- SSE stream sends update every 2 seconds
- With 5 sensors: ~5 * 2 = 10 temperature values per update
- HTML payload: ~2-3 KB per update
- Network: ~1.5 KB/s continuous
- Should be fine for local network

## Migration Notes

### Existing Database
- Database schema already supports `sensor_id` (optional)
- Existing entries without sensor_id can be treated as sensor_id="main"
- No migration needed

### Existing Configuration
- New config keys added with defaults
- Old configs continue to work
- Users can opt-in to multi-sensor features

### State Persistence
- If state is ever saved to disk, need to handle:
  - Old format: scalar values
  - New format: dict values
- Migration function:
  ```python
  def migrate_state(old_state):
      new_state = AppState()
      if hasattr(old_state, 'current_temp'):
          new_state.current_temp = old_state.current_temp
      return new_state
  ```

## Risk Assessment

### Technical Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|-----------|------------|
| Backward compatibility broken | High | Medium | Phase 1 adds properties for compatibility; extensive testing |
| Performance degradation with many sensors | Medium | Low | Concurrent reads; performance testing in Phase 3 |
| State locking deadlocks | High | Low | Careful lock usage; timeout on locks |
| Database size growth | Medium | Medium | Add cleanup strategy in config |
| SSE connection drops | Medium | Medium | Reconnection logic in JavaScript |

### Implementation Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|-----------|------------|
| Phase 1 breaks single-sensor | High | Low | Properties maintain compatibility; test before proceeding |
| Missing routes discovered late | Medium | Low | Grep all hx_post in UI files; implement all routes in Phase 2 |
| AlertManager integration complex | Medium | Medium | Already tested; just wire up calls |
| UI doesn't scale to 5+ sensors | Low | Medium | Test with mocked sensors; adjust grid layout |

## References

- Original research: `./design/research/2025-10-06-research-main-fasthtml-app-architecture.md`
- Comparison analysis: `./design/research/2025-10-06-single-vs-dual-sensor-comparison.md`
- Existing tests: `tests/unit/test_dual_sensor_state.py`
- State manager: `state_manager.py:114-427` (MultiSensorState, SensorManager, AlertManager)
- Single-sensor monitoring: `monitoring.py:10-152`
- Dual-sensor monitoring: `monitoring.py:155-251`
- Routes: `routes.py:1-624`
- UI components: `ui_components.py:1-506`
- Database schema: `database_manager.py` (already supports sensor_id)

## Next Steps

1. **Review this plan** - Get feedback on approach and phasing
2. **Phase 1 approval** - Start with state unification if approach approved
3. **Implement Phase 1** - Execute and test thoroughly before Phase 2
4. **Phase 2 approval** - Review Phase 1 results, adjust plan if needed
5. **Implement Phase 2** - Complete routes and unified monitoring
6. **Phase 3 approval** - Review Phase 2, decide on alert features
7. **Implement Phase 3** - Complete feature set
8. **Documentation** - Update user docs, API docs
9. **Deployment** - Roll out to production with monitoring

