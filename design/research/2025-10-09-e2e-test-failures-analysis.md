---
date: 2025-10-09
topic: "E2E Test Failures Analysis"
status: complete
jj_commit: a5a373d7
---

# Research: Why These E2E Tests Fail

**Date**: 2025-10-09  
**Research Topic**: Analysis of failing E2E tests in `test_temperature_monitoring_e2e.py`  
**JJ Commit**: a5a373d7

## Research Question
Why were the E2E tests `test_temperature_feed_displays_via_sse`, `test_temperature_updates_continuously`, and `test_alert_shows_on_threshold_breach` failing with 30-second timeouts? (Updated: Two tests now pass, one still fails)

## Summary
The E2E tests have a mix of passing and failing tests. Two tests (`test_temperature_feed_displays_via_sse` and `test_temperature_updates_continuously`) are now passing, indicating that the basic UI elements and button interactions work. However, `test_alert_shows_on_threshold_breach` still fails due to timing issues where the test attempts to click the "Start Monitoring" button after setting a target temperature, but the button state doesn't update properly.

The core issue is that the tests use fixed delays (`page.wait_for_timeout(500)`) instead of waiting for specific UI state changes or HTMX request completions. This causes race conditions where buttons may not be in the expected state when clicked.

## Detailed Findings

### Current Test Status (2025-10-09)

#### ✅ **test_temperature_feed_displays_via_sse** - NOW PASSING
- **Expected**: Waits for `#temperature-display` element to be visible
- **Actual Result**: Passes in ~8.6 seconds
- **Resolution**: The `#temperature-display` element renders properly in test mode

#### ✅ **test_temperature_updates_continuously** - NOW PASSING
- **Expected**: Clicks "Scan for Devices" → "Connect" → "Start Monitoring" buttons, then verifies temperature updates
- **Actual Result**: Passes in ~14.5 seconds
- **Resolution**: Button interaction sequence works with current timing

#### ❌ **test_alert_shows_on_threshold_breach** - STILL FAILING
- **Expected**: Sets low target temperature and waits for alert toast to appear
- **Actual Failure**: Times out (30s) trying to click "Start Monitoring" button after setting target
- **Root Cause**: After clicking "Set Target", the UI state doesn't properly update to enable monitoring

## What Was Fixed

### Previous Issues (from validation reports):
1. **UI System Mismatch**: Tests expected unified UI elements that were deleted - this appears to have been resolved
2. **Missing Elements**: `data-testid` attributes and unified UI components - classic UI works correctly
3. **Basic Button Interactions**: "Scan for Devices", "Connect", "Start Monitoring" now work

### Current Working Components:
- `#temperature-display` element renders correctly in test mode
- Button interaction sequence works for basic monitoring workflow
- HTMX requests complete successfully
- SSE connections establish properly
- Temperature updates display correctly

## Remaining Issue Analysis

### Alert Test Failure Deep Dive
The failing test follows this sequence:
1. Navigate to `/?test=1&no_dialogs=1` (test mode with toast alerts)
2. Click "Scan for Devices" ✅
3. Wait 1 second
4. Click "Connect" ✅
5. Wait 1 second
6. Fill target temperature input with "0" ✅
7. Click "Set Target" ✅
8. Wait 500ms ❌ **FAILS HERE** - "Start Monitoring" button not clickable

**Hypothesis**: The "Set Target" HTMX request may not complete properly, or the monitoring button state doesn't update to reflect that a target is now set.

### UI Architecture Analysis

#### Single-Sensor vs Dual-Sensor Mode
The application has two UI modes controlled by `state.dual_sensor_mode`:

**Single-Sensor Mode** (expected by tests):
- Uses `#temperature-display` element (`routes.py:188`)
- Shows `single_target_temp_form()` with "Set Target" button (`ui_components.py:393-414`)
- Shows `monitoring_controls()` with "Start Monitoring" button (`ui_components.py:569-583`)
- Shows `device_connection_ui()` with "Scan for Devices" and "Connect" buttons (`ui_components.py:510-561`)

**Dual-Sensor Mode**:
- Uses `#dual-temperature-display` element (`ui_components.py:390`)
- Shows different target temperature forms and connection UI

#### Test Mode URL Parameters
The test navigates to `/?test=1` which should trigger single-sensor mode:

```python
# routes.py:148-154
if test_mode_active:
    logger.info("Test mode request forcing single-sensor interface")
    state.dual_sensor_mode = False
    state.dual_monitoring = False
    state.sensor_manager = None
```

### Button and Element Availability

#### Existing UI Elements (Single-Sensor Mode)
- `#temperature-display` - Exists and is properly configured (`routes.py:188`)
- `button:has-text("Scan for Devices")` - Exists in `device_connection_ui()` (`ui_components.py:517`)
- `button:has-text("Connect")` - Exists, text changes based on connection state (`ui_components.py:542`)
- `button:has-text("Start Monitoring")` - Exists in `monitoring_controls()` (`ui_components.py:573`)
- `button:has-text("Set Target")` - Exists in `single_target_temp_form()` (`ui_components.py:406`)

#### Alert Toast System
- **Implementation**: Toast is created dynamically by JavaScript (`static/js/main.js:35-49`)
- **Trigger**: Only created when `playAlert()` is called with `window.TEST.noBlockingDialogs = true`
- **Test Issue**: Test expects `[data-testid="alert-toast"]` to exist immediately, but it's created on-demand

