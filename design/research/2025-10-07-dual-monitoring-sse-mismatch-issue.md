---
date: 2025-10-07
topic: "Dual Monitoring Start/Stop SSE Display Issue"
status: complete
jj_commit: f4877f033a66
---

# Research: Dual Monitoring Start/Stop SSE Display Issue

**Date**: 2025-10-07
**Research Topic**: Why dual monitoring shows N/A and JavaScript errors about null elements
**JJ Commit**: f4877f033a66

## Research Question

User reports that dual monitoring doesn't work - shows N/A in temperature view and browser console shows:
```
dual_sensor.js:10 Error updating dual temperature display: TypeError: Cannot set properties of null (setting 'outerHTML')
```

## Summary

**Root Cause Identified**: The `dual_sensor.js` script expects element `#dual-temp-displays` to exist, but when monitoring starts via `/start-dual-monitoring` route, the returned HTML structure doesn't include that element ID. The JavaScript SSE client tries to update a non-existent element, causing null reference errors and preventing temperature updates.

## Detailed Findings

### JavaScript SSE Client Expectations
**File**: `static/js/dual_sensor.js:8`

The JavaScript establishes an SSE connection and expects to update element `#dual-temp-displays`:

```javascript
window.dualTempEventSource = new EventSource('/dual-temperature-stream');

window.dualTempEventSource.onmessage = function(event) {
    try {
        const element = document.getElementById('dual-temp-displays');
        if (element) {
            element.outerHTML = event.data;  // Line 10 - fails here
        }
    } catch (e) {
        console.error('Error updating dual temperature display:', e);
    }
};
```

### UI Component Structure
**File**: `ui_components.py:271-323`

The `dual_temp_monitor_ui()` function creates the temperature display with this structure:

```python
return Div(
    H3("Temperature Monitoring"),
    Div(
        # Sensor displays here
        id="dual-temp-displays"  # Line 318 - This ID exists in the component
    ),
    Script(src="/static/js/dual_sensor.js"),  # Line 321 - Loads SSE client
    id="dual-temperature-display"  # Line 322 - Outer container ID
)
```

**Key Element IDs**:
- `#dual-temperature-display` - Outer Div container
- `#dual-temp-displays` - Inner Div containing sensor cards (target for SSE updates)
- `#sensor-1-temp-value` - Individual temperature value
- `#sensor-2-temp-value` - Individual temperature value

### Route Implementation Issue
**File**: `routes.py:1013-1032`

The `/start-dual-monitoring` route was recently modified to return updated controls alongside the temperature display:

```python
@rt("/start-dual-monitoring")
async def post():
    """Start dual sensor monitoring"""
    if state.sensor_manager and len(state.sensor_manager.state.get_connected_sensors()) >= 2:
        state.dual_monitoring = True
        task = asyncio.create_task(monitor_dual_sensors())
        state.add_task(task)

        # Return updated controls and temperature display
        return Div(
            dual_monitoring_controls(monitoring_active=True),  # Controls component
            dual_temp_monitor_ui(                             # Temperature display
                sensor1_temp=state.sensor_manager.state.current_temps.get("sensor_1"),
                sensor1_target=state.sensor_manager.state.target_temps.get("sensor_1"),
                sensor2_temp=state.sensor_manager.state.current_temps.get("sensor_2"),
                sensor2_target=state.sensor_manager.state.target_temps.get("sensor_2"),
            ),
            id="dual-monitoring-status"  # This wraps everything
        )
```

**The Problem**:
- HTMX target is `#dual-monitoring-status` (ui_components.py:372)
- The route returns a Div with `id="dual-monitoring-status"` that wraps both controls AND temperature display
- When this swaps in, it replaces the placeholder `#dual-monitoring-status` div
- The `dual_sensor.js` script inside `dual_temp_monitor_ui()` executes and looks for `#dual-temp-displays`
- However, the `#dual-temp-displays` element is nested inside the newly swapped content
- The SSE stream tries to update `#dual-temp-displays` but can't find it because...

**Actually, looking more carefully**:

The issue is that `dual_temp_monitor_ui()` is returned as part of the response, which means it SHOULD render with the `#dual-temp-displays` ID. Let me check the SSE route.

### SSE Stream Route
**File**: `routes.py:674-713`

