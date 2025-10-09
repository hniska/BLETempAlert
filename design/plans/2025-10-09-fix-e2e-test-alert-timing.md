---
date: 2025-10-09
topic: "Fix E2E Test Alert Timing Issues"
status: draft
type: implementation_plan
jj_commit: 6a2f5dc8
---

# Fix E2E Test Alert Timing Issues Implementation Plan

**Date**: 2025-10-09  
**Status**: Draft  
**JJ Commit**: 6a2f5dc8

## Overview

Fix the failing `test_alert_shows_on_threshold_breach` E2E test by replacing fixed delays with proper HTMX completion waits and ensuring button state is verified before interaction. The test currently fails because it attempts to click "Start Monitoring" immediately after setting a target temperature, without waiting for the HTMX request to complete.

## Current State Analysis

### Test Status:
- ✅ `test_temperature_feed_displays_via_sse` - Passing (~8.6s)
- ✅ `test_temperature_updates_continuously` - Passing (~14.5s)
- ❌ `test_alert_shows_on_threshold_breach` - Failing (30s timeout)

### Key Discoveries:

1. **HTMX Response Mismatch** (`routes.py:493-500`):
   - `/set-target` endpoint returns only `Article(temp_monitor_ui(...))` 
   - This updates `#temperature-display` but not the monitoring controls
   - The monitoring button is in a separate container that doesn't get re-rendered

2. **Fixed Delay Problem** (`tests/e2e/test_temperature_monitoring_e2e.py:90`):
   - Test uses `page.wait_for_timeout(500)` after clicking "Set Target"
   - This is a blind delay that doesn't wait for HTMX completion
   - Button may not be in correct state when clicked

3. **Helper Functions Available** (`tests/e2e/helpers.py:9-23`):
   - `wait_for_htmx_ready()` exists but is async (not used in sync tests)
   - Dual sensor tests use sync version `wait_for_htmx_settle()` (`test_dual_sensor_workflow.py:21-32`)
   - This pattern should be adopted for temperature monitoring tests

4. **Working Pattern** (`test_dual_sensor_workflow.py:110-112`):
   ```python
   scan_button.click()
   wait_for_htmx_settle(page_fixture)  # Wait for HTMX to complete
   ```

### Constraint to Work Within:
- Must use Playwright's sync API (tests use `page` fixture, not async)
- Must maintain existing test structure and server fixture
- Cannot modify application routes (only test code changes)

## Desired End State

All three E2E tests in `test_temperature_monitoring_e2e.py` pass consistently:
- Tests wait for HTMX requests to complete before proceeding
- Button states are verified before clicking
- No fixed delays except where genuinely needed (e.g., waiting for temperature updates)

**Verification**: Run `make test-e2e` and all tests pass without timeouts.

## What We're NOT Doing

- Not modifying application routes or HTMX response structure
- Not changing the alert toast implementation
- Not refactoring the entire test suite (only fixing the failing test)
- Not adding new test infrastructure beyond what exists
- Not changing from sync to async test fixtures

## Implementation Approach

Add the `wait_for_htmx_settle()` helper function to the temperature monitoring test file and use it after each HTMX-triggering action. This matches the proven pattern from `test_dual_sensor_workflow.py` that already works reliably.

## Phase 1: Add HTMX Settle Helper

### Overview
Add the sync `wait_for_htmx_settle()` function to `test_temperature_monitoring_e2e.py` so tests can wait for HTMX requests to complete.

### Changes Required:

#### 1. Add Helper Function to Test File
**File**: `tests/e2e/test_temperature_monitoring_e2e.py`
**Changes**: Add `wait_for_htmx_settle()` function after imports

```python
# After line 11 (after imports)
def wait_for_htmx_settle(page, timeout_ms: int = 5000):
    """Wait until HTMX finishes pending requests and swaps."""
    page.wait_for_function(
        """
        () => {
            if (!window.htmx) return false;
            const sel = '.htmx-request, .htmx-swapping, .htmx-settling, .htmx-added';
            return document.querySelectorAll(sel).length === 0;
        }
        """,
        timeout=timeout_ms,
    )
```

