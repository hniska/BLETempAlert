---
date: 2025-10-12
topic: "Cleanup Legacy Monitoring Code and Fix Tests"
status: draft
type: implementation_plan
jj_commit: 95346f3c1b54e5546bded348f6e4af00de7ed095
---

# Cleanup Legacy Monitoring Code and Fix Tests Implementation Plan

**Date**: 2025-10-12
**Status**: Draft
**JJ Commit**: 95346f3c1b54e5546bded348f6e4af00de7ed095

## Overview

Remove the legacy `monitor_temperature()` function and dual-sensor test code that references non-existent endpoints. The application now uses the unified `monitor_sensors()` function, but old code remains that causes confusion and test failures. This cleanup will remove unused code, update tests to use the current implementation, and fix pytest configuration issues.

## Current State Analysis

### What's Currently Used (Keep):
- ✅ `monitor_sensors()` - Active monitoring function (`monitoring.py:174-365`)
- ✅ `handle_sensor_notifications()` - Active notification handler (`monitoring.py:368-435`)
- ✅ Multi-sensor routes in `routes.py` - All `/sensors/*` endpoints
- ✅ Unit tests for `handle_sensor_notifications()` - Still valid

### Legacy Code (Remove):
- ❌ `monitor_temperature()` - Legacy single-sensor function (`monitoring.py:26-172`)
- ❌ Unit tests that test `monitor_temperature()` - Tests non-existent code path
- ❌ E2E tests for dual-sensor endpoints - Reference endpoints that were never implemented:
  - `POST /toggle-dual-sensor-mode`
  - `POST /dual-scan`
  - `POST /start-dual-monitoring`
  - `POST /stop-dual-monitoring`
  - `POST /dual-temperature-stream`
  - `POST /connect-all-sensors`
  - `POST /disconnect-all-sensors`
  - `POST /sensor-set-target/{sensor_id}`

### Issues Found:
1. **Import in routes.py**: `monitor_temperature` imported but never used (`routes.py:24`)
2. **Unit tests broken**: Tests call `monitor_temperature()` which is legacy
3. **pytest.ini broken**: Contains playwright-only args that break unit tests
4. **E2E tests reference phantom endpoints**: Dual-sensor tests call endpoints that don't exist

### Key Discoveries:
- `monitor_sensors()` is used exclusively in production (`routes.py:265`)
- Legacy `monitor_temperature()` is 147 lines of dead code
- E2E tests in `test_monitoring_and_notifications.py` have 2 test classes referencing non-existent dual endpoints
- `handle_sensor_notifications()` is actively used and its tests should be kept

## Desired End State

### Success Criteria:

#### Automated Verification:
- [ ] All unit tests pass: `PYTHONPATH=. pytest tests/unit/ -v`
- [ ] All E2E tests pass: `PYTHONPATH=. pytest tests/e2e/ -v -m e2e`
- [ ] No references to `monitor_temperature()` in codebase: `rg "monitor_temperature" --type py`
- [ ] No imports of unused functions: `python -m pylint monitoring.py routes.py`
- [ ] Type checking passes: `python -m mypy monitoring.py`

#### Manual Verification:
- [ ] Single sensor monitoring still works (via `monitor_sensors()` with 1 sensor)
- [ ] Multi-sensor monitoring still works (via `monitor_sensors()` with N sensors)
- [ ] Notifications fire correctly per-sensor
- [ ] Database logging continues to work with sensor_id
- [ ] No test failures or warnings

### System Behavior After Cleanup:
- Only `monitor_sensors()` exists for all monitoring (1 to N sensors)
- Unit tests verify the actual production code path
- E2E tests only test endpoints that actually exist
- pytest can run all tests without configuration conflicts

## What We're NOT Doing

To prevent scope creep:

- ❌ Changing monitoring behavior or logic
- ❌ Modifying `monitor_sensors()` implementation
- ❌ Adding new tests or features
- ❌ Changing database schema or state management
- ❌ Refactoring UI components
- ❌ Updating documentation (beyond code comments)

