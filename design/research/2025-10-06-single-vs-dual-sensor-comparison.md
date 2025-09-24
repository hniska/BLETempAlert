---
date: 2025-10-06 15:45:00
topic: "Single vs Dual Sensor Implementation Comparison"
status: complete
jj_commit: 2760f3c7
---

# Single vs Dual Sensor Implementation Comparison

## Executive Summary

**Scale of Difference**: MODERATE to LARGE

The two implementations share similar structure but differ significantly in:
1. **State representation** - Simple variables vs dictionaries
2. **Device management** - Direct device access vs SensorManager abstraction
3. **Notification logic** - Present in single, absent in dual
4. **UI components** - Completely separate component sets
5. **Routes** - Different endpoints and handlers

**Refactoring Scope**: Would touch ~10 files and ~1200 lines of code

## Line Count Comparison

### Monitoring Functions
- `monitor_temperature()`: 142 lines (`monitoring.py:10-152`)
- `monitor_dual_sensors()`: 96 lines (`monitoring.py:155-251`)
- **Total monitoring code**: 238 lines (94% of monitoring.py)

### State Management
- Single sensor state fields: ~35 lines in AppState (`state_manager.py:21-59`)
- Multi-sensor classes: 313 lines total (`state_manager.py:114-426`)
  - MultiSensorState: 73 lines
  - SensorManager: 149 lines
  - AlertManager: 83 lines

### UI Components
- Single sensor components: ~200 lines (`ui_components.py:10-220`)
- Dual sensor components: ~170 lines (`ui_components.py:220-390`)
- Shared components: ~130 lines

### Routes
- Single sensor routes: ~10 endpoints
- Dual sensor routes: ~5 endpoints
- Total route code: ~624 lines in routes.py

## Detailed Feature Comparison

### 1. State Representation

**Single Sensor** (`state_manager.py:21-29`):
```python
current_temp: Optional[float] = None
target_temp: Optional[float] = None
temp_sensor: Optional[Any] = None
connected_device_name: Optional[str] = None
connected_device_index: Optional[int] = None
```

**Dual Sensor** (`state_manager.py:118-124`):
```python
sensors: Dict[str, Any] = {}
current_temps: Dict[str, float] = {}
target_temps: Dict[str, float] = {}
sensor_names: Dict[str, str] = {}
connection_states: Dict[str, str] = {}
active_runs: Dict[str, int] = {}
```

**Difference**:
- Single: Scalar values, one sensor implicit
- Dual: Dictionaries keyed by sensor_id, explicit multi-sensor

**Unification Path**: Treat single sensor as `sensors["main"]`

---

### 2. Device Management

**Single Sensor** (`monitoring.py:46`):
```python
# Direct access to device
temperature = await state.temp_sensor.async_read_data('Temperature')
```

**Dual Sensor** (`monitoring.py:196-198`):
```python
# Via SensorManager abstraction
task = asyncio.create_task(
    state.sensor_manager.read_sensor_temperature(sensor_id)
)
```

**Difference**:
- Single: Direct device calls
- Dual: Abstraction layer (SensorManager.read_sensor_temperature)

**Note**: SensorManager internally does the same thing:
```python
# state_manager.py:266
temperature = await device.async_read_data('Temperature')
```

---

### 3. Database Logging

**Single Sensor** (`monitoring.py:38-42, 60-63`):
```python
# Create one run at start
state.current_run_id = await state.db_manager.create_run(
    target_temp=state.target_temp or 0.0,
    direction=direction
)

# Log each reading
await state.db_manager.record_temperature(
    state.current_run_id,
    temperature
)
```

**Dual Sensor** (`monitoring.py:176-186, 224-228`):
```python
# Create run per sensor
for sensor_id in connected_sensors:
    run_id = await state.db_manager.create_run(
        target_temp=target_temp,
        direction="heating",
        sensor_id=sensor_id
    )
    state.sensor_manager.state.start_sensor_run(sensor_id, run_id)

# Log per sensor
run_id = state.sensor_manager.state.active_runs.get(sensor_id)
if run_id:
    await state.db_manager.record_temperature(
        run_id, result, sensor_id=sensor_id
    )
```

**Difference**:
- Single: One run_id stored in state.current_run_id
- Dual: Multiple run_ids in state.sensor_manager.state.active_runs dict

**Database Schema**: Already supports sensor_id parameter (optional)

---

### 4. Notification Logic

