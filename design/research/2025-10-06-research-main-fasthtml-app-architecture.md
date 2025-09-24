---
date: 2025-10-06 15:32:00
topic: "Main.py FastHTML App Architecture Analysis"
status: complete
jj_commit: 2760f3c7
---

# Research: Main.py FastHTML App Architecture Analysis

**Date**: 2025-10-06 15:32:00
**Research Topic**: Analysis of main.py FastHTML application and its relationship with routes.py, state_manager.py, and monitoring.py
**JJ Commit**: 2760f3c7

## Research Question
Analyze the main.py part of the code - the FastHTML app with routes.py, state_manager.py, monitoring.py - to understand the current architecture and how components interact.

## Summary

The main.py FastHTML application implements a web-based temperature monitoring system with the following architecture:

1. **main.py** - Application entry point and lifecycle management
2. **routes.py** - HTTP route handlers and SSE endpoints (624 lines)
3. **state_manager.py** - Global state management and domain models (427 lines)
4. **monitoring.py** - Background monitoring tasks (252 lines)
5. **ui_components.py** - UI rendering functions (506 lines)
6. **device_utils.py** - BLE device abstraction layer (92 lines)

The application uses a **global state singleton pattern** with a centralized `AppState` object that manages all application state, including device connections, temperature data, monitoring status, and references to manager objects (config, database, notifications).

## Detailed Findings

### Component 1: main.py - Application Entry Point

**Purpose**: Application initialization, signal handling, and server startup

**Key Responsibilities** (`main.py:1-136`):
- Parse command-line arguments for test mode (`main.py:72-78`)
- Initialize device class (real or mock) at global scope (`main.py:81`)
- Create FastHTML app and register routes (`main.py:84-93`)
- Setup logging configuration (`main.py:97-107`)
- Register platform-specific signal handlers for cleanup (`main.py:109-128`)
- Start the web server using `serve()` (`main.py:132`)

**Dependencies**:
```python
from fasthtml.common import fast_app, setup_toasts, serve
from starlette.staticfiles import StaticFiles
from device_utils import initialize_device_class
from state_manager import state
import routes
```

**Initialization Flow**:
1. Arguments parsed → `args.test_mode` (`main.py:78`)
2. Device class initialized globally → `initialize_device_class(args.test_mode)` (`main.py:81`)
3. FastHTML app created → `app, rt = fast_app()` (`main.py:84`)
4. Toast notifications setup → `setup_toasts(app)` (`main.py:87`)
5. Static files mounted → `app.mount("/static", ...)` (`main.py:90`)
6. Routes registered → `routes.register_routes(rt)` (`main.py:93`)

**Cleanup Function** (`main.py:17-43`):
The `cleanup()` async function handles graceful shutdown:
- Sets shutdown event → `state._shutdown_event.set()` (`main.py:22`)
- Stops monitoring → `state.monitoring = False` (`main.py:25`)
- Cancels active tasks → `state.active_tasks` (`main.py:28-34`)
- Closes database → `state.db_manager.close()` (`main.py:37-38`)
- Disconnects device → `state.disconnect_current_device()` (`main.py:41`)

**Signal Handling** (`main.py:45-68`):
- POSIX systems: SIGINT and SIGTERM handlers (`main.py:110-112`)
- Windows: SIGINT only, plus win32api console handler if available (`main.py:114-128`)

### Component 2: routes.py - HTTP Routes and SSE Endpoints

**Purpose**: Define all HTTP endpoints, handle requests, and stream real-time updates

**Architecture Pattern**: All routes are registered via a single `register_routes(rt)` function (`routes.py:95`)

**Route Categories**:

1. **Page Routes** (`routes.py:96-188`):
   - `GET /` - Main page or dual sensor page based on mode (`routes.py:96-188`)
   - Dual sensor page helper → `get_dual_sensor_page()` (`routes.py:50-93`)

2. **Device Management Routes**:
   - `POST /scan` - Scan for BLE devices (`routes.py:191-215`)
   - `POST /connect` - Connect to selected device (`routes.py:217-263`)
   - `POST /disconnect` - Disconnect current device (`routes.py:265-278`)

3. **Monitoring Control Routes**:
   - `POST /toggle-monitoring` - Start/stop single sensor monitoring (`routes.py:291-308`)
   - `POST /start-dual-monitoring` - Start dual sensor monitoring (`routes.py:523-538`)
   - `POST /stop-dual-monitoring` - Stop dual sensor monitoring (`routes.py:540-544`)

4. **Configuration Routes**:
   - `POST /set-target` - Set target temperature (`routes.py:281-288`)
   - `POST /toggle-notifications` - Enable/disable notifications (`routes.py:462-477`)
   - `POST /toggle-maximize` - Toggle maximized display (`routes.py:492-503`)
   - `POST /toggle-dual-sensor-mode` - Switch between single/dual mode (`routes.py:505-521`)