### Timing and Synchronization Issues

#### 1. **UI Rendering Delays**
The test clicks buttons immediately after page load without waiting for HTMX to complete rendering:

```python
page.goto(f'{test_server}?test=1')
# No wait for HTMX ready - buttons may not be rendered yet
page.click('button:has-text("Scan for Devices")')
```

#### 2. **HTMX Request Timing**
After clicking buttons, the UI updates via HTMX but tests don't wait for completion:

```python
page.click('button:has-text("Scan for Devices")')
page.wait_for_timeout(1000)  # Fixed delay, not event-based
page.click('button:has-text("Connect")')  # May fail if scan isn't complete
```

#### 3. **SSE Connection Establishment**
The temperature display updates via SSE, but tests don't wait for the SSE connection to establish before checking content.

#### 4. **Dynamic Element Creation**
The alert toast element doesn't exist until an alert is triggered, but the test expects it to be present immediately.

### Code References

#### Test Implementation Issues
- `tests/e2e/test_temperature_monitoring_e2e.py:53-57` - No wait for HTMX ready before checking `#temperature-display`
- `tests/e2e/test_temperature_monitoring_e2e.py:64-70` - Rapid button clicks without proper synchronization
- `tests/e2e/test_temperature_monitoring_e2e.py:94` - Expects alert toast to exist before alert is triggered

#### UI Element Definitions
- `routes.py:188` - `#temperature-display` element exists and is configured for SSE
- `ui_components.py:517` - "Scan for Devices" button exists
- `ui_components.py:542` - "Connect" button exists  
- `ui_components.py:573` - "Start Monitoring" button exists
- `ui_components.py:406` - "Set Target" button exists
- `static/js/main.js:35-49` - Alert toast created dynamically

#### Test Mode Logic
- `routes.py:148-154` - Test mode forces single-sensor interface
- `routes.py:213` - Test mode flags injected: `window.TEST = {enabled: true, noBlockingDialogs: true}`

## Architecture Documentation

### UI Mode Detection Flow
```
URL: /?test=1
    ↓
routes.py:148 - test_mode_active = True
    ↓
routes.py:150-154 - Force single-sensor mode
    ↓
routes.py:156 - Check state.dual_sensor_mode (should be False)
    ↓
Render single-sensor UI with #temperature-display
```

### Test Synchronization Problems
1. **No HTMX Ready Wait**: Tests don't wait for HTMX to finish initial page rendering
2. **Fixed Delays**: Uses `page.wait_for_timeout(1000)` instead of waiting for specific UI state changes  
3. **Assumed Element Presence**: Expects elements to be immediately available without checking if they're rendered
4. **Dynamic Element Expectations**: Alert toast is created on-demand but tests expect it to exist upfront

## Implementation Patterns

### Current E2E Test Pattern (Problematic)
```python
page.goto(f'{test_server}?test=1')
# Immediate interaction without waiting for render
page.click('button:has-text("Scan for Devices")')
page.wait_for_timeout(1000)  # Blind delay
page.click('button:has-text("Connect")')
```

### Better Pattern (from test_dual_sensor_workflow.py)
```python
page.goto(f'{test_server}?test=1')
# Wait for specific element to be ready
scan_button = page_fixture.locator('button:has-text("Scan for Devices")')
# More robust interaction patterns
```

### Alert Toast Pattern
- **Creation**: Dynamic creation in `showTestToast()` when first alert occurs
- **Attributes**: `data-testid="alert-toast"` and `data-visible="1"` when shown
- **Timing**: Only exists after alert is triggered

## Component Interactions

### HTMX + SSE Flow
1. Page loads with HTMX SSE extension
2. `#temperature-display` connects to `/temperature-stream`
3. SSE messages update temperature display
4. Alert messages trigger `playAlert()` JavaScript

### Test Mode Interactions  
1. URL `/?test=1` forces single-sensor UI
2. `/?test=1&no_dialogs=1` enables toast alerts instead of modal dialogs
3. JavaScript creates toast element on first alert

## Open Questions

1. **Why does the alert test fail after "Set Target"?** - Does the HTMX request complete? Does the monitoring button state update properly?

2. **Is there a timing issue with HTMX request completion?** - The test waits only 500ms after "Set Target" before trying "Start Monitoring"

3. **Does the monitoring button have state-dependent availability?** - Is it disabled until a target temperature is set?

4. **Are there any errors in the "Set Target" HTMX response?** - The request might be failing silently

## Related Files

**Core Issue Files:**
- `tests/e2e/test_temperature_monitoring_e2e.py` - Test implementation (2 passing, 1 failing)
- `routes.py:148-214` - Main route and test mode logic (working correctly)
- `ui_components.py:393-414` - "Set Target" form implementation
- `ui_components.py:569-583` - "Start Monitoring" button implementation

**Working Reference Files:**
- `tests/e2e/test_dual_sensor_workflow.py` - Similar button interaction patterns that work
- `static/js/main.js:35-49` - Alert toast implementation (not yet tested)

**Historical Context Files:**
- `design/validation/2025-10-09-e2e-testing-htmx-sse-alerts-validation-validation.md` - Identified UI system mismatch issues (now resolved)
- `design/plans/2025-10-08-e2e-testing-htmx-sse-alerts-implementation.md` - Original test implementation plan
