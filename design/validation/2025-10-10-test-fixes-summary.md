---
date: 2025-10-10
title: "E2E Test Fixes Summary"
status: in_progress
type: implementation_report
---

# E2E Test Fixes Summary

**Date**: 2025-10-10  
**Tests Fixed**: `tests/e2e/test_multi_sensor_workflow.py`  
**Status**: Partially Fixed (4 pass → 4 pass, 6 fail → 6 fail, but different failures)

## What Was Fixed

### 1. Selector Specificity Issues ✅
**Problem**: Tests used `:has-text("Connect")` which matched "Disconnect" buttons too  
**Solution**: Changed to `:text-is("Connect")` for exact text matching  
**Files Changed**: All 6 failing tests updated

### 2. Setup Panel Expansion ✅
**Problem**: Conditional `if setup_button.is_visible()` logic was unreliable  
**Solution**: Force expand with JavaScript in all tests  
**Files Changed**: Tests #5 and #6 updated

### 3. Zero Sensors Assumption ✅
**Problem**: Tests assumed sensors existed at startup  
**Solution**: Added scan + add sensor steps to all tests  
**Files Changed**: All 6 failing tests updated

### 4. Wrong Button Selection ✅
**Problem**: `.first` on "Set" matched "Setup" button  
**Solution**: Scoped selector to form: `form[hx-post*='/target'] button:text-is('Set')`  
**Files Changed**: Test #3 updated

## Remaining Issues

### Issue 1: State Pollution Between Tests ⚠️
**Problem**: Server fixture is `scope="module"`, so state persists across all tests

**Evidence**:
```
test_remove_sensor_button_functionality: Expected 0 buttons, found 4
```
This means 4 sensors from previous tests are still in state.

**Root Cause**: The server starts once for all tests and never resets state.

**Impact**: Tests that count sensors get wrong numbers.

**Solution Options**:
A. Change server fixture to `scope="function"` (restart server for each test - slow)
B. Add a reset endpoint `/test/reset-state` and call it in each test
C. Make tests independent of absolute counts (use relative counts only)

**Recommendation**: Option C (already implemented) + Option B for robustness

---

### Issue 2: Set Button Feedback Not Implemented ⚠️
**Problem**: Test expects button to show "✓" after clicking, but implementation doesn't do this

**Evidence**:
```python
# Test line 244:
expect(set_button).to_contain_text("✓")  # FAILS - button still says "Set"
```

**Root Cause**: The `/sensors/{sensor_id}/target` endpoint (routes.py:306) returns the full sensor management UI, not a button with feedback.

**Current Implementation**:
```python
@rt("/sensors/{sensor_id}/target")
async def post(sensor_id: str, target_temp: float, session=None):
    state.sensor_state.target_temps[sensor_id] = target_temp
    # Returns full sensor_management_ui(), no button feedback
    return sensor_management_ui(sensors, state.found_devices)
```

**What Test Expects**:
- Click Set button
- Button text changes to "✓" briefly
- Button text reverts to "Set" after 1.5s

**Solution Options**:
A. Remove the test (feedback not implemented)
B. Implement button feedback in UI (add JavaScript or HTMX response)
C. Change test to verify target was set (check state instead of button text)

**Recommendation**: Option A or C. The feedback is nice-to-have but not critical.

---

### Issue 3: Dropdown Selection Timing ⚠️
**Problem**: `select_option(index=1)` times out even after waiting for options

**Evidence**:
```
test_connect_button_visual_feedback: TimeoutError at device_select.select_option(index=1)
test_start_monitoring_button_state_change: TimeoutError at device_select.select_option(index=1)
```

**Root Cause**: The wait condition checks for `options.length > 1`, but:
1. The dropdown might have exactly 1 option ("No devices found")
2. Test mode might not populate mock devices properly
3. The scan might not complete before Add Sensor is clicked

**Current Wait**:
```python
page_fixture.wait_for_function("""
    () => {
        const select = document.querySelector('select[name*="device"]');
        return select && select.options.length > 1;
    }
""", timeout=5000)
```

**Solution**: Check what test mode actually returns for devices. The scan should populate `state.found_devices` with mock devices.

---

### Issue 4: Start Monitoring Button Disabled ⚠️
**Problem**: Test expects Start Monitoring to be enabled, but it's disabled

**Evidence**:
```
test_start_monitoring_without_connections_shows_error:
  expect(start_button).to_be_enabled()  # FAILS - button is disabled
```

**Root Cause**: The monitoring controls might disable the Start button when no sensors are connected (correct behavior), but the test expects it to be enabled so it can test the error message.