5. **Server-Sent Events (SSE) Endpoints**:
   - `GET /temperature-stream` - Real-time single sensor updates (`routes.py:310-364`)
   - `GET /test-temperature-stream` - Test SSE with simulated data (`routes.py:366-419`)
   - `GET /dual-temperature-stream` - Real-time dual sensor updates (`routes.py:421-460`)
   - `GET /status-stream` - Status updates stream (`routes.py:479-490`)
   - `GET /unified-temperature-stream` - Bridge for unified UI (`routes.py:546-624`)

**SSE Implementation Details** (`routes.py:25-48`):

The SSE system uses two helper functions:
- `sse_message(content)` - Converts FastHTML components to SSE format (`routes.py:25-37`)
- `format_sse_event(event, data)` - Formats SSE spec-compliant events (`routes.py:39-48`)

**State Access Pattern**:
Routes access the global `state` object imported from `state_manager`:
```python
from state_manager import state, SensorManager, AlertManager
```

All routes interact with state either:
- Directly: `state.monitoring = True`
- Via async lock: `async with state.lock: ...`
- Via state methods: `await state.disconnect_current_device()`

**UI Component Integration**:
Routes import all UI rendering functions from `ui_components.py`:
```python
from ui_components import (
    temp_monitor_ui, dual_temp_monitor_ui, device_connection_ui,
    monitoring_controls, status_dialog, maximize_controls,
    dual_sensor_mode_controls, notification_controls, dual_target_temp_form,
    dual_sensor_connection_ui, dual_monitoring_controls
)
```

### Component 3: state_manager.py - Global State Management

**Purpose**: Centralized application state with thread-safe access patterns

**Architecture**: Three main classes

#### 3.1 AppState Class (`state_manager.py:18-111`)

**Design Pattern**: Singleton global state object

The `AppState` class is a dataclass that manages all application state:

**Single Sensor State**:
- `current_temp: Optional[float]` - Current temperature reading (`state_manager.py:21`)
- `target_temp: Optional[float]` - Target temperature (`state_manager.py:22`)
- `last_update: Optional[datetime]` - Last reading timestamp (`state_manager.py:23`)
- `monitoring: bool` - Monitoring active flag (`state_manager.py:24`)
- `temp_sensor: Optional[Any]` - Connected BLE device (`state_manager.py:25`)
- `temperature_data: deque` - Rolling buffer (3600 samples) (`state_manager.py:26`)
- `timestamp_data: deque` - Corresponding timestamps (`state_manager.py:27`)
- `found_devices: List[Any]` - Scanned BLE devices (`state_manager.py:28`)
- `error_message: Optional[str]` - Current error state (`state_manager.py:29`)

**Connection Management**:
- `connected_device_name: Optional[str]` - Name of connected device (`state_manager.py:34`)
- `connected_device_index: Optional[int]` - Index in found_devices list (`state_manager.py:35`)

**Thread Safety**:
- `lock: Lock` - AsyncIO lock for state mutations (`state_manager.py:30`)
- `active_tasks: set` - Track running async tasks (`state_manager.py:31`)
- `_shutdown_event: asyncio.Event` - Shutdown coordination (`state_manager.py:32`)

**Manager References**:
- `config_manager: ConfigManager` - Configuration (`state_manager.py:39`)
- `notification_manager: NotificationManager` - Notifications (`state_manager.py:43`)
- `db_manager: DatabaseManager` - Database operations (`state_manager.py:46`)
- `current_run_id: Optional[int]` - Active monitoring run ID (`state_manager.py:47`)

**Dual Sensor Support**:
- `dual_sensor_mode: bool` - Mode toggle (`state_manager.py:55`)
- `sensor_manager: Optional[SensorManager]` - Multi-sensor manager (`state_manager.py:56`)
- `alert_manager: Optional[AlertManager]` - Alert logic (`state_manager.py:57`)
- `dual_monitoring: bool` - Dual monitoring active (`state_manager.py:58`)
- `ui_alert: Optional[Dict[str, str]]` - Alert to display (`state_manager.py:59`)

**UI State**:
- `notifications_enabled: bool` - Notification toggle (`state_manager.py:50`)
- `maximized: bool` - Display mode (`state_manager.py:52`)

**Key Methods**:

1. `add_task(task)` - Register async task with cleanup callback (`state_manager.py:61-64`)
2. `disconnect_current_device()` - Thread-safe device disconnection (`state_manager.py:66-82`)
3. `reconnect_device()` - Attempt to reconnect to last device (`state_manager.py:84-98`)
4. `set_connected_device(device, index)` - Store connection info (`state_manager.py:100-104`)
5. `clear_connected_device()` - Clear connection state (`state_manager.py:106-110`)

