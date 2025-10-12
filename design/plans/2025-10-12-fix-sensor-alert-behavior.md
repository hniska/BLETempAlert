---
date: 2025-10-12
topic: "Fix Sensor Alert Behavior - Default Target None and Simplify Controls"
status: approved
type: implementation_plan
jj_commit: c26bdabd5a562f07dce10bcf3c98f4cb355b039b
---

# Fix Sensor Alert Behavior Implementation Plan

**Date**: 2025-10-12
**Status**: Approved
**JJ Commit**: c26bdabd5a562f07dce10bcf3c98f4cb355b039b

## Overview

Fix two counter-intuitive alert behaviors in the temperature monitoring system:

1. **Default target temperature to `None`** - Currently, newly added sensors default to 25.0°C and immediately start alerting if room temperature is near that value. Sensors should not alert until a target is explicitly set.

2. **Simplify notification controls** - The current "Enable Notifications" and per-sensor "Alerts: Enabled" controls are confusing because they work independently. Simplify to:
   - Global: "Send External Notifications" (controls ntfy only)
   - Per-sensor: Setting a target temperature automatically enables alerts for that sensor
   - Add "Unset Target" button to remove sensor from alert stream

## Current State Analysis

### Key Discoveries:

1. **Default target of 25.0°C causes immediate alerts** (state_manager.py:200-205):
   - `add_sensor()` sets `target_temp=25.0` by default
   - If room temperature is ~23-27°C, approaching/target alerts fire immediately
   - No way to distinguish "target not set" from "target set to 25.0°C"

2. **Notification controls are independent** (monitoring.py:11-23):
   - `state.notifications_enabled` controls ntfy external notifications
   - `state.alerts_enabled[sensor_id]` controls per-sensor UI/audio alerts
   - These work independently, causing confusion about which alerts are active

3. **Alert logic already checks for None** (monitoring.py:307-323):
   - Code checks `if target_temp is not None:` before alerting
   - This means changing default to `None` will work correctly

4. **UI shows target temperature** (ui_components.py:371, 406):
   - Currently shows "Target: 25.0°C" or "Not set"
   - Need to ensure "Not Set" displays when `None`

## Desired End State

**Behavior After Implementation:**
- Add sensor → target is `None` → no alerts for this sensor
- Set target to 25.0°C → sensor joins alert stream (UI + audio + ntfy if enabled)
- Unset target → sensor leaves alert stream
- "Send External Notifications" toggle controls ntfy only, not UI alerts
- No confusing per-sensor "Alerts: Enabled" checkbox

**Verification:**
1. Add new sensor → "Target: Not Set" shown → no alerts fire
2. Set target to 25°C → alerts fire when approaching/reaching target
3. Unset target → alerts stop immediately
4. Toggle "Send External Notifications" → only affects ntfy, UI alerts still fire

## What We're NOT Doing

- NOT changing the core alert logic in `handle_sensor_notifications()`
- NOT modifying the global "Mute All Alerts" functionality
- NOT changing database schema (target_temp already supports NULL)
- NOT removing the ability to have per-sensor control (target presence provides this)

## Implementation Approach

Use a phased approach to minimize risk:
1. Change default target to None (low risk - alert logic already handles this)
2. Add Unset Target button (new functionality, isolated)
3. Rename notification control (UI-only change)
4. Remove redundant per-sensor checkbox (cleanup)

Each phase is independently verifiable and can be tested before moving to the next.

---

## Phase 1: Change Default Target Temperature to None

### Overview
Change the default target temperature from 25.0°C to `None` so sensors don't alert until explicitly configured.

### Changes Required:

#### 1. state_manager.py - MultiSensorState.add_sensor()
**File**: `state_manager.py`
**Lines**: 200-205
**Changes**: Change default parameter from `target_temp: float` to `target_temp: Optional[float]`, default to `None`