```python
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

                        sensor_1_temp = state.sensor_manager.state.current_temps.get("sensor_1")
                        sensor_2_temp = state.sensor_manager.state.current_temps.get("sensor_2")
                        sensor_1_target = state.sensor_manager.state.target_temps.get("sensor_1")
                        sensor_2_target = state.sensor_manager.state.target_temps.get("sensor_2")

                        # Generate updated temperature displays
                        html_content = dual_temp_monitor_ui(
                            sensor1_temp=sensor_1_temp,
                            sensor1_target=sensor_1_target,
                            sensor2_temp=sensor_2_temp,
                            sensor2_target=sensor_2_target,
                        )

                        yield sse_message(html_content)

                    await asyncio.sleep(1)
```

**The Issue**: The SSE sends the FULL `dual_temp_monitor_ui()` component which includes:
1. The outer Div with `id="dual-temperature-display"`
2. The inner Div with `id="dual-temp-displays"`
3. The Script tag that loads `dual_sensor.js`

But the JavaScript expects to replace just the `#dual-temp-displays` inner div, not the entire component.

### Monitoring Function
**File**: `monitoring.py:156-252`

The `monitor_dual_sensors()` function:
- Runs when `state.dual_monitoring = True`
- Reads temperatures from connected sensors
- Updates `state.sensor_manager.state.current_temps`
- Logs to database
- **Does NOT directly trigger SSE updates** - those come from the SSE route polling state

### The Mismatch

**What happens**:
1. User clicks "Start Dual Monitoring" button
2. Route sets `state.dual_monitoring = True` and starts `monitor_dual_sensors()` task
3. Route returns Div containing controls + temperature display
4. HTMX swaps this into `#dual-monitoring-status`
5. The Script tag in `dual_temp_monitor_ui()` executes, creating EventSource
6. SSE route `/dual-temperature-stream` sends full `dual_temp_monitor_ui()` HTML
7. JavaScript tries to do: `document.getElementById('dual-temp-displays').outerHTML = event.data`
8. But `event.data` contains the FULL component (with nested Script tag), not just the inner div
9. This creates issues because:
   - It's trying to replace an inner div with a structure that contains that div
   - The Script tag gets re-executed on every update, creating multiple EventSource connections
   - Eventually the element reference becomes stale/null

## Code References

- `static/js/dual_sensor.js:8` - JavaScript looking for `#dual-temp-displays`
- `ui_components.py:318` - Where `#dual-temp-displays` ID is defined
- `ui_components.py:322` - Where `#dual-temperature-display` outer ID is defined
- `routes.py:1022-1030` - Start monitoring route returning full structure
- `routes.py:692` - SSE route sending full `dual_temp_monitor_ui()`
- `monitoring.py:156-252` - Dual sensor monitoring loop

## Architecture Pattern Issue

**Expected Pattern**:
- SSE should send just the data/content to update (the inner grid)
- JavaScript should update just that portion
- Script tag should NOT be part of the SSE stream (should load once)

**Current Pattern**:
- SSE sends entire component including Script tag
- JavaScript tries to replace inner div with outer component
- Script re-executes on every update, creating connection leak

## Component Interaction Flow

```
[User clicks Start]
    → /start-dual-monitoring route
    → Returns: Div(controls + dual_temp_monitor_ui(), id="dual-monitoring-status")
    → HTMX swaps into #dual-monitoring-status
    → Script tag executes → EventSource created
    → Connects to /dual-temperature-stream

[SSE Stream sends update every 1 second]
    → Generates full dual_temp_monitor_ui() HTML
    → Sends to JavaScript
    → JavaScript tries: document.getElementById('dual-temp-displays').outerHTML = fullHTML
    → ❌ Fails: trying to replace inner element with structure containing itself
```

## Test Mode Behavior

In test mode (`--test-mode`), `monitor_dual_sensors()`:
- Uses mock sensors
- Should update `state.sensor_manager.state.current_temps`
- Should work the same as real sensors for display purposes

The issue is not test mode specific - it's a structural problem with how SSE updates are handled.

## Related Files

- `static/js/dual_sensor.js` - Client-side SSE handler
- `ui_components.py` - Dual temperature display component
- `routes.py` - Start/stop routes and SSE stream
- `monitoring.py` - Background monitoring tasks
- `state_manager.py` - State management for sensor data