**Initialization Order** (`state_manager.py:38-51`):
The managers are initialized in constructor with careful ordering:
1. ConfigManager - Load configuration first
2. NotificationManager - Depends on config
3. DatabaseManager - Depends on config
4. Notification state derived from config

#### 3.2 MultiSensorState Class (`state_manager.py:114-186`)

**Purpose**: Manage state for multiple simultaneous sensors

**Data Structures**:
- `sensors: Dict[str, Any]` - Device objects by sensor ID (`state_manager.py:118`)
- `current_temps: Dict[str, float]` - Current readings (`state_manager.py:119`)
- `target_temps: Dict[str, float]` - Target temperatures (`state_manager.py:120`)
- `sensor_names: Dict[str, str]` - Display names (`state_manager.py:121`)
- `last_updates: Dict[str, datetime]` - Update timestamps (`state_manager.py:122`)
- `connection_states: Dict[str, str]` - Connection status (`state_manager.py:123`)
- `active_runs: Dict[str, int]` - Database run IDs (`state_manager.py:124`)

**Key Methods**:
- `add_sensor()` - Register a sensor (`state_manager.py:127-132`)
- `update_temperature()` - Record new reading (`state_manager.py:134-137`)
- `set_connection_state()` - Update connection (`state_manager.py:139-141`)
- `is_sensor_connected()` - Check connection (`state_manager.py:143-145`)
- `get_connected_sensors()` - List connected (`state_manager.py:147-149`)
- `serialize_sensor_state()` - Export state for API (`state_manager.py:168-179`)

#### 3.3 SensorManager Class (`state_manager.py:189-338`)

**Purpose**: Coordinate multiple BLE sensor connections

**Implementation**:
- `sensors: Dict[str, Any]` - Connected devices (`state_manager.py:193`)
- `state: MultiSensorState` - Multi-sensor state (`state_manager.py:194`)

**Key Operations**:

1. **Discovery** (`state_manager.py:196-208`):
   - `discover_sensors()` - Scan for PASCO sensors
   - Uses global `DeviceClass` from device_utils

2. **Connection Management** (`state_manager.py:210-253`):
   - `connect_sensors(sensor_ids)` - Connect multiple sensors concurrently
   - Returns connection results for each sensor

3. **Temperature Reading** (`state_manager.py:255-299`):
   - `read_sensor_temperature(sensor_id)` - Read single sensor
   - `read_all_temperatures()` - Concurrent reads from all sensors
   - Automatic connection state management

4. **Reconnection** (`state_manager.py:301-320`):
   - `reconnect_sensor(sensor_id)` - Attempt reconnection

5. **Cleanup** (`state_manager.py:322-338`):
   - `disconnect_all_sensors()` - Clean shutdown of all sensors

#### 3.4 AlertManager Class (`state_manager.py:341-423`)

**Purpose**: Temperature alert logic and cooldown management

**State**:
- `active_alerts: Dict[str, Dict[str, Any]]` - Current alerts (`state_manager.py:345`)
- `differential_alert_active: bool` - Cross-sensor alert (`state_manager.py:346`)
- `last_alert_times: Dict[str, datetime]` - Cooldown tracking (`state_manager.py:347`)
- `alert_cooldown_seconds: int` - 60 second cooldown (`state_manager.py:348`)

**Alert Types**:

1. **Sensor Alert** (`state_manager.py:350-389`):
   - `check_sensor_alert()` - Individual sensor threshold check
   - Priority levels: high (5x threshold), medium (2x threshold)
   - Cooldown prevents spam

2. **Differential Alert** (`state_manager.py:391-416`):
   - `check_differential_alert()` - Check temperature difference between sensors
   - Requires at least 2 sensors

**Global State Instance** (`state_manager.py:427`):
```python
state = AppState()
```

This singleton is imported by all other modules.

### Component 4: monitoring.py - Background Monitoring Tasks

**Purpose**: Async background tasks for temperature monitoring

**Two Main Functions**:

#### 4.1 monitor_temperature() - Single Sensor Monitoring (`monitoring.py:10-152`)

**Lifecycle**:
1. **Initialization** (`monitoring.py:17-42`):
   - Ensure database is initialized
   - Determine monitoring direction (heating/cooling)
   - Create database run record
   - Store run ID in state

2. **Monitoring Loop** (`monitoring.py:44-140`):
   - Runs while `state.monitoring` is True and `state.temp_sensor` exists
   - Checks shutdown event: `state._shutdown_event.is_set()`
   - Read interval: 1 second (`monitoring.py:118`)