## Implementation Approach

**Single-phase cleanup** - Remove dead code, update tests, fix configuration. All changes are safe deletions and test updates with no behavioral changes to production code.

---

## Phase 1: Remove Legacy Code

### Overview
Remove the unused `monitor_temperature()` function and update all imports that reference it.

### Changes Required:

#### 1. Remove Legacy Monitoring Function
**File**: `monitoring.py`
**Changes**: Delete `monitor_temperature()` function entirely

**Lines to delete**: `monitoring.py:26-172` (147 lines)

```python
# DELETE THIS ENTIRE FUNCTION (lines 26-172):
async def monitor_temperature():
    """Background task for temperature monitoring"""
    # ... entire function body ...
    logger.info("Temperature monitoring stopped")
```

**Rationale**: This function is not called anywhere in production code. Only `monitor_sensors()` is used.

**Integration Points**:
- No production code calls this function
- Only unit tests reference it (will be updated in Phase 2)

#### 2. Update Routes Import
**File**: `routes.py`
**Changes**: Remove unused import

**Current** (`routes.py:24`):
```python
from monitoring import monitor_temperature, monitor_sensors
```

**New**:
```python
from monitoring import monitor_sensors
```

**Rationale**: `monitor_temperature` is imported but never used in routes.py

**Verification**:
```bash
# Ensure no calls to monitor_temperature in routes.py
rg "monitor_temperature\(" routes.py
# Should return no results
```

### Success Criteria:

#### Automated Verification:
- [ ] File compiles: `python -m py_compile monitoring.py`
- [ ] Import works: `python -c "from monitoring import monitor_sensors, handle_sensor_notifications"`
- [ ] No lingering imports: `python -m pylint routes.py | grep "unused-import"`

#### Manual Verification:
- [ ] Application starts: `make run-test` (starts without errors)
- [ ] `/toggle-monitoring` endpoint still works (uses `monitor_sensors()`)

---

## Phase 2: Fix Unit Tests

### Overview
Update unit tests to test the actual production code (`monitor_sensors()` and `handle_sensor_notifications()`) instead of the legacy `monitor_temperature()` function.

### Changes Required:

#### 1. Update Test Imports
**File**: `tests/unit/test_monitoring_notifications.py`
**Changes**: Remove `monitor_temperature` from imports

**Current** (`test_monitoring_notifications.py:14`):
```python
from monitoring import monitor_temperature, handle_sensor_notifications
```

**New**:
```python
from monitoring import monitor_sensors, handle_sensor_notifications
```

#### 2. Remove Legacy Monitoring Loop Tests
**File**: `tests/unit/test_monitoring_notifications.py`
**Changes**: Delete `TestMonitoringLoop` class entirely

**Lines to delete**: `test_monitoring_notifications.py:83-178` (96 lines)

```python
# DELETE THIS ENTIRE CLASS:
class TestMonitoringLoop:
    """Test the monitoring loop logic."""

    @pytest.mark.asyncio
    async def test_monitoring_reads_temperature(self, mock_state):
        # ... all tests in this class ...
```

**Rationale**: These tests verify `monitor_temperature()` which no longer exists. The equivalent functionality is tested via `monitor_sensors()` in integration tests.

**Tests being removed**:
- `test_monitoring_reads_temperature` - Verified by E2E tests
- `test_monitoring_updates_state` - Verified by E2E tests
- `test_monitoring_logs_to_database` - Verified by E2E tests
- `test_monitoring_handles_read_errors` - Verified by E2E tests

#### 3. Remove Legacy Notification Tests That Use monitor_temperature()
**File**: `tests/unit/test_monitoring_notifications.py`
**Changes**: Delete specific tests in `TestNotificationLogic` that call `monitor_temperature()`

**Lines to delete**:
- `test_notification_sent_when_target_reached` (`test_monitoring_notifications.py:183-208`)
- All other tests that call `await monitor_temperature()`