**Single Sensor** (`monitoring.py:65-115`):
```python
# Has comprehensive notification logic
if state.notifications_enabled and state.target_temp is not None:
    temp_diff = abs(temperature - state.target_temp)

    # Target reached (±0.5°C)
    if temp_diff <= 0.5:
        await state.notification_manager.send_notification(...)
        state.ui_alert = {...}

    # Approaching (0.5-2.0°C)
    elif temp_diff <= 2.0:
        await state.notification_manager.send_notification(...)
        state.ui_alert = {...}

    # Exceeded (>2.0°C)
    elif temperature > state.target_temp + 2.0:
        await state.notification_manager.send_notification(...)
        state.ui_alert = {...}
```

**Dual Sensor** (`monitoring.py:155-251`):
```python
# NO notification logic present
# Only reads and logs temperatures
```

**Difference**:
- Single: ~50 lines of notification logic with 3 alert types
- Dual: Zero notification logic

**Why?**: Dual sensor monitoring was likely incomplete/prototype

**AlertManager class exists** (`state_manager.py:341-423`) but is **never called**

---

### 5. Error Handling

**Single Sensor** (`monitoring.py:120-140`):
```python
error_count = 0
MAX_ERRORS = 3

try:
    # Read temperature
except Exception as e:
    error_count += 1
    async with state.lock:
        state.error_message = error_msg

    if error_count >= MAX_ERRORS:
        # Send notification
        # Stop monitoring
        state.monitoring = False
        break
```

**Dual Sensor** (`monitoring.py:235-237`):
```python
except Exception as e:
    logger.error(f"Error in dual monitoring loop: {e}")
    await asyncio.sleep(1)
    # Continues loop, no error counting
```

**Difference**:
- Single: Error counting, stops after 3 failures, notifies user
- Dual: Logs error, continues forever

---

### 6. Concurrent Reading Pattern

**Single Sensor** (`monitoring.py:44-118`):
```python
while state.monitoring:
    # Sequential: one sensor read per iteration
    temperature = await state.temp_sensor.async_read_data('Temperature')

    # Update state
    async with state.lock:
        state.current_temp = temperature

    await asyncio.sleep(1)
```

**Dual Sensor** (`monitoring.py:188-237`):
```python
while state.dual_monitoring:
    # Concurrent: create task per sensor
    tasks = []
    for sensor_id in connected_sensors:
        task = asyncio.create_task(
            state.sensor_manager.read_sensor_temperature(sensor_id)
        )
        tasks.append((sensor_id, task))

    # Wait for all
    results = await asyncio.gather(*[task for _, task in tasks])

    # Process results
    for i, (sensor_id, _) in enumerate(tasks):
        result = results[i]
        # Update state

    await asyncio.sleep(1)
```

**Difference**:
- Single: Sequential (1 sensor anyway)
- Dual: Concurrent tasks with gather

**Note**: For single sensor, this is the same performance-wise

---

### 7. State Locking

**Single Sensor** (`monitoring.py:51-63`):
```python
# Holds lock for entire update
async with state.lock:
    state.current_temp = temperature
    state.last_update = timestamp
    state.temperature_data.append(temperature)
    state.timestamp_data.append(timestamp.timestamp())
    state.error_message = None
    error_count = 0

    # Database operation INSIDE lock
    await state.db_manager.record_temperature(...)
```

**Dual Sensor** (`monitoring.py:218-228`):
```python
# NO locking at all
# Direct updates to state.sensor_manager.state
state.sensor_manager.state.update_temperature(
    sensor_id, result, timestamp
)

await state.db_manager.record_temperature(...)
```

**Difference**:
- Single: Uses state.lock, holds during DB write
- Dual: No locking, but MultiSensorState has a lock that's unused

**Issue**: MultiSensorState.lock exists (`state_manager.py:125`) but is **never used**

---

### 8. UI Components

**Single Sensor**:
- `temp_monitor_ui()` - Main display (`ui_components.py:10-54`)
- `device_connection_ui()` - Connection controls (`ui_components.py:416-473`)
- `monitoring_controls()` - Start/stop (`ui_components.py:475-489`)

**Dual Sensor**:
- `dual_temp_monitor_ui()` - Dual display (`ui_components.py:271-323`)
- `dual_sensor_connection_ui()` - Dual connection (`ui_components.py:220-269`)
- `dual_monitoring_controls()` - Dual start/stop (`ui_components.py:360-385`)
- `sensor_management_card()` - Per-sensor card (`ui_components.py:90-218`)

**Difference**:
- Completely separate UI component sets
- Dual components more complex (grid layouts, per-sensor cards)
- ~370 lines of UI code total