3. **Temperature Reading** (`monitoring.py:46-116`):
   - Read from sensor: `await state.temp_sensor.async_read_data('Temperature')`
   - Update state under lock (`monitoring.py:51-56`)
   - Log to database: `state.db_manager.record_temperature()` (`monitoring.py:60-63`)

4. **Notification Logic** (`monitoring.py:65-115`):
   Notifications sent when enabled (`state.notifications_enabled`):

   - **Target Reached** (±0.5°C):
     - Audio: "temp-alert"
     - Priority: default
     - Location: `monitoring.py:72-87`

   - **Approaching Target** (0.5-2.0°C):
     - Audio: "temp-warning"
     - Priority: low
     - Location: `monitoring.py:89-101`

   - **Exceeded Target** (>2.0°C):
     - Audio: "temp-alert"
     - Priority: high
     - Location: `monitoring.py:103-115`

   Each notification also sets `state.ui_alert` for in-browser alerts.

5. **Error Handling** (`monitoring.py:120-140`):
   - Max errors: 3 consecutive failures
   - Error count resets on successful read
   - On max errors: stop monitoring and send notification

6. **Cleanup** (`monitoring.py:151-152`):
   - Finally block logs monitoring stopped

#### 4.2 monitor_dual_sensors() - Multi-Sensor Monitoring (`monitoring.py:155-251`)

**Lifecycle**:
1. **Setup** (`monitoring.py:161-186`):
   - Validate sensor_manager exists
   - Require at least 2 connected sensors
   - Create database run for each sensor
   - Start sensor runs with run IDs

2. **Concurrent Monitoring Loop** (`monitoring.py:188-237`):
   - Runs while `state.dual_monitoring` is True
   - Creates async tasks for each connected sensor (`monitoring.py:194-199`)
   - Uses `asyncio.gather()` with exception handling (`monitoring.py:202-205`)
   - 1 second interval (`monitoring.py:233`)

3. **Result Processing** (`monitoring.py:209-230`):
   - Handle exceptions per sensor
   - Update sensor state with new temperature
   - Log to database with sensor-specific run ID
   - Debug logging for each reading

4. **Cleanup** (`monitoring.py:243-251`):
   - Stop all sensor runs
   - Set `state.dual_monitoring = False`

**Key Differences from Single Sensor**:
- Concurrent reads using `asyncio.create_task()`
- Per-sensor database runs
- Uses SensorManager instead of direct device access
- No notification logic (could be added)

### Component 5: ui_components.py - UI Rendering

**Purpose**: Pure UI rendering functions that return FastHTML components

**Pattern**: All functions are pure - they take parameters and return FastHTML components, no side effects

**Key UI Functions**:

1. **temp_monitor_ui()** (`ui_components.py:10-54`):
   - Displays single sensor temperature
   - Conditional font size based on `state.maximized`
   - Returns error section if error_message provided
   - Data attributes for JavaScript alerts

2. **device_connection_ui()** (`ui_components.py:416-473`):
   - Device dropdown select
   - Scan button
   - Connect/Disconnect button
   - Changes based on connection state

3. **monitoring_controls()** (`ui_components.py:475-489`):
   - Start/Stop monitoring button
   - Button style changes based on `state.monitoring`

4. **dual_temp_monitor_ui()** (`ui_components.py:271-323`):
   - Side-by-side sensor displays
   - Grid layout with 2 columns
   - Individual target temps

5. **dual_sensor_connection_ui()** (`ui_components.py:220-269`):
   - Individual sensor management cards
   - Per-sensor connection controls
   - Master "Connect All" / "Disconnect All" controls

6. **sensor_management_card()** (`ui_components.py:90-218`):
   - Single sensor card with connection controls
   - Device dropdown (filters out used devices)
   - Target temperature form
   - Connection status indicator

**Common Patterns**:
- All use PicoCSS for styling (`cls="card"`, `cls="grid"`)
- HTMX attributes for interactivity (`hx_post`, `hx_target`, `hx_swap`)
- Inline styles for custom layout
- Consistent button sizing via `BUTTON_STYLE` constant

### Component 6: device_utils.py - BLE Device Abstraction

**Purpose**: Abstract BLE device operations for real/mock devices

**Global Variables** (`device_utils.py:9-10`):
- `TEST_MODE: bool` - Current mode flag
- `DeviceClass` - Currently active device class (AsyncPASCODevice or MockPASCODevice)

**Initialization** (`device_utils.py:13-30`):
`initialize_device_class(test_mode)` - Sets global DeviceClass based on mode

**Device Operations**:

1. **create_ble_device()** (`device_utils.py:33-39`):
   - Factory function that creates device instance
   - Uses current DeviceClass
   - Raises if not initialized