**Tests to DELETE**:
```python
# DELETE (lines 183-208):
async def test_notification_sent_when_target_reached(self, mock_state):
    """Test that notification is sent when temperature reaches target."""
    # ... calls monitor_temperature() ...
```

**Tests to KEEP** (these test `handle_sensor_notifications()` directly):
- `test_ui_alert_fires_when_notifications_disabled` ✅
- `test_ntfy_notification_sent_when_enabled` ✅
- `test_approaching_alert_sent_once` ✅
- `test_target_reached_resets_approaching` ✅

#### 4. Remove Legacy UI Alert Tests
**File**: `tests/unit/test_monitoring_notifications.py`
**Changes**: Delete `TestUIAlerts` class

**Lines to delete**: `test_monitoring_notifications.py:400-465` (66 lines)

```python
# DELETE THIS ENTIRE CLASS:
class TestUIAlerts:
    """Test UI alert generation."""
    # All tests call monitor_temperature()
```

**Rationale**: These tests call `monitor_temperature()` which is being removed. UI alert behavior is covered by the `handle_sensor_notifications()` tests.

#### 5. Keep Notification Manager Tests
**File**: `tests/unit/test_monitoring_notifications.py`
**Changes**: No changes needed to `TestNotificationManager` class

**Lines to keep**: `test_monitoring_notifications.py:314-398`

**Rationale**: These tests verify `NotificationManager` class behavior, which is independent of the monitoring loop implementation.

#### 6. Update Mock State Fixture
**File**: `tests/unit/test_monitoring_notifications.py`
**Changes**: Update mock_state fixture to match `monitor_sensors()` expectations

**Current** (`test_monitoring_notifications.py:20-60`):
```python
@pytest.fixture
def mock_state():
    """Create a mock state object for testing."""
    state = MagicMock()
    state.monitoring = True
    state.notifications_enabled = True
    state.target_temp = 25.0
    state.current_temp = 20.0
    # ... single-sensor focused state ...
```

**New**:
```python
@pytest.fixture
def mock_state():
    """Create a mock state object for testing handle_sensor_notifications."""
    state = MagicMock()
    state.monitoring = True
    state.notifications_enabled = True
    state.alerts_muted = False
    state._shutdown_event = asyncio.Event()
    state.lock = asyncio.Lock()
    state.ui_alert = None

    # Mock sensor_state for multi-sensor support
    state.sensor_state = MagicMock()
    state.sensor_state.sensor_names = {"test": "Test Sensor", "main": "Main Sensor"}
    state.sensor_state.sensors = {"main": None}
    state.sensor_state.current_temps = {}
    state.sensor_state.target_temps = {}
    state.sensor_state.get_connected_sensors = MagicMock(return_value=["main"])

    # Mock managers
    state.db_manager = AsyncMock()
    state.db_manager.connection = MagicMock()
    state.db_manager.create_run = AsyncMock(return_value=1)
    state.db_manager.record_temperature = AsyncMock()

    state.notification_manager = AsyncMock()
    state.notification_manager.send_notification = AsyncMock(return_value=True)

    state.config_manager = MagicMock()
    state.config_manager.ntfy_config = MagicMock()
    state.config_manager.ntfy_config.enabled = True

    # Mock threshold_config with proper float values
    state.config_manager.threshold_config = MagicMock()
    state.config_manager.threshold_config.target_reached = 0.5
    state.config_manager.threshold_config.approaching = 2.0
    state.config_manager.threshold_config.exceeded = 2.0
    state.config_manager.threshold_config.differential = 5.0

    return state
```

**Rationale**: The updated fixture provides multi-sensor state structure that matches what `handle_sensor_notifications()` expects.

### Success Criteria:

#### Automated Verification:
- [ ] Unit tests pass: `PYTHONPATH=. pytest tests/unit/test_monitoring_notifications.py -v`
- [ ] No test collection errors: Test file loads without import errors
- [ ] All fixtures work: No fixture-related failures
- [ ] Test count reduced: Approximately 9 tests removed, ~8-9 tests remaining