```python
def add_sensor(self, sensor_id: str, name: str, target_temp: Optional[float] = None) -> None:
    """Add a sensor to the application state"""
    self.sensors[sensor_id] = None  # Will hold device object when connected
    self.sensor_names[sensor_id] = name
    self.target_temps[sensor_id] = target_temp  # Now can be None
    self.connection_states[sensor_id] = "disconnected"
```

**Integration Points**:
- Called by routes.py `/sensors/add` endpoint
- Called by AppState.__init__() for sensor_1 initialization

#### 2. state_manager.py - AppState.__init__()
**File**: `state_manager.py`
**Lines**: 69-74
**Changes**: Remove the default `target_temp=25.0` when initializing sensor_1

```python
# Initialize default sensor_1 for multi-sensor system
logger.info("Initializing sensor_1")
self.sensor_state.add_sensor(
    sensor_id="sensor_1",
    name="Sensor 1",
    target_temp=None  # Changed from 25.0
)
```

#### 3. routes.py - /sensors/add endpoint
**File**: `routes.py`
**Lines**: 347-381
**Changes**: Pass `target_temp=None` or the user-provided value

```python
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
```

#### 4. ui_components.py - Display "Target: Not Set"
**File**: `ui_components.py`
**Lines**: Multiple locations (371, 406, 51, 845)
**Changes**: Ensure all target temperature displays show "Not Set" when `None`

Already correctly implemented at:
- Line 51: `P(f"{target_temp:.1f}°C" if target_temp is not None else "Not set")`
- Line 371: `f"Target: {target_temp:.1f}°C" if target_temp is not None else "No target"`
- Line 406: `f"Target: {target_temp:.1f}°C" if target_temp is not None else "Not set"`
- Line 845: `f"Target: {target_temp:.1f}°C" if target_temp is not None else "No target"`

**Verification**: Code review confirms these lines already handle None correctly.

### Success Criteria:

#### Automated Verification:
- [x] Tests pass: `pytest tests/unit/ -v`
- [x] Type checking passes: `python -m py_compile state_manager.py routes.py`

#### Manual Verification:
- [x] Add new sensor → UI shows "Target: Not Set"
- [x] Monitoring can start with target=None (no crash)
- [x] No alerts fire when target is None
- [x] Existing sensors with targets still work correctly

---

## Phase 2: Add "Unset Target" Button

### Overview
Add functionality to reset a sensor's target temperature back to `None`, removing it from the alert stream.

### Changes Required:

#### 1. routes.py - Add /sensors/{sensor_id}/target/unset endpoint
**File**: `routes.py`
**Insert after**: Line 345 (after `/sensors/{sensor_id}/target` endpoint)
**Changes**: Add new POST endpoint to unset target

```python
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
```

#### 2. ui_components.py - Add Unset button to sensor_management_ui()
**File**: `ui_components.py`
**Lines**: 719-741 (target_form section)
**Changes**: Add "Unset" button next to "Set" button

```python
# Target temp form with Set and Unset buttons
target_form = Form(
    Div(
        Label("Target (°C):", style="font-size: 0.875rem; margin-right: 0.5rem;"),
        Input(
            type="number",
            step="0.1",
            name="target_temp",
            value=str(target_temp) if target_temp is not None else "",
            placeholder="Not set",
            style="width: 80px; display: inline-block; margin-right: 0.5rem;"
        ),
        Button(
            "Set",
            type="submit",
            cls="primary",
            style="padding: 0.25rem 0.5rem; font-size: 0.875rem; margin-right: 0.25rem;"
        ),
        Button(
            "Unset",
            type="button",
            cls="secondary outline",
            style="padding: 0.25rem 0.5rem; font-size: 0.875rem;",
            hx_post=f"/sensors/{sensor_id}/target/unset",
            hx_target="#sensor-management-container",
            hx_swap="outerHTML",
            disabled=(target_temp is None)  # Disable if already None
        ),
        style="display: flex; align-items: center;"
    ),
    hx_post=f"/sensors/{sensor_id}/target",
    hx_target="#sensor-management-container",
    hx_swap="outerHTML"
)
```