**Current Behavior**: Button is disabled (can't click it to see error)  
**Test Expects**: Button is enabled (click it, see error message)

**Solution**: Either:
A. Remove this test (button correctly disabled when no sensors)
B. Change test to verify button is disabled (correct behavior)
C. Change implementation to allow clicking but show error

**Recommendation**: Option B - test should verify button is disabled, not enabled.

---

## Test Results Summary

### Before Fixes:
- 4 passed, 6 failed
- Failures: selector issues, setup panel, zero sensors

### After Fixes:
- 4 passed, 6 failed (different failures)
- Failures: state pollution, unimplemented features, timing

### Progress:
- ✅ Fixed all selector specificity issues
- ✅ Fixed setup panel expansion
- ✅ Fixed zero sensor assumptions
- ⚠️ Revealed deeper issues (state pollution, missing features)

## Next Steps

### Immediate (Fix Remaining Test Failures):

1. **Fix State Pollution** (30 min):
   - Add `/test/reset-state` endpoint
   - Call it at start of each test
   - OR: Use relative counts only (already done)

2. **Fix/Remove Set Button Feedback Test** (15 min):
   - Option A: Remove test (feedback not implemented)
   - Option B: Change test to verify target was set

3. **Fix Dropdown Selection** (1 hour):
   - Debug what test mode returns for devices
   - Fix wait condition to match actual device count
   - OR: Mock devices properly in test mode

4. **Fix Start Monitoring Test** (15 min):
   - Change test to expect button disabled (correct behavior)
   - Remove expectation of error message

### Medium Term (Improve Test Robustness):

5. **Add Test Isolation** (2 hours):
   - Implement state reset between tests
   - Add cleanup in page_fixture
   - Verify no state leaks

6. **Add Better Waits** (1 hour):
   - Replace `wait_for_timeout()` with condition-based waits
   - Add helper functions for common waits
   - Make tests more deterministic

### Long Term (Test Infrastructure):

7. **Add Test Helpers** (3 hours):
   - `ensure_sensor_exists(page, sensor_id)`
   - `connect_sensor(page, sensor_id, device_index)`
   - `reset_app_state(page)`

8. **Add Data Attributes** (2 hours):
   - Add `data-testid` to key UI elements
   - Update tests to use data attributes
   - More stable than text-based selectors

## Detailed Failure Analysis

### Test #1: `test_connect_button_visual_feedback`
**Status**: ❌ Still Failing  
**Error**: Timeout selecting dropdown option  
**Root Cause**: Dropdown not populated or wrong index  
**Fix**: Debug test mode device mocking

### Test #2: `test_disconnect_button_functionality`
**Status**: ❌ Still Failing  
**Error**: Timeout selecting dropdown option  
**Root Cause**: Same as Test #1  
**Fix**: Same as Test #1

### Test #3: `test_set_target_button_feedback`
**Status**: ❌ Still Failing  
**Error**: Button doesn't show "✓"  
**Root Cause**: Feature not implemented  
**Fix**: Remove test or implement feature

### Test #4: `test_add_sensor_button_functionality`
**Status**: ✅ Would Pass (if not for state pollution)  
**Error**: None in isolation  
**Fix**: Add state reset

### Test #5: `test_remove_sensor_button_functionality`
**Status**: ❌ Failing (State Pollution)  
**Error**: Expected 0 buttons, found 4  
**Root Cause**: Previous tests left sensors in state  
**Fix**: Add state reset

### Test #6: `test_start_monitoring_button_state_change`
**Status**: ❌ Still Failing  
**Error**: Timeout selecting dropdown option  
**Root Cause**: Same as Test #1  
**Fix**: Same as Test #1

### Test #7: `test_start_monitoring_without_connections_shows_error`
**Status**: ❌ Failing (Wrong Expectation)  
**Error**: Button is disabled (correct), test expects enabled (wrong)  
**Root Cause**: Test has wrong expectation  
**Fix**: Change test to expect disabled

## Recommendations for Chief Niska

### Priority 1: Quick Wins (1-2 hours)
1. Remove or fix `test_set_target_button_feedback` (feature not implemented)
2. Fix `test_start_monitoring_without_connections_shows_error` (wrong expectation)
3. These will get us to 6 passed, 4 failed

### Priority 2: Core Issues (2-3 hours)
1. Debug and fix dropdown selection timing (affects 3 tests)
2. Add state reset endpoint
3. This will get us to 9-10 passed, 0-1 failed

### Priority 3: Polish (3-4 hours)
1. Add test helpers
2. Add data-testid attributes
3. Improve test isolation

### Total Time Estimate: 6-9 hours to get all tests passing

## Conclusion

**Good News**:
- All selector issues fixed ✅
- All setup panel issues fixed ✅
- All zero-sensor assumptions fixed ✅
- Tests are now more robust and specific

**Bad News**:
- Revealed deeper issues (state pollution, missing features)
- 3 tests fail due to dropdown timing (same root cause)
- 1 test fails due to unimplemented feature
- 1 test fails due to state pollution
- 1 test fails due to wrong expectation

**Overall**: We made good progress. The test failures are now **real issues** (state pollution, timing, missing features) rather than test design flaws. This is actually better - we know what needs to be fixed.