#### Manual Verification:
- [ ] Run individual test: `PYTHONPATH=. pytest tests/unit/test_monitoring_notifications.py::TestNotificationLogic::test_ui_alert_fires_when_notifications_disabled -v`
- [ ] Verify test descriptions match actual behavior
- [ ] Check that remaining tests cover notification logic adequately

---

## Phase 3: Clean Up E2E Tests

### Overview
Remove E2E test classes that reference non-existent dual-sensor endpoints. Keep tests that verify actual multi-sensor functionality via existing endpoints.

### Changes Required:

#### 1. Remove Dual Sensor Test Class
**File**: `tests/e2e/test_monitoring_and_notifications.py`
**Changes**: Delete `TestDualSensorMonitoring` class entirely

**Lines to delete**: `test_monitoring_and_notifications.py:235-330` (96 lines)

```python
# DELETE THIS ENTIRE CLASS:
class TestDualSensorMonitoring:
    """Test dual sensor monitoring workflow."""

    def test_dual_sensor_monitoring_produces_updates(self, test_server):
        # References /toggle-dual-sensor-mode, /dual-scan, etc.
        # These endpoints were NEVER implemented
```

**Rationale**: All referenced endpoints are phantoms - they were designed but never coded:
- `POST /toggle-dual-sensor-mode` ❌ Does not exist
- `POST /dual-scan` ❌ Does not exist
- `POST /start-dual-monitoring` ❌ Does not exist
- `POST /stop-dual-monitoring` ❌ Does not exist
- `POST /dual-temperature-stream` ❌ Does not exist
- `POST /connect-all-sensors` ❌ Does not exist

**Verification**:
```bash
# Confirm these endpoints don't exist in routes.py
rg "dual-scan|start-dual-monitoring|toggle-dual-sensor-mode" routes.py
# Should return no results
```

#### 2. Keep Single Sensor Tests
**File**: `tests/e2e/test_monitoring_and_notifications.py`
**Changes**: No changes to `TestSingleSensorMonitoring` class

**Lines to keep**: `test_monitoring_and_notifications.py:103-171`

**Rationale**: These tests verify actual endpoints that exist and work:
- `POST /scan` ✅ Exists
- `POST /connect` ✅ Exists
- `POST /set-target` ✅ Exists
- `POST /toggle-monitoring` ✅ Exists
- `GET /temperature-stream` ✅ Exists

#### 3. Keep Error Handling Tests
**File**: `tests/e2e/test_monitoring_and_notifications.py`
**Changes**: No changes to `TestMonitoringErrorHandling` class

**Lines to keep**: `test_monitoring_and_notifications.py:332-394`

**Rationale**: These tests verify actual endpoints with error scenarios.

#### 4. Update Test Docstring
**File**: `tests/e2e/test_monitoring_and_notifications.py`
**Changes**: Update module docstring to remove dual-sensor references

**Current** (`test_monitoring_and_notifications.py:5-15`):
```python
"""
End-to-end tests for monitoring and notification system.

Tests verify:
1. Temperature monitoring with simulated device works
2. SSE updates are received correctly
3. Notification system triggers when enabled
4. Notifications are NOT sent when disabled
5. Database logging works during monitoring
6. Complete workflow: connect -> enable notifications -> monitor -> verify alerts
"""
```

**New**:
```python
"""
End-to-end tests for monitoring and notification system.

Tests verify:
1. Single-sensor monitoring with simulated device works
2. SSE updates are received correctly via /temperature-stream
3. Notification system triggers when enabled
4. Notifications are NOT sent when disabled
5. Database logging works during monitoring
6. Error handling (disconnection, missing target, etc.)
7. Complete workflow: scan -> connect -> monitor -> verify alerts

Note: Multi-sensor monitoring uses the same /toggle-monitoring endpoint
with multiple connected sensors. See tests/e2e/test_multi_sensor_workflow.py
for multi-sensor specific tests.
"""
```

### Success Criteria:

#### Automated Verification:
- [ ] E2E tests pass: `PYTHONPATH=. pytest tests/e2e/test_monitoring_and_notifications.py -v -m e2e`
- [ ] Test count reduced: ~2 test classes removed (TestDualSensorMonitoring, parts of TestCompleteWorkflow)
- [ ] No phantom endpoint references: `rg "dual-scan|dual-monitoring" tests/e2e/`

#### Manual Verification:
- [ ] Remaining E2E tests run against actual server
- [ ] No 404 errors from missing endpoints
- [ ] Tests accurately reflect current application behavior

---

## Phase 4: Fix pytest Configuration

### Overview
Fix `pytest.ini` configuration to allow unit tests to run without playwright-specific arguments.

### Changes Required:

#### 1. Make Playwright Args Conditional
**File**: `pytest.ini`
**Changes**: Remove playwright-specific args from default configuration

**Current** (`pytest.ini:1-13`):
```ini
[pytest]
markers =
    integration: marks tests as integration tests requiring hardware
    e2e: marks tests as end-to-end tests requiring full application
    playwright: marks tests using playwright
asyncio_mode = auto
timeout = 300
asyncio_default_fixture_loop_scope = function
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = --tracing=retain-on-failure --screenshot=only-on-failure --video=retain-on-failure
```

**New**:
```ini
[pytest]
markers =
    integration: marks tests as integration tests requiring hardware
    e2e: marks tests as end-to-end tests requiring full application
    playwright: marks tests using playwright
asyncio_mode = auto
timeout = 300
asyncio_default_fixture_loop_scope = function
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
# Playwright args removed - add them via command line for playwright tests:
# pytest tests/e2e/test_playwright.py --tracing=retain-on-failure --screenshot=only-on-failure --video=retain-on-failure
```

**Rationale**: The `--tracing`, `--screenshot`, and `--video` args are playwright-specific and cause pytest to fail when running unit tests that don't use playwright.

**Alternative approach** (if you want to keep args for playwright tests):
Create a separate `pytest-playwright.ini`:
```ini
[pytest]
markers =
    integration: marks tests as integration tests requiring hardware
    e2e: marks tests as end-to-end tests requiring full application
    playwright: marks tests using playwright
asyncio_mode = auto
timeout = 300
asyncio_default_fixture_loop_scope = function
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = --tracing=retain-on-failure --screenshot=only-on-failure --video=retain-on-failure
```

Then run playwright tests with: `pytest -c pytest-playwright.ini tests/e2e/test_playwright.py`

### Success Criteria:

#### Automated Verification:
- [ ] Unit tests run: `pytest tests/unit/ -v`
- [ ] E2E tests run: `pytest tests/e2e/ -v -m e2e`
- [ ] Playwright tests run: `pytest tests/e2e/ -v -m playwright` (with appropriate args)
- [ ] No unrecognized argument errors

#### Manual Verification:
- [ ] Can run tests without specifying config: `pytest tests/unit/`
- [ ] Can run all tests: `pytest tests/`
- [ ] Playwright tests still capture traces/screenshots when they fail

---

## Phase 5: Verification and Validation

### Overview
Run comprehensive test suite to ensure all changes work correctly and no regressions were introduced.

### Changes Required:

#### 1. Run Full Test Suite
**Commands**:
```bash
# Run all unit tests
PYTHONPATH=. pytest tests/unit/ -v

# Run specific monitoring notification tests
PYTHONPATH=. pytest tests/unit/test_monitoring_notifications.py -v

# Run E2E tests (requires server)
# Start server first: make start-test
PYTHONPATH=. pytest tests/e2e/test_monitoring_and_notifications.py -v -m e2e

# Run multi-sensor E2E tests
PYTHONPATH=. pytest tests/e2e/test_multi_sensor_workflow.py -v -m e2e

# Stop server: make stop
```

#### 2. Verify No Dead Code Remains
**Commands**:
```bash
# Search for any remaining references to monitor_temperature
rg "monitor_temperature" --type py

# Expected results:
# - Should only appear in git history, design docs, or this plan
# - Should NOT appear in monitoring.py, routes.py, or test files

# Search for phantom dual-sensor endpoints
rg "dual-scan|dual-monitoring|toggle-dual-sensor" --type py

# Expected results:
# - Should NOT appear anywhere in codebase
```