**Integration Points**: 
- Reuses pattern from `test_dual_sensor_workflow.py:21-32`
- Works with Playwright sync API
- Compatible with existing `page` fixture

**Rationale**: 
- The async `wait_for_htmx_ready()` in `helpers.py` can't be used in sync tests
- Proven pattern from dual sensor tests works reliably
- Keeps helper close to tests that use it

### Success Criteria:

#### Automated Verification:
- [x] Python syntax is valid: `python -m py_compile tests/e2e/test_temperature_monitoring_e2e.py`
- [x] Import still works: `python -c "from tests.e2e.test_temperature_monitoring_e2e import wait_for_htmx_settle"`

#### Manual Verification:
- [x] Helper function is defined before test class
- [x] Function signature matches dual sensor version

---

## Phase 2: Fix Alert Test Timing

### Overview
Replace fixed delays in `test_alert_shows_on_threshold_breach` with proper HTMX completion waits.

### Changes Required:

#### 1. Update Alert Test to Use HTMX Settle
**File**: `tests/e2e/test_temperature_monitoring_e2e.py`
**Changes**: Replace fixed delays with `wait_for_htmx_settle()` calls

**Current code** (lines 80-96):
```python
def test_alert_shows_on_threshold_breach(self, page, test_server):
    page.goto(f'{test_server}?test=1&no_dialogs=1')
    # Scan and connect
    page.click('button:has-text("Scan for Devices")')
    page.wait_for_timeout(1000)
    page.click('button:has-text("Connect")')
    page.wait_for_timeout(1000)
    # Set a very low target temperature to trigger alert
    page.fill('input[name="target_temp"]', '0')
    page.click('button:has-text("Set Target")')
    page.wait_for_timeout(500)
    # Start monitoring
    page.click('button:has-text("Start Monitoring")')
    # Alert toast shown by static/js/main.js when window.TEST.noBlockingDialogs is true
    page.wait_for_selector('[data-testid="alert-toast"][data-visible="1"]', timeout=10000)
    toast_text = page.locator('[data-testid="alert-toast"]').text_content()
    assert toast_text is not None and len(toast_text) > 0
```

**New code**:
```python
def test_alert_shows_on_threshold_breach(self, page, test_server):
    page.goto(f'{test_server}?test=1&no_dialogs=1')
    # Scan and connect
    page.click('button:has-text("Scan for Devices")')
    wait_for_htmx_settle(page)
    page.click('button:has-text("Connect")')
    wait_for_htmx_settle(page)
    # Set a very low target temperature to trigger alert
    page.fill('input[name="target_temp"]', '0')
    page.click('button:has-text("Set Target")')
    wait_for_htmx_settle(page)
    # Start monitoring
    page.click('button:has-text("Start Monitoring")')
    wait_for_htmx_settle(page)
    # Alert toast shown by static/js/main.js when window.TEST.noBlockingDialogs is true
    page.wait_for_selector('[data-testid="alert-toast"][data-visible="1"]', timeout=10000)
    toast_text = page.locator('[data-testid="alert-toast"]').text_content()
    assert toast_text is not None and len(toast_text) > 0
```

**Integration Points**:
- Works with existing button click pattern
- Maintains same test flow and assertions
- Compatible with test server fixture

**Rationale**:
- HTMX requests take variable time to complete
- Fixed delays are unreliable and cause flakiness
- Waiting for HTMX to settle ensures button state is correct

### Success Criteria:

#### Automated Verification:
- [x] Test passes: `pytest tests/e2e/test_temperature_monitoring_e2e.py::TestTemperatureMonitoringE2E::test_alert_shows_on_threshold_breach -v`
- [x] Test passes 3 times in a row (verify consistency)
- [x] All E2E tests pass: `make test-e2e`

#### Manual Verification:
- [x] Test completes in reasonable time (<30 seconds)
- [x] No timeout errors in test output
- [x] Alert toast appears and is captured correctly

---

## Phase 3: Improve Other Tests (Optional Enhancement)

### Overview
Apply the same pattern to other tests that use fixed delays for consistency and reliability.

### Changes Required:

#### 1. Update test_temperature_updates_continuously
**File**: `tests/e2e/test_temperature_monitoring_e2e.py`
**Changes**: Replace fixed delays with `wait_for_htmx_settle()` (lines 61-78)