2. **safe_scan()** (`device_utils.py:42-57`):
   - Performs BLE scan for PASCO devices
   - Thread-safe access to DeviceClass
   - Returns list of discovered devices

3. **safe_connect()** (`device_utils.py:60-91`):
   - Connects to a specific BLE device
   - Returns connected device or None
   - Thread-safe DeviceClass access
   - Comprehensive error logging

**Thread Safety Pattern**:
All functions use local variable for DeviceClass:
```python
current_device_class = DeviceClass
if current_device_class is None:
    raise RuntimeError("...")
```

This prevents race conditions during initialization.

## Code References

### Main Application Flow
- Entry point: `main.py:134-135`
- App initialization: `main.py:84-93`
- Route registration: `main.py:93` → `routes.py:95`
- Cleanup: `main.py:17-43`

### State Management
- Global state object: `state_manager.py:427`
- State initialization: `state_manager.py:20-59`
- Thread-safe device disconnect: `state_manager.py:66-82`
- Task tracking: `state_manager.py:61-64`

### Route Handlers
- Main page: `routes.py:96-188`
- Device scan: `routes.py:191-215`
- Device connect: `routes.py:217-263`
- Toggle monitoring: `routes.py:291-308`
- Temperature SSE stream: `routes.py:310-364`

### Monitoring Tasks
- Single sensor monitoring: `monitoring.py:10-152`
- Dual sensor monitoring: `monitoring.py:155-251`
- Notification logic: `monitoring.py:65-115`

### UI Components
- Temperature display: `ui_components.py:10-54`
- Device connection UI: `ui_components.py:416-473`
- Monitoring controls: `ui_components.py:475-489`

## Architecture Documentation

### Current Architecture Pattern: Layered Monolith with Global State

```
┌─────────────────────────────────────────────────┐
│              main.py (Entry Point)               │
│  - Signal handlers                               │
│  - Initialization                                │
│  - Cleanup orchestration                         │
└────────────────┬────────────────────────────────┘
                 │
                 ├──> device_utils (init)
                 ├──> FastHTML app setup
                 └──> routes.register_routes()

┌─────────────────────────────────────────────────┐
│              routes.py (HTTP Layer)              │
│  - HTTP route handlers                           │
│  - SSE stream generators                         │
│  - Request/response logic                        │
└────────┬────────────────────┬───────────────────┘
         │                    │
         │                    └──> ui_components.py
         │                         (pure rendering)
         │
         ├──> state (global singleton)
         ├──> device_utils (scan/connect)
         └──> monitoring (start tasks)

┌─────────────────────────────────────────────────┐
│          state_manager.py (State Layer)          │
│  - AppState (global singleton)                   │
│  - MultiSensorState                              │
│  - SensorManager                                 │
│  - AlertManager                                  │
│  References:                                     │
│    - ConfigManager                               │
│    - DatabaseManager                             │
│    - NotificationManager                         │
└────────────────────┬────────────────────────────┘
                     │
                     └──> Managers initialized
                          in AppState.__init__

┌─────────────────────────────────────────────────┐
│         monitoring.py (Worker Layer)             │
│  - monitor_temperature() - Single sensor         │
│  - monitor_dual_sensors() - Multi sensor         │
│  Access:                                         │
│    - state (read/write)                          │
│    - state.db_manager (logging)                  │
│    - state.notification_manager (alerts)         │
└─────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────┐
│        device_utils.py (Device Layer)            │
│  - Global DeviceClass (AsyncPASCODevice)         │
│  - Factory functions (create/scan/connect)       │
│  - Test mode support (MockPASCODevice)           │
└─────────────────────────────────────────────────┘
```

### Data Flow Patterns

#### 1. Temperature Reading Flow (Single Sensor)
```
BLE Sensor
  → monitoring.monitor_temperature()
    → state.temp_sensor.async_read_data('Temperature')
      → async with state.lock:
        → state.current_temp = temperature
        → state.db_manager.record_temperature()
        → state.notification_manager.send_notification()
          → routes.temperature_stream SSE endpoint
            → UI updates via HTMX
```

#### 2. Device Connection Flow
```
User clicks "Connect" button (HTMX)
  → POST /connect (routes.py:217)
    → device_utils.create_ble_device()
    → device_utils.safe_connect(device)
      → await state.set_connected_device(device, index)
        → state.temp_sensor = device
        → state.connected_device_name = device.name
          → Return device_connection_ui() with new state
            → HTMX swaps UI
```

#### 3. Monitoring Start Flow
```
User clicks "Start Monitoring" (HTMX)
  → POST /toggle-monitoring (routes.py:291)
    → async with state.lock:
      → state.monitoring = True
      → monitoring_task = asyncio.create_task(monitor_temperature())
      → state.add_task(monitoring_task)
        → Background task runs continuously
        → SSE stream sends updates
```