#### 3. ui_components.py - Add Unset to focused_sensor_display()
**File**: `ui_components.py`
**Lines**: 382-421 (focused_sensor_display function)
**Changes**: Add small "Unset Target" link/button below target display

```python
def focused_sensor_display(sensor_id: str, total_sensor_count: int) -> Article:
    """Large focused sensor display with responsive font sizing"""
    current_temp = state.sensor_state.current_temps.get(sensor_id)
    target_temp = state.sensor_state.target_temps.get(sensor_id)
    last_update = state.sensor_state.last_updates.get(sensor_id)
    sensor_name = state.sensor_state.sensor_names.get(sensor_id, sensor_id)

    # Responsive font size
    temp_font_size = get_focused_font_size(total_sensor_count)

    # Target display with unset option
    if target_temp is not None:
        target_display = Div(
            P(
                f"Target: {target_temp:.1f}°C",
                style="font-size: 1.25rem; color: var(--muted-color); text-align: center; margin: 0.5rem 0;"
            ),
            Button(
                "Unset Target",
                cls="secondary outline",
                style="font-size: 0.75rem; padding: 0.25rem 0.5rem;",
                hx_post=f"/sensors/{sensor_id}/target/unset",
                hx_target=".focus-mode-layout",
                hx_swap="outerHTML"
            ),
            style="text-align: center;"
        )
    else:
        target_display = P(
            "Target: Not Set",
            style="font-size: 1.25rem; color: var(--muted-color); text-align: center; margin: 0.5rem 0;"
        )

    return Article(
        Div(
            H4(sensor_name, style="margin: 0 0 1rem 0; text-align: center;"),
            P(
                f"{current_temp:.1f}°C" if current_temp is not None else "N/A",
                style=f"font-size: {temp_font_size}; font-weight: bold; margin: 0; text-align: center;"
            ),
            target_display,
            P(
                f"Last Update: {last_update.strftime('%H:%M:%S')}" if last_update else "No updates yet",
                style="font-size: 0.875rem; color: var(--muted-color); text-align: center; margin: 0;"
            ),
            style="text-align: center;"
        ),
        cls="card focused-sensor-display",
        id=f"{sensor_id}-focused-display"
    )
```

### Success Criteria:

#### Automated Verification:
- [x] Tests pass: `pytest tests/unit/ -v`
- [x] Route exists and responds: Test `/sensors/sensor_1/target/unset` endpoint

#### Manual Verification:
- [x] Set target to 25°C → "Unset" button appears and is enabled
- [x] Click "Unset" → target changes to "Not Set"
- [x] Alerts stop firing after unsetting
- [x] "Unset" button is disabled when target is already None

---

## Phase 3: Rename Notification Control Label

### Overview
Rename "Enable Notifications" to "Send External Notifications" to clarify that it only controls ntfy, not UI alerts.

### Changes Required:

#### 1. ui_components.py - notification_controls()
**File**: `ui_components.py`
**Lines**: 528-555
**Changes**: Update label text and add help text

```python
def notification_controls(notifications_enabled: bool) -> Div:
    """Generate notification controls UI with PicoCSS styling

    Args:
        notifications_enabled: Current state of notifications

    Returns:
        Div: Container with notification controls
    """
    return Div(
        H3("Notifications"),
        Form(
            Label(
                Input(
                    type="checkbox",
                    name="notifications_enabled",
                    checked=notifications_enabled,
                    role="switch"  # PicoCSS switch role
                ),
                "Send External Notifications"  # Changed from "Enable Notifications"
            ),
            hx_post="/toggle-notifications",
            hx_trigger="change",
            hx_swap="none"
        ),
        P(
            "Controls ntfy push notifications only. UI alerts are controlled by sensor target settings.",
            style="font-size: 0.75rem; color: var(--muted-color); margin-top: 0.5rem;"
        ),
        cls="card",  # PicoCSS card component
        id="notification-controls"
    )
```