**Current code**:
```python
def test_temperature_updates_continuously(self, page, test_server):
    page.goto(f'{test_server}?test=1')
    # Scan for devices
    page.click('button:has-text("Scan for Devices")')
    page.wait_for_timeout(1000)
    # Connect to first device
    page.click('button:has-text("Connect")')
    page.wait_for_timeout(1000)
    # Start monitoring
    page.click('button:has-text("Start Monitoring")')
    page.wait_for_timeout(1000)
    # Now check for temperature updates
    page.wait_for_selector('#temperature-display')
    first = page.locator('#temperature-display').text_content()
    page.wait_for_timeout(2500)
    second = page.locator('#temperature-display').text_content()
    # Verify content changed (temperature should update via SSE)
    assert second is not None and first != second
```

**New code**:
```python
def test_temperature_updates_continuously(self, page, test_server):
    page.goto(f'{test_server}?test=1')
    # Scan for devices
    page.click('button:has-text("Scan for Devices")')
    wait_for_htmx_settle(page)
    # Connect to first device
    page.click('button:has-text("Connect")')
    wait_for_htmx_settle(page)
    # Start monitoring
    page.click('button:has-text("Start Monitoring")')
    wait_for_htmx_settle(page)
    # Now check for temperature updates
    page.wait_for_selector('#temperature-display')
    first = page.locator('#temperature-display').text_content()
    page.wait_for_timeout(2500)  # Keep this - waiting for SSE updates, not HTMX
    second = page.locator('#temperature-display').text_content()
    # Verify content changed (temperature should update via SSE)
    assert second is not None and first != second
```

**Rationale**:
- Improves test reliability even though it currently passes
- Makes test suite consistent in timing approach
- The 2500ms delay at the end is intentional (waiting for SSE updates, not HTMX)

### Success Criteria:

#### Automated Verification:
- [ ] Test still passes: `pytest tests/e2e/test_temperature_monitoring_e2e.py::TestTemperatureMonitoringE2E::test_temperature_updates_continuously -v`
- [ ] Test completes in similar or faster time than before

#### Manual Verification:
- [ ] Temperature updates are still captured correctly
- [ ] No regression in test behavior

---

## Testing Strategy

### Unit Tests:
- No unit tests needed (only test code changes)

### Integration Tests:
- E2E tests themselves are the integration tests

### Manual Testing Steps:
1. Run failing test in isolation: `pytest tests/e2e/test_temperature_monitoring_e2e.py::TestTemperatureMonitoringE2E::test_alert_shows_on_threshold_breach -v -s`
2. Verify it passes without timeout
3. Run all E2E tests: `make test-e2e`
4. Verify all 3 temperature monitoring tests pass
5. Check test execution time is reasonable (<2 minutes total)

## Performance Considerations

**Before**: Tests use fixed 500-1000ms delays regardless of actual HTMX completion time
**After**: Tests wait only as long as needed for HTMX to complete (typically <500ms)

**Expected improvement**: Tests may run slightly faster since they don't wait unnecessarily when HTMX completes quickly.

## Risk Assessment

### Technical Risks:
- **Risk**: `wait_for_htmx_settle()` might timeout if HTMX doesn't complete
  - **Mitigation**: Use 5000ms timeout (same as dual sensor tests), log errors clearly
  
- **Risk**: Tests might become slower if HTMX takes longer than fixed delays
  - **Mitigation**: Monitor test execution time, adjust timeout if needed

### Implementation Risks:
- **Risk**: Breaking currently passing tests
  - **Mitigation**: Phase 3 is optional, can be skipped if it causes issues
  
- **Risk**: Different behavior between test environments
  - **Mitigation**: HTMX settle logic is deterministic, works across environments

## References

- Original analysis: `design/research/2025-10-09-e2e-test-failures-analysis.md`
- Working pattern: `tests/e2e/test_dual_sensor_workflow.py:21-32`
- Failing test: `tests/e2e/test_temperature_monitoring_e2e.py:80-96`
- HTMX response: `routes.py:493-500`
- Async helper (not used): `tests/e2e/helpers.py:9-23`