### State Access Patterns

**Pattern 1: Direct Access (Read-only)**
```python
# In routes.py
if state.dual_sensor_mode:
    return await get_dual_sensor_page()
```

**Pattern 2: Locked Access (Mutations)**
```python
# In monitoring.py
async with state.lock:
    state.current_temp = temperature
    state.last_update = timestamp
```

**Pattern 3: Method Access (Complex Operations)**
```python
# In routes.py
await state.disconnect_current_device()
await state.set_connected_device(device, index)
```

### Dependency Relationships

**main.py imports**:
- device_utils (initialize_device_class)
- state_manager (state singleton)
- routes (register_routes)

**routes.py imports**:
- state_manager (state, SensorManager, AlertManager)
- ui_components (all rendering functions)
- device_utils (create_ble_device, safe_scan, safe_connect)
- monitoring (monitor_temperature, monitor_dual_sensors)

**monitoring.py imports**:
- state_manager (state singleton)

**state_manager.py imports**:
- config_manager (ConfigManager)
- notification_manager (NotificationManager)
- database_manager (DatabaseManager)
- device_utils (DeviceClass, safe_connect)

**ui_components.py imports**:
- state_manager (state singleton) - for maximized state and config

**device_utils.py imports**:
- asyncpascodevice (AsyncPASCODevice)
- test_utils (MockPASCODevice) - conditional

### Dual Sensor vs Single Sensor Architecture

**Single Sensor Mode**:
- Uses `state.temp_sensor` directly
- Uses `state.current_temp`, `state.target_temp`
- Monitoring via `monitor_temperature()`
- Endpoint: `GET /temperature-stream`

**Dual Sensor Mode**:
- Uses `state.sensor_manager` (SensorManager instance)
- Uses `state.sensor_manager.state` (MultiSensorState)
- Monitoring via `monitor_dual_sensors()`
- Endpoint: `GET /dual-temperature-stream`

**Mode Switching** (`routes.py:505-521`):
- Toggle `state.dual_sensor_mode`
- Lazy initialization of sensor_manager
- Returns completely different page structure

**State Duplication**:
The dual sensor system maintains parallel state:
- `state.sensor_manager.state.current_temps` (dict)
- `state.sensor_manager.state.target_temps` (dict)
- `state.sensor_manager.sensors` (dict of devices)

This is separate from single sensor state:
- `state.current_temp` (float)
- `state.target_temp` (float)
- `state.temp_sensor` (device)

## Implementation Patterns

### 1. Global State Singleton
All components access a single global `state` object created at module import time.

**Location**: `state_manager.py:427`

**Access Pattern**:
```python
from state_manager import state

# Direct property access
if state.monitoring:
    ...

# Method calls
await state.disconnect_current_device()

# Locked mutations
async with state.lock:
    state.current_temp = temp
```

### 2. Route Registration Pattern
All routes defined inside a single registration function.

**Location**: `routes.py:95-624`

**Pattern**:
```python
def register_routes(rt):
    @rt("/endpoint")
    async def get():
        ...

    @rt("/other")
    async def post():
        ...
```

**Benefit**: All routes have closure access to shared helpers like `sse_message()`

### 3. SSE Event Streaming
Server-Sent Events for real-time UI updates.

**Implementation**: `routes.py:25-48`

**Pattern**:
```python
async def event_generator():
    while state.monitoring:
        # Generate HTML
        html_content = Article(display)

        # Send via SSE
        yield sse_message(html_content)

        await asyncio.sleep(2)

return StreamingResponse(event_generator(), media_type="text/event-stream")
```

### 4. UI Component Pure Functions
All UI components are pure functions that return FastHTML components.

**Example**: `ui_components.py:10-54`

**Pattern**:
```python
def temp_monitor_ui(
    current_temp: Optional[float],
    target_temp: Optional[float],
    last_update: Optional[str],
    error_message: Optional[str] = None
) -> Div:
    return Div(
        # Component structure
    )
```

### 5. Background Task Management
Async tasks tracked in state for cleanup.

**Pattern**: `state_manager.py:61-64`

```python
def add_task(self, task: asyncio.Task) -> None:
    """Track a new async task"""
    self.active_tasks.add(task)
    task.add_done_callback(self.active_tasks.discard)
```

**Usage**: `routes.py:301-302`
```python
monitoring_task = asyncio.create_task(monitor_temperature())
state.add_task(monitoring_task)
```

### 6. Device Class Global Registry
Device class initialized once globally, accessed via module variable.

**Pattern**: `device_utils.py:9-30`

```python
DeviceClass = None

def initialize_device_class(test_mode: bool = False):
    global DeviceClass
    DeviceClass = MockPASCODevice if test_mode else AsyncPASCODevice
```