### Success Criteria:

#### Automated Verification:
- [x] Tests pass: `pytest tests/unit/ -v`
- [x] Code compiles: `python -m py_compile ui_components.py`

#### Manual Verification:
- [x] UI shows "Send External Notifications" instead of "Enable Notifications"
- [x] Help text is visible and explains the control
- [x] Toggle still works correctly

---

## Phase 4: Remove Per-Sensor Alert Checkbox

### Overview
Remove the redundant per-sensor "Alerts: Enabled" checkbox since alert control is now implicit (target set = alerts enabled).

### Changes Required:

#### 1. ui_components.py - Remove alert indicator from compact_sensor_card()
**File**: `ui_components.py`
**Lines**: 112-113, 125
**Changes**: Remove alert indicator emoji logic

Delete these lines:
```python
# Alert indicator
alerts_enabled = state.alerts_enabled.get(sensor_id, True)
alert_indicator = "🔔" if alerts_enabled else "🔕"
```

And:
```python
P(alert_indicator, style="text-align: center; margin: 0;"),
```

**Note**: The `sensor_management_card()` function (lines 122-269) is deprecated/unused code and doesn't appear in the UI. It can be removed as cleanup, but is not necessary for this fix.

#### 2. ui_components.py - Remove alert status from focused_sensor_display()
**File**: `ui_components.py`
**Lines**: 144-147, 160-163
**Changes**: Remove alert_status display

Delete these lines:
```python
# Alert status
alerts_enabled = state.alerts_enabled.get(sensor_id, True)
global_muted = state.alerts_muted
alert_status = "Disabled" if not alerts_enabled or global_muted else "Enabled"
alert_color = "var(--muted-color)" if not alerts_enabled or global_muted else "var(--form-element-valid-border-color)"
```

And:
```python
P(
    f"Alerts: {alert_status}",
    style=f"font-size: 1rem; color: {alert_color}; text-align: center; margin: 0.5rem 0;"
),
```

#### 3. routes.py - Remove /sensors/{sensor_id}/alerts endpoint
**File**: `routes.py`
**Lines**: 446-474
**Changes**: Delete entire endpoint

Delete:
```python
@rt("/sensors/{sensor_id}/alerts")
async def post(sensor_id: str, enabled: Optional[str] = None, session=None):
    """Toggle per-sensor alerts"""
    logger.info(f"Toggling alerts for sensor {sensor_id}: {enabled}")

    try:
        # Convert string to boolean
        alerts_enabled = enabled == "on"

        # Update alerts state
        state.alerts_enabled[sensor_id] = alerts_enabled
        logger.info(f"Alerts for sensor {sensor_id} set to {alerts_enabled}")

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

    except Exception as e:
        error_msg = f"Error toggling alerts for sensor {sensor_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return Div(f"Error: {str(e)}", cls="card")
```

#### 4. state_manager.py - Remove alerts_enabled dict
**File**: `state_manager.py`
**Lines**: 59
**Changes**: Remove alerts_enabled dict initialization

Delete:
```python
self.alerts_enabled: Dict[str, bool] = {}  # sensor_id -> alerts on/off (in-memory)
```

#### 5. monitoring.py - Update should_alert() function
**File**: `monitoring.py`
**Lines**: 11-23
**Changes**: Remove per-sensor alerts check, only check global mute and target presence

```python
def should_alert(sensor_id: str, target_temp: Optional[float]) -> bool:
    """Check if alerts should be emitted for a sensor

    Returns False if:
    - Global alerts are muted
    - Target temperature is not set (None)
    """
    # Check global mute first
    if state.alerts_muted:
        return False

    # Check if target is set (replaces per-sensor alerts_enabled)
    return target_temp is not None
```

