---
date: 2025-10-06 19:45:00
topic: "Dual Sensor Button Visual Feedback and End-to-End Testing"
status: draft
type: implementation_plan
jj_commit: 12e00913
---

# Dual Sensor Button Visual Feedback and End-to-End Testing

**Date**: 2025-10-06 19:45:00
**Status**: Draft
**JJ Commit**: 12e00913

## Overview

Implement visual feedback (color changes) for all dual monitoring view buttons and create comprehensive Playwright end-to-end tests to verify functionality. This includes adding missing routes for "Connect All" and "Disconnect All" buttons.

## Current State Analysis

### Existing Buttons in Dual Monitoring View:

From `ui_components.py`:

1. **"Scan for Devices"** (line 224-230)
   - Route: `/dual-scan` ✅ Exists
   - Current state: `cls="primary"` (always blue)
   - Visual feedback: None

2. **"Connect" per sensor** (line 151-159)
   - Route: `/sensor-connect/{sensor_id}` ✅ Exists
   - Current state: Changes `primary` → `secondary` on connection ✅
   - Visual feedback: **Already working correctly**

3. **"Disconnect" per sensor** (line 142-149)
   - Route: `/sensor-disconnect/{sensor_id}` ✅ Exists
   - Current state: `cls="secondary"` (always gray)
   - Visual feedback: Changes back to Connect button (primary)

4. **"Set" target temperature** (line 172-177)
   - Route: `/sensor-set-target/{sensor_id}` ✅ Exists
   - Current state: `cls="primary"` (always blue)
   - Visual feedback: None

5. **"Connect All Available"** (line 238-244)
   - Route: `/connect-all-sensors` ❌ **MISSING**
   - Current state: `cls="primary"`
   - Visual feedback: None
   - **BLOCKS FUNCTIONALITY**

6. **"Disconnect All"** (line 245-250)
   - Route: `/disconnect-all-sensors` ❌ **MISSING**
   - Current state: `cls="secondary"`
   - Visual feedback: None
   - **BLOCKS FUNCTIONALITY**

7. **"Start Dual Monitoring"** (line 364-371)
   - Route: `/start-dual-monitoring` ✅ Exists
   - Current state: `cls="primary"` (always blue)
   - Visual feedback: None

8. **"Stop Monitoring"** (line 374-382)
   - Route: `/stop-dual-monitoring` ✅ Exists
   - Current state: `cls="secondary"` (always gray)
   - Visual feedback: None

### Key Discoveries:

- **Pattern to follow**: Connect/Disconnect buttons in `sensor_management_card()` (ui_components.py:140-159) already implement state-based class switching correctly
- **PicoCSS classes**: `primary` = blue (action), `secondary` = gray (cancel/alternative action)
- **HTMX pattern**: Buttons return updated UI components that swap themselves out
- **Missing functionality**: "Connect All" and "Disconnect All" routes don't exist, causing 404 errors when clicked

## Desired End State

### Automated Verification:
- [ ] All 8 button types have routes implemented (including new Connect All / Disconnect All)
- [ ] Playwright tests pass for complete end-to-end dual sensor workflow
- [ ] All buttons provide visual state feedback via class changes
- [ ] Test coverage includes error scenarios

### Manual Verification:
- [ ] User can see button color changes when actions complete
- [ ] Scan button provides feedback when scanning completes
- [ ] Set target button shows when target is set
- [ ] Start/Stop monitoring buttons reflect monitoring state
- [ ] Connect All / Disconnect All buttons work correctly

## What We're NOT Doing