**Thread-safe access**:
```python
current_device_class = DeviceClass
if current_device_class is None:
    raise RuntimeError("...")
return await current_device_class.scan()
```

### 7. Manager Initialization in State
All managers initialized in AppState constructor.

**Pattern**: `state_manager.py:38-51`

```python
def __init__(self):
    # ... state fields ...

    self.config_manager = ConfigManager()
    self.notification_manager = NotificationManager(self.config_manager.ntfy_config)
    self.db_manager = DatabaseManager(self.config_manager.data_recording_config)
```

**Effect**: State object owns all manager lifetimes

## Component Interactions

### Interaction 1: Route → State → Monitoring Task

**Example**: Starting monitoring

```
routes.py:/toggle-monitoring (POST)
  ├─> Check state.monitoring (read)
  ├─> Set state.monitoring = True (write)
  ├─> Create task: asyncio.create_task(monitor_temperature())
  ├─> Register: state.add_task(monitoring_task)
  └─> Return: monitoring_controls() UI component

monitoring.py:monitor_temperature()
  ├─> While state.monitoring:
  │   ├─> Read: state.temp_sensor.async_read_data()
  │   ├─> async with state.lock:
  │   │   ├─> state.current_temp = temperature
  │   │   ├─> state.last_update = timestamp
  │   │   └─> state.db_manager.record_temperature()
  │   └─> Check: state.notifications_enabled
  │       └─> state.notification_manager.send_notification()
  └─> Finally: Log stopped
```

### Interaction 2: SSE Stream → State → UI Update

**Example**: Real-time temperature display

```
Browser connects to /temperature-stream SSE
  │
routes.py:real_event_generator()
  ├─> While state.monitoring:
  │   ├─> async with state.lock:
  │   │   ├─> current_temp = state.current_temp
  │   │   ├─> target_temp = state.target_temp
  │   │   └─> error_msg = state.error_message
  │   ├─> display = temp_monitor_ui(...)
  │   ├─> html_content = Article(display)
  │   ├─> yield sse_message(html_content)
  │   └─> await asyncio.sleep(2)
  │
Browser receives SSE event
  │
HTMX swaps #temperature-display content
```

### Interaction 3: Device Connection Lifecycle

**Example**: Full device connection flow

```
User clicks "Scan for Devices"
  │
routes.py:POST /scan
  ├─> state.temp_sensor = await create_ble_device()
  ├─> found_devices = await safe_scan(state.temp_sensor)
  ├─> state.found_devices = found_devices
  └─> Return: device_connection_ui(found_devices)

User selects device and clicks "Connect"
  │
routes.py:POST /connect
  ├─> device = state.found_devices[device_idx]
  ├─> temp_sensor = await create_ble_device()
  ├─> connected_device = await safe_connect(device)
  ├─> await state.set_connected_device(connected_device, device_idx)
  │   ├─> state.temp_sensor = device
  │   ├─> state.connected_device_name = device.name
  │   └─> state.connected_device_index = index
  └─> Return: device_connection_ui(found_devices, connected_device, idx)

User clicks "Start Monitoring"
  │
routes.py:POST /toggle-monitoring
  └─> [See Interaction 1]

User closes browser or Ctrl+C
  │
main.py:signal_handler()
  └─> cleanup()
      ├─> state._shutdown_event.set()
      ├─> state.monitoring = False
      ├─> Cancel active_tasks
      ├─> state.db_manager.close()
      └─> state.disconnect_current_device()
          └─> state.temp_sensor.disconnect()
```

### Interaction 4: Dual Sensor Mode

**Example**: Dual sensor initialization and monitoring

```
User toggles "Enable Dual Sensor Mode"
  │
routes.py:POST /toggle-dual-sensor-mode
  ├─> state.dual_sensor_mode = not state.dual_sensor_mode
  └─> Return: get_dual_sensor_page()
      ├─> if state.sensor_manager is None:
      │   ├─> state.sensor_manager = SensorManager()
      │   └─> state.alert_manager = AlertManager()
      ├─> Get current temps from state.sensor_manager.state
      └─> Return: Titled(..., dual_sensor_connection_ui(...))

Browser renders dual sensor page
  │
User clicks "Scan for Devices"
  │
routes.py:POST /dual-scan
  └─> [Similar to single scan, updates found_devices]

User connects Sensor 1 and Sensor 2
  │
routes.py:POST /sensor-connect/{sensor_id}
  └─> [Routes not yet implemented in code]

User clicks "Start Dual Monitoring"
  │
routes.py:POST /start-dual-monitoring
  ├─> if len(state.sensor_manager.state.get_connected_sensors()) >= 2:
  ├─> state.dual_monitoring = True
  ├─> task = asyncio.create_task(monitor_dual_sensors())
  ├─> state.add_task(task)
  └─> Return: dual_temp_monitor_ui(...)

monitoring.py:monitor_dual_sensors()
  ├─> For each sensor: create database run
  ├─> While state.dual_monitoring:
  │   ├─> Create tasks for each sensor:
  │   │   └─> state.sensor_manager.read_sensor_temperature(sensor_id)
  │   ├─> results = await asyncio.gather(*tasks)
  │   ├─> For each result:
  │   │   ├─> state.sensor_manager.state.update_temperature()
  │   │   └─> state.db_manager.record_temperature(run_id, temp, sensor_id)
  │   └─> await asyncio.sleep(1)
  └─> Finally: stop all sensor runs
```