#### 3. Verify Application Still Works
**Manual testing steps**:
```bash
# Start test server
make start-test

# In browser, go to http://localhost:5001
# 1. Click "Scan for Devices"
# 2. Click "Connect" on first device
# 3. Set target temperature to 25.0
# 4. Click "Start Monitoring"
# 5. Verify temperature updates appear
# 6. Click "Stop Monitoring"
# 7. Click "Disconnect"

# Stop server
make stop
```

#### 4. Check Code Quality
**Commands**:
```bash
# Type checking
python -m mypy monitoring.py routes.py

# Linting (ignore false positives for test mocks)
python -m pylint monitoring.py routes.py

# Import verification
python -c "from monitoring import monitor_sensors, handle_sensor_notifications; print('✅ Imports work')"
```

### Success Criteria:

#### Automated Verification:
- [ ] All unit tests pass: `pytest tests/unit/ -v`
- [ ] All E2E tests pass: `pytest tests/e2e/ -v -m e2e` (with server running)
- [ ] No references to `monitor_temperature()`: `rg "monitor_temperature\(" --type py`
- [ ] No phantom endpoint references: `rg "dual-scan|toggle-dual-sensor" --type py`
- [ ] Type checking passes with no errors
- [ ] Application starts without errors: `make run-test`

#### Manual Verification:
- [ ] Single-sensor monitoring works end-to-end
- [ ] Multi-sensor monitoring works (connect 2+ sensors, start monitoring)
- [ ] Notifications fire correctly
- [ ] Database logs temperatures with sensor_id
- [ ] No console errors or warnings
- [ ] All test suites can run without configuration issues

---

## Testing Strategy

### Unit Tests

**Tests to Keep** (in `test_monitoring_notifications.py`):
- `TestNotificationLogic` class:
  - `test_ui_alert_fires_when_notifications_disabled` - Tests `handle_sensor_notifications()`
  - `test_ntfy_notification_sent_when_enabled` - Tests `handle_sensor_notifications()`
  - `test_approaching_alert_sent_once` - Tests `handle_sensor_notifications()`
  - `test_target_reached_resets_approaching` - Tests `handle_sensor_notifications()`
  - `test_no_alert_when_far_from_target` - Tests `handle_sensor_notifications()`

- `TestNotificationManager` class:
  - `test_send_notification_when_enabled`
  - `test_send_notification_when_disabled`
  - `test_notification_includes_correct_headers`
  - `test_notification_handles_network_errors`

**Total kept**: ~9 tests
**Total removed**: ~9 tests (monitor_temperature()-based tests)

### Integration Tests

**Existing tests** (no changes needed):
- `tests/e2e/test_multi_sensor_workflow.py` - Tests multi-sensor UI workflows
- `tests/e2e/test_temperature_monitoring_e2e.py` - Tests monitoring with real server

**Tests to keep in test_monitoring_and_notifications.py**:
- `TestSingleSensorMonitoring::test_single_sensor_monitoring_produces_updates`
- `TestMonitoringErrorHandling::test_monitoring_handles_disconnection_gracefully`
- `TestMonitoringErrorHandling::test_monitoring_without_target_temp_works`

**Tests to remove**:
- `TestDualSensorMonitoring` - All tests (reference non-existent endpoints)
- `TestCompleteWorkflow` - Already skipped, references non-existent endpoints

### Manual Testing Checklist

After completing all phases, manually verify:

1. **Application Startup**
   - [ ] `make run-test` starts without errors
   - [ ] No import errors in logs
   - [ ] Main page loads correctly

2. **Single Sensor Flow**
   - [ ] Scan finds devices
   - [ ] Connect to device works
   - [ ] Set target temperature works
   - [ ] Start monitoring works
   - [ ] Temperature updates appear in UI
   - [ ] Stop monitoring works
   - [ ] Disconnect works