#### 6. monitoring.py - Update should_alert() call site
**File**: `monitoring.py`
**Lines**: 314
**Changes**: Pass target_temp to should_alert()

```python
if state.notifications_enabled and should_alert(sensor_id, target_temp):
```

### Success Criteria:

#### Automated Verification:
- [x] Tests pass: `pytest tests/unit/ -v`
- [x] Type checking passes: `python -m py_compile state_manager.py routes.py monitoring.py ui_components.py`
- [x] No references to `alerts_enabled` remain: `grep -r "alerts_enabled" --exclude-dir=design --exclude-dir=.git`

#### Manual Verification:
- [x] No "Enable Alerts" checkbox visible in sensor management
- [x] No alert status displayed in focused sensor view
- [x] No alert indicator emoji in compact cards
- [x] Alerts still fire when target is set
- [x] Global "Mute All Alerts" still works

---

## Testing Strategy

### Unit Tests:
- `tests/unit/test_state_manager.py`:
  - Test `add_sensor()` with `target_temp=None`
  - Test target temperature can be set to None and back to a value
- `tests/unit/test_monitoring_notifications.py`:
  - Test `should_alert()` returns False when target is None
  - Test `should_alert()` returns True when target is set and global not muted
  - Test `handle_sensor_notifications()` doesn't fire when target is None

### Integration Tests:
- `tests/e2e/test_multi_sensor_workflow.py`:
  - Test adding sensor with no target → no alerts
  - Test setting target → alerts fire
  - Test unsetting target → alerts stop
  - Test "Send External Notifications" toggle

### Manual Testing Steps:
1. **Add sensor workflow**:
   - Add new sensor → verify "Target: Not Set" shown
   - Start monitoring → verify no alerts fire
   - Set target to 25°C → verify alerts fire when threshold met
   - Unset target → verify alerts stop

2. **Notification controls**:
   - Verify label says "Send External Notifications"
   - Toggle OFF → verify ntfy notifications stop but UI alerts continue
   - Toggle ON → verify ntfy notifications resume

3. **Per-sensor control removal**:
   - Verify no "Enable Alerts" checkbox in sensor management
   - Verify no alert status in focused display
   - Verify no alert emoji in compact cards

4. **Regression testing**:
   - Verify existing sensors still work
   - Verify multi-sensor monitoring still works
   - Verify global "Mute All Alerts" still works
   - Verify database logging still works

## Performance Considerations

- No performance impact expected - removing dict lookups slightly improves performance
- Alert logic simplified (one less condition to check)

## Migration Notes

**No database migration required** - `target_temp` column already supports NULL values.

**State migration on startup**:
- Existing sensors with `target_temp=25.0` will continue alerting (no breaking change)
- New sensors will have `target_temp=None` (new behavior)
- `alerts_enabled` dict removal is transparent (not persisted to disk)

## Risk Assessment

### Technical Risks:
- **Risk**: Breaking existing sensors with targets set
  - **Mitigation**: Existing sensors keep their target values, only new sensors default to None

- **Risk**: UI doesn't handle None correctly in all places
  - **Mitigation**: Code review confirmed all display locations already handle None

- **Risk**: Tests fail due to default value change
  - **Mitigation**: Update tests to explicitly set target_temp where needed

### Implementation Risks:
- **Risk**: Forgetting to update all UI locations for Unset button
  - **Mitigation**: Systematic grep for all target display locations

- **Risk**: Breaking alert logic by removing alerts_enabled
  - **Mitigation**: should_alert() function provides same functionality with target_temp check

## References

- Original requirement: User request in conversation
- Related research: `./design/research/2025-10-07-research-enable-notifications.md`
- Alert system design: `./design/plans/2025-10-08-simplified-two-state-alerts.md`
- Current implementation:
  - `state_manager.py:200-205` (add_sensor)
  - `monitoring.py:11-23` (should_alert)
  - `monitoring.py:307-323` (alert triggering)
  - `ui_components.py:528-555` (notification_controls)