## Related Files

### Core Application Files
- `main.py` - Application entry point and lifecycle
- `routes.py` - All HTTP routes and SSE endpoints
- `state_manager.py` - Global state and domain models
- `monitoring.py` - Background monitoring tasks
- `ui_components.py` - UI rendering functions
- `device_utils.py` - BLE device abstraction

### Supporting Infrastructure
- `config_manager.py` - Configuration loading
- `database_manager.py` - SQLite database operations
- `notification_manager.py` - Notification delivery
- `asyncpascodevice.py` - PASCO sensor BLE interface
- `test_utils.py` - Mock devices for testing

### Design Documentation
- `design/temperature_monitor_design.md` - Original design document

### Static Assets
- `static/css/style.css` - Styles
- `static/js/main.js` - JavaScript for alerts
- `static/js/dual_sensor.js` - Dual sensor JavaScript

### Configuration
- `config/config.toml` - Application configuration

### Database
- `data/temperature.db` - SQLite database
- `data/temperature_logs.db` - Logging database

## Open Questions

1. **Why separate state systems?**
   - Single sensor uses `state.current_temp`, `state.temp_sensor`
   - Dual sensor uses `state.sensor_manager.state.current_temps`, `state.sensor_manager.sensors`
   - Could these be unified?

2. **Routes for dual sensor connection**
   - UI components reference `/sensor-connect/{sensor_id}` and `/sensor-disconnect/{sensor_id}`
   - These routes are not implemented in `routes.py`
   - Where is the dual sensor connection logic?

3. **Cleanup coordination**
   - `main.py` cleanup() sets `state.monitoring = False`
   - This stops `monitor_temperature()` loop
   - What about `monitor_dual_sensors()`? Should it check the same flag or `state.dual_monitoring`?

4. **Manager lifecycle**
   - Managers created in AppState.__init__
   - Database manager has `close()` method called in cleanup
   - What about NotificationManager cleanup?
   - ConfigManager cleanup?

5. **SSE endpoint naming**
   - `/temperature-stream` - single sensor
   - `/dual-temperature-stream` - dual sensor
   - `/unified-temperature-stream` - bridge for unified UI
   - What is the "unified UI"? Is this for unified_demo.py?

6. **Lock granularity**
   - State uses single `asyncio.Lock` for all mutations
   - Is this too coarse? Could cause contention?
   - SensorManager and MultiSensorState also have locks - are they used?

## Architectural Observations

### Strengths

1. **Clear Separation of Concerns**
   - Entry point (main.py) separate from routing
   - UI rendering separate from logic
   - Device operations abstracted

2. **Test Mode Support**
   - Device class swapping at initialization
   - Mock devices for testing without hardware

3. **Thread-Safe State Management**
   - AsyncIO lock for mutations
   - Careful shutdown coordination via Event

4. **Graceful Shutdown**
   - Signal handlers for POSIX and Windows
   - Cleanup function cancels tasks
   - Database and device cleanup

5. **Real-Time Updates**
   - SSE streaming for live temperature display
   - No polling required from browser

### Current Architecture Characteristics

1. **Global Mutable State**
   - Single `state` object accessed by all modules
   - Makes dependencies implicit
   - Hard to test in isolation

2. **Mixed Responsibilities in State**
   - AppState contains UI state (`maximized`)
   - Contains domain state (`current_temp`)
   - Contains infrastructure (`db_manager`, `config_manager`)
   - Contains coordination (`lock`, `active_tasks`)

3. **Route Handler Complexity**
   - `register_routes()` is 529 lines
   - Contains all route logic
   - Difficult to navigate

4. **Dual Mode Complexity**
   - Two parallel state systems
   - Two monitoring functions
   - Mode switching changes entire page structure

5. **Manager Ownership**
   - All managers owned by AppState
   - Initialized in constructor
   - Cleanup responsibility unclear

6. **Device Class Global State**
   - `DeviceClass` module-level variable
   - Thread-safe access pattern needed
   - Initialization timing critical