---

### 9. SSE Streaming

**Single Sensor** (`routes.py:310-364`):
```python
@rt("/temperature-stream")
async def get():
    async def real_event_generator():
        while state.monitoring:
            async with state.lock:
                current_temp = state.current_temp
                target_temp = state.target_temp
                # ...

            display = temp_monitor_ui(...)
            html_content = Article(display)

            # Check for UI alerts
            if state.ui_alert:
                yield format_sse_event("ui-alert", ...)

            yield sse_message(html_content)
            await asyncio.sleep(2)
```

**Dual Sensor** (`routes.py:421-460`):
```python
@rt("/dual-temperature-stream")
async def get():
    async def dual_event_generator():
        while not state._shutdown_event.is_set():
            if state.sensor_manager and state.dual_monitoring:
                sensor_1_temp = state.sensor_manager.state.current_temps.get("sensor_1")
                sensor_2_temp = state.sensor_manager.state.current_temps.get("sensor_2")
                # ...

                html_content = dual_temp_monitor_ui(...)
                yield sse_message(html_content)

            await asyncio.sleep(1)
```

**Differences**:
- Single: 2 second interval, checks state.monitoring flag
- Dual: 1 second interval, checks state.dual_monitoring flag
- Single: Handles UI alerts, dual doesn't
- Single: Uses state.lock, dual doesn't
- Different HTML components returned

---

### 10. Route Endpoints

**Single Sensor Routes**:
- `GET /` - Main page
- `POST /scan` - Scan devices
- `POST /connect` - Connect device
- `POST /disconnect` - Disconnect device
- `POST /set-target` - Set target temp
- `POST /toggle-monitoring` - Start/stop
- `POST /toggle-notifications` - Enable/disable notifications
- `POST /toggle-maximize` - Maximize display
- `GET /temperature-stream` - SSE updates
- `GET /test-temperature-stream` - Test SSE

**Dual Sensor Routes**:
- `GET /` - Dual page (if mode enabled)
- `POST /toggle-dual-sensor-mode` - Mode switch
- `POST /start-dual-monitoring` - Start dual
- `POST /stop-dual-monitoring` - Stop dual
- `GET /dual-temperature-stream` - Dual SSE

**Missing Dual Routes** (referenced in UI but not implemented):
- `POST /dual-scan` - Scan for dual mode
- `POST /sensor-connect/{sensor_id}` - Connect specific sensor
- `POST /sensor-disconnect/{sensor_id}` - Disconnect specific sensor
- `POST /sensor-set-target/{sensor_id}` - Set per-sensor target
- `POST /connect-all-sensors` - Bulk connect
- `POST /disconnect-all-sensors` - Bulk disconnect

**Difference**: Dual mode has incomplete route implementation

---

## Key Architectural Differences Summary

| Aspect | Single Sensor | Dual Sensor | Unification Effort |
|--------|--------------|-------------|-------------------|
| **State Type** | Scalar values | Dict[str, value] | Medium - dict wrapper |
| **Device Access** | Direct (state.temp_sensor) | Via SensorManager | Low - same underlying call |
| **Notifications** | Full 3-level system | None | High - need to adapt logic |
| **Error Handling** | Counter + stop | Log + continue | Medium - generalize pattern |
| **Concurrency** | Sequential | Parallel tasks | Low - single sensor still sequential |
| **State Locking** | Uses state.lock | No locking | Medium - need to add locks |
| **UI Components** | 3 main components | 4 main components | High - merge or abstract |
| **Routes** | 10 endpoints | 5 endpoints (incomplete) | High - complete + merge |
| **SSE Streaming** | 2s interval, alerts | 1s interval, no alerts | Medium - unify generators |
| **DB Logging** | Single run_id | Dict of run_ids | Low - already parameterized |

## Lines of Code to Change (Estimate)

### Files to Modify:
1. **state_manager.py** (~200 lines to refactor)
   - Merge AppState and MultiSensorState
   - Keep SensorManager
   - Adapt single sensor to use dict representation

2. **monitoring.py** (~150 lines to refactor)
   - Merge monitor_temperature() and monitor_dual_sensors()
   - Add notification logic to unified version
   - Generalize error handling

3. **routes.py** (~300 lines to refactor)
   - Merge single/dual routes where possible
   - Complete missing dual sensor routes
   - Unify SSE streams

4. **ui_components.py** (~200 lines to refactor)
   - Create unified sensor grid component
   - Adapt to dict-based state
   - Keep dual-specific layouts