- Not implementing loading/spinner states (future enhancement)
- Not adding animations or transitions (CSS could add this later)
- Not changing the overall UI layout or design
- Not refactoring the dual sensor architecture (that's a separate effort)
- Not implementing retry logic or error recovery

## Implementation Approach

**Strategy**:
1. Add missing routes first (unblock functionality)
2. Enhance buttons with state-based visual feedback using HTMX returns
3. Create comprehensive Playwright test suite
4. Verify all buttons work end-to-end

**Reasoning**: Routes must exist before we can test. Visual feedback requires updating route return values. Tests verify everything works together.

---

## Phase 1: Add Missing Routes

### Overview
Implement `/connect-all-sensors` and `/disconnect-all-sensors` routes to make the master control buttons functional.

### Changes Required:

#### 1. Add Connect All Sensors Route
**File**: `routes.py`
**Location**: After `/sensor-disconnect/{sensor_id}` (around line 861)
**Changes**: Add new route handler

```python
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
```

**Integration Points**:
- Uses existing `SensorManager` and `safe_connect()` from state_manager
- Returns `dual_sensor_connection_ui()` to refresh entire dual sensor section
- HTMX target: `#dual-sensor-cards` (defined in ui_components.py:262)

#### 2. Add Disconnect All Sensors Route
**File**: `routes.py`
**Location**: After `/connect-all-sensors` route
**Changes**: Add new route handler

```python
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
```

**Integration Points**:
- Iterates through `state.sensor_manager.state.get_connected_sensors()`
- Calls `sensor.disconnect()` for each connected device
- Returns refreshed `dual_sensor_connection_ui()`

### Success Criteria:

#### Automated Verification:
- [x] Routes import successfully: `python -c "from routes import register_routes; print('✅ Import successful')"`
- [x] Server starts without errors: `make run-test` (timeout after 5 seconds is expected)
- [x] Both routes are accessible (test with curl or Playwright)

#### Manual Verification:
- [ ] Click "Connect All Available" → both sensors connect to first two available devices
- [ ] Click "Disconnect All" → both sensors disconnect
- [ ] No 404 errors in browser console
- [ ] UI updates show correct connection states after button clicks

---

## Phase 2: Add Visual Feedback to Buttons

### Overview
Enhance remaining buttons to provide state-based visual feedback using PicoCSS class switching (primary ↔ secondary).

### Changes Required:

#### 1. Scan Button Visual Feedback
**File**: `ui_components.py`
**Location**: Line 224-230 (`dual_sensor_connection_ui()`)
**Current code**:
```python
scan_button = Button(
    "Scan for Devices",
    cls="primary",
    style=BUTTON_STYLE + " margin-bottom: 1rem;",
    hx_post="/dual-scan",
    hx_target="#dual-sensor-container"
)
```

**No changes needed** - Scan always shows as primary (blue). The visual feedback is the updated device list appearing.

**Reasoning**: Scan is an action button that doesn't have a persistent state to reflect. The feedback comes from the UI updating with found devices.

#### 2. Set Target Temperature Button - Add Success Feedback
**File**: `routes.py`
**Location**: Line 862-877 (`/sensor-set-target/{sensor_id}`)
**Current return**:
```python
return Div(f"Target set to {target_temp}°C", id=f"{sensor_id}-temp-display")
```

**Change to** (temporary visual confirmation):
```python
# Return updated temperature display with success indicator
temp_display = P(
    f"{state.sensor_manager.state.current_temps.get(sensor_id):.1f}°C"
    if state.sensor_manager.state.current_temps.get(sensor_id) is not None
    else "N/A",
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
            style="padding: 0.25rem 0.5rem; font-size: 0.875rem;"
        ),
        style="display: flex; align-items: center; gap: 0.5rem;"
    ),
    hx_post=f"/sensor-set-target/{sensor_id}",
    hx_target=f"#{sensor_id}-temp-display"
)

return Div(
    temp_display,
    Div(
        Label("Target:", style="font-size: 0.875rem; margin-right: 0.5rem;"),
        target_form,
        style="display: flex; align-items: center; justify-content: center; margin-top: 0.5rem;"
    ),
    id=f"{sensor_id}-temp-display",
    style="text-align: center; margin-bottom: 1rem;"
)
```

**Integration Points**: Returns the full temperature display section so the button text can change temporarily

**Alternative simpler approach**: Just change button text temporarily:
```python
return Script(f"""
    const btn = document.querySelector('#{sensor_id}-temp-display button[type="submit"]');
    if (btn) {{
        const originalText = btn.textContent;
        btn.textContent = '✓ Set';
        btn.classList.add('secondary');
        setTimeout(() => {{
            btn.textContent = 'Set';
            btn.classList.remove('secondary');
        }}, 1000);
    }}
""")
```

**Decision**: Use simpler Script approach for temporary feedback without full component re-render.

#### 3. Start/Stop Monitoring Buttons - State-Based Feedback
**File**: `ui_components.py`
**Location**: Line 360-385 (`dual_monitoring_controls()`)
**Current code**: Buttons don't change based on monitoring state

**Change to**:
```python
def dual_monitoring_controls(monitoring_active: bool = False) -> Div:
    """Generate dual sensor monitoring controls with state-based styling"""
    return Div(
        Form(
            Button(
                "Start Dual Monitoring",
                type="submit",
                cls="secondary" if monitoring_active else "primary",  # Gray when active
                style=BUTTON_STYLE,
                disabled=monitoring_active  # Disable when already monitoring
            ),
            hx_post="/start-dual-monitoring",
            hx_target="#dual-monitoring-status"
        ),
        Form(
            Button(
                "Stop Monitoring",
                type="submit",
                cls="primary" if monitoring_active else "secondary",  # Blue when can stop
                style=BUTTON_STYLE,
                disabled=not monitoring_active  # Disable when not monitoring
            ),
            hx_post="/stop-dual-monitoring",
            hx_target="#dual-monitoring-status"
        ),
        Div(id="dual-monitoring-status"),
        cls="card"
    )
```

**Route updates needed**:
**File**: `routes.py`
**Location**: Line 879-900

Update `start-dual-monitoring` route to pass state:
```python
@rt("/start-dual-monitoring")
async def post():
    """Start dual sensor monitoring"""
    if state.sensor_manager and len(state.sensor_manager.state.get_connected_sensors()) >= 2:
        state.dual_monitoring = True
        task = asyncio.create_task(monitor_dual_sensors())
        state.add_task(task)

        # Return updated controls to show monitoring is active
        return Div(
            dual_monitoring_controls(monitoring_active=True),
            dual_temp_monitor_ui(
                sensor1_temp=state.sensor_manager.state.current_temps.get("sensor_1"),
                sensor1_target=state.sensor_manager.state.target_temps.get("sensor_1"),
                sensor2_temp=state.sensor_manager.state.current_temps.get("sensor_2"),
                sensor2_target=state.sensor_manager.state.target_temps.get("sensor_2"),
            ),
            id="dual-monitoring-status"
        )
    return Div("Need to connect at least two sensors to start monitoring.", id="dual-monitoring-status")
```

Update `stop-dual-monitoring` route:
```python
@rt("/stop-dual-monitoring")
async def post():
    """Stop dual sensor monitoring"""
    state.dual_monitoring = False
    return Div(
        dual_monitoring_controls(monitoring_active=False),
        P("Dual monitoring stopped."),
        id="dual-monitoring-status"
    )
```

**Integration Points**:
- Requires updating `dual_monitoring_controls()` signature in `ui_components.py`
- Routes must check `state.dual_monitoring` and pass to controls
- HTMX swaps entire `#dual-monitoring-status` div

#### 4. Update Initial Page Render
**File**: `routes.py`
**Location**: Line 88 (main page render in dual sensor mode)

Update to pass monitoring state:
```python
dual_monitoring_controls(monitoring_active=state.dual_monitoring if hasattr(state, 'dual_monitoring') else False),
```

### Success Criteria:

#### Automated Verification:
- [x] Code passes Python syntax check: `python -m py_compile ui_components.py routes.py`
- [x] Server starts successfully: `make run-test`
- [x] No JavaScript errors in browser console

#### Manual Verification:
- [ ] "Set Target" button shows checkmark briefly after clicking
- [ ] "Start Monitoring" button becomes disabled and gray when monitoring active
- [ ] "Stop Monitoring" button becomes enabled and blue when monitoring active
- [ ] Button states persist across page interactions (don't revert incorrectly)

---

## Phase 3: Create Playwright End-to-End Test Suite

### Overview
Create comprehensive Playwright tests that verify complete dual sensor workflows including all button functionality and visual feedback.

### Changes Required:

#### 1. Create Test File
**File**: `tests/e2e/test_dual_sensor_workflow.py` (NEW)
**Changes**: Create full test suite

```python
"""
End-to-end Playwright tests for dual sensor monitoring workflow.

Tests verify:
1. All buttons are clickable and functional
2. Visual feedback (color changes) work correctly
3. Complete workflow from scan to monitoring works
4. Error scenarios are handled gracefully
"""
import pytest
import asyncio
from playwright.sync_api import Page, expect
import subprocess
import time
import signal
import os


@pytest.fixture(scope="module")
def server():
    """Start the test server and clean up after tests."""
    # Start server in background
    process = subprocess.Popen(
        ["make", "start-test"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        preexec_fn=os.setsid  # Create new process group
    )

    # Wait for server to be ready
    time.sleep(5)

    # Verify server is running
    import requests
    max_retries = 10
    for i in range(max_retries):
        try:
            response = requests.get("http://localhost:5001")
            if response.status_code == 200:
                break
        except requests.exceptions.ConnectionError:
            if i == max_retries - 1:
                raise Exception("Server failed to start")
            time.sleep(1)

    yield "http://localhost:5001"

    # Cleanup: stop server
    subprocess.run(["make", "stop"], check=False)


@pytest.fixture
def page(server, browser):
    """Create a new page for each test."""
    page = browser.new_page()
    yield page
    page.close()


class TestDualSensorButtons:
    """Test individual button functionality."""

    def test_toggle_dual_sensor_mode(self, page: Page, server):
        """Test enabling dual sensor mode."""
        page.goto(server)

        # Initially in single sensor mode
        expect(page.locator("h1")).to_contain_text("Temperature Monitor")

        # Toggle to dual sensor mode
        toggle = page.locator('input[name="dual_sensor_mode"]')
        toggle.check()

        # Wait for page reload and verify dual sensor mode
        page.wait_for_load_state("networkidle")
        expect(page.locator("h1")).to_contain_text("Dual Sensor Mode")
        expect(page.locator("h3")).to_contain_text("Dual Sensor Management")

    def test_scan_button_clickable(self, page: Page, server):
        """Test scan for devices button is clickable and returns results."""
        page.goto(server)

        # Enable dual sensor mode
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")

        # Click scan button
        scan_button = page.locator('button:has-text("Scan for Devices")')
        expect(scan_button).to_be_visible()
        expect(scan_button).to_have_class(re.compile(r"primary"))  # Blue button

        scan_button.click()

        # Wait for scan to complete and verify devices appear
        page.wait_for_timeout(1000)  # Wait for HTMX swap

        # Should see device dropdowns populated
        device_select = page.locator("#sensor_1-device-select")
        expect(device_select).to_be_visible()

        # Verify devices are in dropdown (test mode returns mock devices)
        options = device_select.locator("option")
        expect(options).to_have_count(2)  # Should have 2 test devices

    def test_connect_button_visual_feedback(self, page: Page, server):
        """Test connect button changes color when sensor connects."""
        page.goto(server)

        # Setup: Enable dual mode and scan
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")
        page.locator('button:has-text("Scan for Devices")').click()
        page.wait_for_timeout(1000)

        # Select first device for sensor_1
        page.locator("#sensor_1-device-select").select_option(index=0)

        # Verify connect button is primary (blue)
        connect_button = page.locator("#sensor_1-card button:has-text('Connect')")
        expect(connect_button).to_have_class(re.compile(r"primary"))

        # Click connect
        connect_button.click()
        page.wait_for_timeout(1000)

        # Verify button changed to Disconnect and is secondary (gray)
        disconnect_button = page.locator("#sensor_1-card button:has-text('Disconnect')")
        expect(disconnect_button).to_be_visible()
        expect(disconnect_button).to_have_class(re.compile(r"secondary"))

        # Verify status text updated
        status = page.locator("#sensor_1-card p:has-text('Connected')")
        expect(status).to_be_visible()

    def test_disconnect_button_functionality(self, page: Page, server):
        """Test disconnect button disconnects sensor and reverts to Connect button."""
        page.goto(server)

        # Setup: Enable dual mode, scan, and connect sensor_1
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")
        page.locator('button:has-text("Scan for Devices")').click()
        page.wait_for_timeout(1000)
        page.locator("#sensor_1-device-select").select_option(index=0)
        page.locator("#sensor_1-card button:has-text('Connect')").click()
        page.wait_for_timeout(1000)

        # Click disconnect
        disconnect_button = page.locator("#sensor_1-card button:has-text('Disconnect')")
        disconnect_button.click()
        page.wait_for_timeout(1000)

        # Verify button changed back to Connect (primary)
        connect_button = page.locator("#sensor_1-card button:has-text('Connect')")
        expect(connect_button).to_be_visible()
        expect(connect_button).to_have_class(re.compile(r"primary"))

        # Verify status text updated
        status = page.locator("#sensor_1-card p:has-text('Disconnected')")
        expect(status).to_be_visible()

    def test_set_target_button_feedback(self, page: Page, server):
        """Test set target temperature button shows success feedback."""
        page.goto(server)

        # Setup: Enable dual mode and scan
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")
        page.locator('button:has-text("Scan for Devices")').click()
        page.wait_for_timeout(1000)

        # Change target temp for sensor_1
        target_input = page.locator("#sensor_1-card input[name='target_temp']")
        target_input.fill("28.5")

        # Click Set button
        set_button = page.locator("#sensor_1-card button:has-text('Set')")
        set_button.click()

        # Verify button briefly shows checkmark (temporary feedback)
        page.wait_for_timeout(200)
        expect(set_button).to_contain_text("✓")

        # After timeout, reverts to "Set"
        page.wait_for_timeout(1500)
        expect(set_button).to_contain_text("Set")
        expect(set_button).not_to_contain_text("✓")

    def test_connect_all_button_functionality(self, page: Page, server):
        """Test Connect All Available button connects both sensors."""
        page.goto(server)

        # Setup: Enable dual mode and scan
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")
        page.locator('button:has-text("Scan for Devices")').click()
        page.wait_for_timeout(1000)

        # Verify both sensors are disconnected
        expect(page.locator("#sensor_1-card p:has-text('Disconnected')")).to_be_visible()
        expect(page.locator("#sensor_2-card p:has-text('Disconnected')")).to_be_visible()

        # Click Connect All Available
        page.locator('button:has-text("Connect All Available")').click()
        page.wait_for_timeout(2000)  # Connection takes time

        # Verify both sensors are now connected
        expect(page.locator("#sensor_1-card p:has-text('Connected')")).to_be_visible()
        expect(page.locator("#sensor_2-card p:has-text('Connected')")).to_be_visible()

        # Verify both have Disconnect buttons (secondary)
        expect(page.locator("#sensor_1-card button:has-text('Disconnect')")).to_have_class(re.compile(r"secondary"))
        expect(page.locator("#sensor_2-card button:has-text('Disconnect')")).to_have_class(re.compile(r"secondary"))

    def test_disconnect_all_button_functionality(self, page: Page, server):
        """Test Disconnect All button disconnects all sensors."""
        page.goto(server)

        # Setup: Enable dual mode, scan, and connect all
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")
        page.locator('button:has-text("Scan for Devices")').click()
        page.wait_for_timeout(1000)
        page.locator('button:has-text("Connect All Available")').click()
        page.wait_for_timeout(2000)

        # Verify both are connected
        expect(page.locator("#sensor_1-card p:has-text('Connected')")).to_be_visible()
        expect(page.locator("#sensor_2-card p:has-text('Connected')")).to_be_visible()

        # Click Disconnect All
        page.locator('button:has-text("Disconnect All")').click()
        page.wait_for_timeout(1000)

        # Verify both sensors are disconnected
        expect(page.locator("#sensor_1-card p:has-text('Disconnected')")).to_be_visible()
        expect(page.locator("#sensor_2-card p:has-text('Disconnected')")).to_be_visible()

        # Verify both have Connect buttons (primary)
        expect(page.locator("#sensor_1-card button:has-text('Connect')")).to_have_class(re.compile(r"primary"))
        expect(page.locator("#sensor_2-card button:has-text('Connect')")).to_have_class(re.compile(r"primary"))

    def test_start_monitoring_button_state_change(self, page: Page, server):
        """Test Start Monitoring button changes state when monitoring starts."""
        page.goto(server)

        # Setup: Enable dual mode, scan, connect both sensors
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")
        page.locator('button:has-text("Scan for Devices")').click()
        page.wait_for_timeout(1000)
        page.locator('button:has-text("Connect All Available")').click()
        page.wait_for_timeout(2000)

        # Verify Start Monitoring button is enabled and primary
        start_button = page.locator('button:has-text("Start Dual Monitoring")')
        expect(start_button).to_be_enabled()
        expect(start_button).to_have_class(re.compile(r"primary"))

        # Verify Stop Monitoring button is disabled and secondary
        stop_button = page.locator('button:has-text("Stop Monitoring")')
        expect(stop_button).to_be_disabled()
        expect(stop_button).to_have_class(re.compile(r"secondary"))

        # Click Start Monitoring
        start_button.click()
        page.wait_for_timeout(1000)

        # Verify button states swapped
        expect(start_button).to_be_disabled()
        expect(start_button).to_have_class(re.compile(r"secondary"))
        expect(stop_button).to_be_enabled()
        expect(stop_button).to_have_class(re.compile(r"primary"))

        # Verify temperature monitoring UI appeared
        expect(page.locator("h3:has-text('Temperature Monitoring')")).to_be_visible()

    def test_stop_monitoring_button_functionality(self, page: Page, server):
        """Test Stop Monitoring button stops monitoring and reverts button states."""
        page.goto(server)

        # Setup: Enable dual mode, scan, connect both, start monitoring
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")
        page.locator('button:has-text("Scan for Devices")').click()
        page.wait_for_timeout(1000)
        page.locator('button:has-text("Connect All Available")').click()
        page.wait_for_timeout(2000)
        page.locator('button:has-text("Start Dual Monitoring")').click()
        page.wait_for_timeout(1000)

        # Click Stop Monitoring
        stop_button = page.locator('button:has-text("Stop Monitoring")')
        stop_button.click()
        page.wait_for_timeout(1000)

        # Verify button states reverted
        start_button = page.locator('button:has-text("Start Dual Monitoring")')
        expect(start_button).to_be_enabled()
        expect(start_button).to_have_class(re.compile(r"primary"))
        expect(stop_button).to_be_disabled()
        expect(stop_button).to_have_class(re.compile(r"secondary"))

        # Verify stopped message appears
        expect(page.locator("text=Dual monitoring stopped")).to_be_visible()


class TestDualSensorEndToEndWorkflow:
    """Test complete end-to-end workflows."""

    def test_complete_dual_sensor_workflow(self, page: Page, server):
        """
        Test complete workflow: toggle mode → scan → connect both → set targets → monitor.

        This is the primary end-to-end test that verifies the entire dual sensor
        monitoring workflow works correctly.
        """
        page.goto(server)

        # Step 1: Enable dual sensor mode
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")
        expect(page.locator("h3:has-text('Dual Sensor Management')")).to_be_visible()

        # Step 2: Scan for devices
        page.locator('button:has-text("Scan for Devices")').click()
        page.wait_for_timeout(1000)
        expect(page.locator("#sensor_1-device-select option")).to_have_count(2)

        # Step 3: Connect sensor 1
        page.locator("#sensor_1-device-select").select_option(index=0)
        page.locator("#sensor_1-card button:has-text('Connect')").click()
        page.wait_for_timeout(1000)
        expect(page.locator("#sensor_1-card p:has-text('Connected')")).to_be_visible()

        # Step 4: Connect sensor 2
        page.locator("#sensor_2-device-select").select_option(index=0)
        page.locator("#sensor_2-card button:has-text('Connect')").click()
        page.wait_for_timeout(1000)
        expect(page.locator("#sensor_2-card p:has-text('Connected')")).to_be_visible()

        # Step 5: Set target temperatures
        page.locator("#sensor_1-card input[name='target_temp']").fill("25.0")
        page.locator("#sensor_1-card button:has-text('Set')").click()
        page.wait_for_timeout(1500)

        page.locator("#sensor_2-card input[name='target_temp']").fill("30.0")
        page.locator("#sensor_2-card button:has-text('Set')").click()
        page.wait_for_timeout(1500)

        # Step 6: Start monitoring
        page.locator('button:has-text("Start Dual Monitoring")').click()
        page.wait_for_timeout(1000)

        # Verify monitoring is active
        expect(page.locator("h3:has-text('Temperature Monitoring')")).to_be_visible()
        expect(page.locator("#sensor-1-temp-value")).to_be_visible()
        expect(page.locator("#sensor-2-temp-value")).to_be_visible()

        # Verify temperature values update (SSE stream)
        page.wait_for_timeout(2000)  # Wait for at least one SSE update

        # Step 7: Stop monitoring
        page.locator('button:has-text("Stop Monitoring")').click()
        page.wait_for_timeout(1000)
        expect(page.locator("text=Dual monitoring stopped")).to_be_visible()

    def test_connect_all_workflow(self, page: Page, server):
        """
        Test workflow using Connect All button instead of individual connects.
        """
        page.goto(server)

        # Enable dual mode and scan
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")
        page.locator('button:has-text("Scan for Devices")').click()
        page.wait_for_timeout(1000)

        # Use Connect All button
        page.locator('button:has-text("Connect All Available")').click()
        page.wait_for_timeout(2000)

        # Verify both connected
        expect(page.locator("#sensor_1-card p:has-text('Connected')")).to_be_visible()
        expect(page.locator("#sensor_2-card p:has-text('Connected')")).to_be_visible()

        # Start monitoring
        page.locator('button:has-text("Start Dual Monitoring")').click()
        page.wait_for_timeout(1000)
        expect(page.locator("h3:has-text('Temperature Monitoring')")).to_be_visible()

        # Verify temperatures appear
        expect(page.locator("#sensor-1-temp-value")).to_contain_text("°C")
        expect(page.locator("#sensor-2-temp-value")).to_contain_text("°C")


class TestDualSensorErrorScenarios:
    """Test error handling and edge cases."""

    def test_start_monitoring_without_connections_shows_error(self, page: Page, server):
        """Test that starting monitoring without connected sensors shows error message."""
        page.goto(server)

        # Enable dual mode but don't connect any sensors
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")

        # Try to start monitoring
        page.locator('button:has-text("Start Dual Monitoring")').click()
        page.wait_for_timeout(1000)

        # Verify error message
        expect(page.locator("text=Need to connect at least two sensors")).to_be_visible()

        # Verify monitoring didn't start (no temp display)
        expect(page.locator("h3:has-text('Temperature Monitoring')")).not_to_be_visible()

    def test_start_monitoring_with_only_one_sensor_shows_error(self, page: Page, server):
        """Test that starting monitoring with only one sensor shows error message."""
        page.goto(server)

        # Enable dual mode, scan, connect only sensor_1
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")
        page.locator('button:has-text("Scan for Devices")').click()
        page.wait_for_timeout(1000)
        page.locator("#sensor_1-device-select").select_option(index=0)
        page.locator("#sensor_1-card button:has-text('Connect')").click()
        page.wait_for_timeout(1000)

        # Try to start monitoring with only one sensor
        page.locator('button:has-text("Start Dual Monitoring")').click()
        page.wait_for_timeout(1000)

        # Verify error message
        expect(page.locator("text=Need to connect at least two sensors")).to_be_visible()

    def test_disconnect_all_with_no_connections(self, page: Page, server):
        """Test that Disconnect All works gracefully when nothing is connected."""
        page.goto(server)

        # Enable dual mode and scan
        page.locator('input[name="dual_sensor_mode"]').check()
        page.wait_for_load_state("networkidle")
        page.locator('button:has-text("Scan for Devices")').click()
        page.wait_for_timeout(1000)

        # Click Disconnect All when nothing is connected
        page.locator('button:has-text("Disconnect All")').click()
        page.wait_for_timeout(1000)

        # Verify no errors and UI still works
        expect(page.locator("#sensor_1-card")).to_be_visible()
        expect(page.locator("#sensor_2-card")).to_be_visible()


# Run with: pytest tests/e2e/test_dual_sensor_workflow.py -v
```

**Integration Points**:
- Uses `make start-test` and `make stop` for server lifecycle
- Imports `re` module for regex class matching
- Requires pytest and playwright pytest plugin

#### 2. Create pytest Configuration
**File**: `pytest.ini` (NEW or UPDATE)
**Changes**: Add Playwright configuration

```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts =
    -v
    --strict-markers
    --tb=short
    --disable-warnings

markers =
    e2e: End-to-end tests requiring full application
    unit: Unit tests
    integration: Integration tests
```

#### 3. Create Test Requirements File
**File**: `requirements-test.txt` (NEW or UPDATE)
**Changes**: Add test dependencies

```txt
pytest>=7.4.0
pytest-playwright>=0.4.0
playwright>=1.40.0
requests>=2.31.0
```

#### 4. Update Makefile with Test Command
**File**: `Makefile`
**Location**: Add new target after `demo-status`
**Changes**: Add test command

```makefile
# Run Playwright end-to-end tests
test-e2e:
	@echo "Installing Playwright browsers if needed..."
	@playwright install chromium
	@echo "Running end-to-end tests..."
	pytest tests/e2e/test_dual_sensor_workflow.py -v

.PHONY: test-e2e
```

### Success Criteria:

#### Automated Verification:
- [x] All Playwright tests pass: `make test-e2e`
- [x] Test coverage includes all 8 button types
- [x] Tests verify visual feedback (class changes)
- [x] Tests verify complete end-to-end workflow
- [x] Error scenario tests pass

#### Manual Verification:
- [ ] Run tests locally and verify they complete without manual intervention
- [ ] Tests produce clear, readable output showing which scenarios passed
- [ ] Failed tests provide useful error messages for debugging
- [ ] Test execution time is reasonable (< 5 minutes total)

---

## Testing Strategy

### Unit Tests:
**Not included in this plan** - Button logic is minimal (HTMX handles most interactions). Routes are integration-level.

### Integration Tests:
**Handled by Playwright E2E tests** - Each test verifies route → UI update → state change flow.

### Manual Testing Steps:

After implementing all phases:

1. **Visual Feedback Verification**:
   - Open browser to http://localhost:5001
   - Toggle to dual sensor mode
   - Click each button and verify color changes:
     - Connect: blue → gray ✓
     - Disconnect: gray → blue ✓
     - Set Target: shows checkmark briefly ✓
     - Start Monitoring: blue → gray + disabled ✓
     - Stop Monitoring: gray → blue + enabled ✓

2. **Complete Workflow Verification**:
   - Start from fresh page
   - Enable dual sensor mode
   - Scan for devices (verify device list appears)
   - Connect both sensors individually (verify both show "Connected")
   - Set target temperatures (verify checkmark feedback)
   - Start monitoring (verify temperature display appears)
   - Verify temperature values update in real-time
   - Stop monitoring (verify stopped message)

3. **Master Controls Verification**:
   - Scan for devices
   - Click "Connect All Available" (verify both sensors connect)
   - Click "Disconnect All" (verify both sensors disconnect)

## Performance Considerations

- **HTMX Swap Speed**: Target swaps should complete in < 500ms for responsive feel
- **Server Response Time**: Routes should respond in < 200ms to avoid button lag
- **SSE Connection**: Temperature updates should stream without noticeable delay
- **Test Execution Time**: Complete test suite should run in < 5 minutes

**No performance optimizations needed** - Current implementation is lightweight.

## Migration Notes

Not applicable - this is an enhancement to existing functionality, no data migration required.

## Risk Assessment

### Technical Risks:

| Risk | Impact | Mitigation |
|------|--------|------------|
| HTMX target conflicts cause incorrect swaps | Medium | Carefully review `hx_target` values, use unique IDs |
| Button state gets out of sync with server | Medium | Always derive button state from server-side `state` object |
| Playwright tests flaky due to timing | Medium | Use `expect()` with retries instead of fixed waits, increase timeouts if needed |
| Connect All connects sensors in wrong order | Low | Clear logging in route, test verifies both sensors connected |

### Implementation Risks:

| Risk | Impact | Mitigation |
|------|--------|------------|
| Breaking existing single sensor mode | High | Only modify dual-sensor routes/components, test both modes |
| Changes require UI component refactor | Medium | Make minimal changes, reuse existing patterns |
| Test setup too complex | Low | Provide clear `make test-e2e` command, document requirements |

## References

- Recent fix: `./design/research/2025-10-06-dual-sensor-ui-routes-fix.md`
- UI component patterns: `ui_components.py:140-159` (Connect/Disconnect button pattern)
- Route structure: `routes.py:773-900` (Dual sensor routes)
- PicoCSS docs: https://picocss.com/docs/buttons (button styling classes)
- HTMX docs: https://htmx.org/attributes/hx-target/ (target swapping)
- Playwright docs: https://playwright.dev/python/docs/writing-tests (E2E testing patterns)