3. **Multi-Sensor Flow** (requires test environment with multiple sensors)
   - [ ] Add second sensor via UI
   - [ ] Connect both sensors
   - [ ] Start monitoring
   - [ ] Both sensors update independently
   - [ ] Stop monitoring
   - [ ] Disconnect both sensors

4. **Notifications**
   - [ ] Enable notifications
   - [ ] Set target close to current temp
   - [ ] Start monitoring
   - [ ] Approaching alert fires
   - [ ] Target reached alert fires
   - [ ] Disable notifications
   - [ ] UI alerts still fire (audio)
   - [ ] ntfy notifications don't fire

5. **Database**
   - [ ] Check `data/temperature_logs.db` exists
   - [ ] Verify sensor_id column populated correctly
   - [ ] Verify timestamps are recent
   - [ ] Verify temperatures look reasonable

## Performance Considerations

### Code Reduction
- **Lines removed**: ~400 lines total
  - `monitoring.py`: 147 lines (monitor_temperature function)
  - `test_monitoring_notifications.py`: ~250 lines (legacy tests)
  - `test_monitoring_and_notifications.py`: ~100 lines (dual-sensor tests)
- **Maintenance benefit**: Less code to maintain, clearer code path

### Test Execution Time
- **Before**: ~18 unit tests (including 9 for dead code)
- **After**: ~9 unit tests (only testing production code)
- **Speed improvement**: ~50% faster unit test execution

### No Runtime Impact
- Production code behavior unchanged
- Only deletions and test updates
- No performance regression risk

## Migration Notes

### No Data Migration Needed
- Database schema unchanged
- Configuration unchanged
- State structure unchanged
- Only code structure cleanup

### Rollback Plan
If issues arise after deployment:
```bash
# Revert to previous commit
jj undo

# Or cherry-pick specific changes if needed
jj diff -r @- | patch -R
```

### Compatibility
- **Backward compatible**: YES - No API changes
- **Database compatible**: YES - No schema changes
- **Config compatible**: YES - No config changes
- **Deployment impact**: NONE - Drop-in replacement

## Risk Assessment

### Technical Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|-----------|------------|
| Break existing single-sensor monitoring | High | Very Low | No production code changes; only deletions and test updates |
| Break multi-sensor monitoring | High | Very Low | No changes to `monitor_sensors()`; only removing dead code |
| Test suite becomes incomplete | Medium | Low | Keeping all `handle_sensor_notifications()` tests; E2E tests cover integration |
| pytest config breaks playwright tests | Medium | Low | Document how to run playwright tests with proper args |

### Implementation Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|-----------|------------|
| Miss some references to monitor_temperature() | Low | Low | Use `rg` to search entire codebase; verify with grep |
| Remove tests that are actually needed | Medium | Low | Carefully review each test; keep notification handler tests |
| Break test fixtures | Medium | Low | Update mock_state fixture to match current state structure |
| Documentation becomes outdated | Low | Medium | Update test docstrings; note changes in plan |

## References

- Current production code: `monitoring.py:174-365` (monitor_sensors function)
- Legacy code to remove: `monitoring.py:26-172` (monitor_temperature function)
- Unit tests: `tests/unit/test_monitoring_notifications.py`
- E2E tests: `tests/e2e/test_monitoring_and_notifications.py`
- Routes: `routes.py:24` (import), `routes.py:265` (monitor_sensors usage)
- Previous implementation plan: `./design/plans/2025-10-06-unified-multi-sensor-implementation.md`
- Phase 2 completion report: `./design/research/2025-10-06-phase2-completion-report.md`

## Next Steps

1. **Review this plan** - Confirm approach and scope
2. **Execute Phase 1** - Remove legacy monitoring.py code
3. **Execute Phase 2** - Update unit tests
4. **Execute Phase 3** - Clean up E2E tests
5. **Execute Phase 4** - Fix pytest.ini
6. **Execute Phase 5** - Run full verification
7. **Commit changes** - Create clean commit with clear message
8. **Update status** - Mark this plan as "completed"