5. **main.py** (minimal changes)
   - Cleanup coordination

6. **device_utils.py** (no changes needed)

7. **JavaScript/CSS** (~50 lines)
   - Update selectors if needed

### Total Estimated Changes: ~900-1200 lines across 5 files

## Migration Complexity Analysis

### LOW Complexity (Can be done incrementally):
- ✅ Database logging (already supports sensor_id)
- ✅ Device management (SensorManager already abstracts this)
- ✅ Concurrent reading (single sensor = 1 task)

### MEDIUM Complexity (Requires careful design):
- ⚠️ State representation (dict vs scalar access patterns)
- ⚠️ Error handling (per-sensor error counts vs global)
- ⚠️ SSE streaming (unify generators)
- ⚠️ State locking (add proper locks to multi-sensor)

### HIGH Complexity (Major design decisions):
- ❌ Notification logic (how to handle multi-sensor alerts?)
- ❌ UI components (single large display vs multi-card grid?)
- ❌ Route structure (per-sensor routes vs unified?)
- ❌ Backward compatibility (existing configs/databases)

## Notification Logic Challenge

The biggest design question: **How should notifications work with multiple sensors?**

**Current Single Sensor** (`monitoring.py:65-115`):
- Target reached (±0.5°C)
- Approaching (0.5-2.0°C)
- Exceeded (>2.0°C)

**Options for Multi-Sensor**:

1. **Per-Sensor Notifications**
   - Each sensor sends independent notifications
   - Could be noisy with many sensors
   - Use AlertManager.check_sensor_alert() (already exists)

2. **Aggregate Notifications**
   - "All sensors reached target"
   - "Sensor 1 exceeded, Sensor 2 approaching"
   - More complex logic

3. **Differential Notifications**
   - Alert if sensors diverge too much
   - Use AlertManager.check_differential_alert() (already exists)

4. **Configurable**
   - Per-sensor enable/disable
   - Per-sensor notification rules

**AlertManager already exists** but is never used! It supports:
- Per-sensor alerts with cooldown (`state_manager.py:350-389`)
- Differential alerts (`state_manager.py:391-416`)
- Priority levels (high/medium)

## UI Design Challenge

**Current Single Sensor**: Large temperature display, simple layout

**Current Dual Sensor**: Grid layout, smaller displays

**For N sensors**, what should UI be?

1. **Grid of Cards** (current dual approach)
   - Works for 2-4 sensors
   - Gets crowded beyond that

2. **Tabbed Interface**
   - One sensor per tab
   - Doesn't show all at once

3. **List with Expandable Details**
   - Compact list view
   - Click to expand

4. **Configurable**
   - User chooses layout
   - Maximize individual sensor

## Recommendation: Phased Approach

Given the scope, suggest **3-phase refactoring**:

### Phase 1: Foundation (Low risk)
- Unify state representation (use dicts everywhere)
- Add sensor_id="main" for single sensor mode
- Update state access patterns
- Keep both monitoring functions

**Deliverable**: Same functionality, unified state model

### Phase 2: Core Logic (Medium risk)
- Merge monitoring functions into one
- Add proper locking to multi-sensor state
- Implement per-sensor error handling
- Complete missing dual sensor routes

**Deliverable**: Single monitoring function, complete routes

### Phase 3: Features (High risk)
- Implement notification logic for multi-sensor
- Unify UI components
- Add AlertManager integration
- Enhanced error handling

**Deliverable**: Feature-complete multi-sensor system

## Backward Compatibility Concerns

### Configuration
- Need to support existing single-sensor configs
- Migration path for `target_temp` → `target_temps["main"]`

### Database
- Schema already supports sensor_id (optional)
- Existing runs without sensor_id = "main" sensor?

### UI/UX
- Users expect single sensor to be simple
- Don't force complexity on single-sensor use case

### State Persistence
- If state is ever serialized/saved
- Need migration for scalar → dict

## Conclusion

**Size of Difference**: MODERATE to LARGE

**Key Metrics**:
- ~900-1200 lines of code to refactor
- 5 major files to modify
- 3 complex design decisions (notifications, UI, routes)
- ~2-3 weeks of work for careful refactoring

**Biggest Challenges**:
1. Notification logic design for multi-sensor
2. UI component unification without losing simplicity
3. Backward compatibility for existing deployments
4. Testing with real hardware

**Recommendation**:
Proceed with phased approach. Start with Phase 1 (state unification) as it's low-risk and provides foundation for future work.

