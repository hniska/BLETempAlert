---
date: 2025-10-08 09:15:00
topic: "E2E Testing Implementation for HTMX + SSE + Browser Alerts"
status: draft
type: implementation_plan
jj_commit: f2256c8a
---

# E2E Testing Implementation for HTMX + SSE + Browser Alerts

**Date**: 2025-10-08 09:15:00
**Status**: Draft
**JJ Commit**: f2256c8a

## Overview

Implement comprehensive end-to-end testing for the temperature monitoring application's HTMX interactions, Server-Sent Events (SSE) feeds, and browser alert system. This builds incrementally on existing Playwright infrastructure while adding sophisticated testing patterns from research to prevent regressions in critical user flows.

## Current State Analysis

### Key Discoveries:
- **Existing E2E infrastructure**: Playwright partially integrated with `make test-e2e` target in Makefile:163
- **Test mode system**: `--test-mode` flag implemented via `device_utils.py:9` with `TEST_MODE` global
- **SSE implementation**: Vanilla EventSource at `/temperature-stream` endpoint in `unified_routes.py:104`
- **Alert system**: `state.ui_alert` → SSE → `htmx:sseMessage` → `playAlert()` in `static/js/main.js:10`
- **Current selectors**: Mix of IDs/classes, no `data-testid` attributes for stable testing
- **Pytest configuration**: E2E markers exist in `pytest.ini:4`, timeout set to 300s

### Pattern to Follow:
- Existing E2E test structure in `tests/e2e/test_dual_sensor_workflow.py` uses server fixture and Playwright sync API
- Current test mode creates deterministic mock sensors via `device_utils.py:38`
- SSE debugging already comprehensive with `window._sseDebug` object in `unified_routes.py:146`

### Constraint to Work Within:
- Must use existing `--test-mode` system, not create separate mock endpoints
- Must work with vanilla EventSource implementation (not HTMX SSE extension)
- Must integrate with current pytest fixtures and server startup patterns

## Desired End State

A robust E2E testing suite that:
1. **Prevents regressions** in HTMX interactions, SSE feeds, and browser alerts
2. **Uses stable selectors** via `data-testid` attributes on key interactive elements
3. **Provides deterministic testing** with enhanced test mode configuration
4. **Captures failures effectively** with traces/screenshots only on failure
5. **Integrates seamlessly** with existing CI/CD via enhanced Make targets

**Verification**: Tests pass consistently in CI, catch regressions before deployment, and provide actionable failure artifacts.

## What We're NOT Doing

- Replacing existing EventSource implementation with HTMX SSE extension
- Creating separate mock endpoints (using existing `--test-mode`)
- Overhauling current alert system (just adding test harness)
- Changing existing test file structure or pytest configuration
- Adding Node.js toolchain or Happy-DOM (staying Python-first)

## Implementation Approach

**Incremental Enhancement Strategy**: Build on existing Playwright setup while adding research-based patterns for HTMX readiness, SSE monitoring, and alert capture. Each phase adds capabilities without breaking existing functionality.

## Phase 1: Foundation Setup

### Overview
Enhance existing test infrastructure with proper Playwright installation, stable selectors, and improved test mode configuration.

### Changes Required:

#### 1. Playwright Installation & Dependencies
**File**: `requirements.txt`
**Changes**: Add Playwright dependencies

```python
# Add to existing requirements.txt
pytest-playwright==0.4.4
playwright==1.40.0
```

**Integration Points**: Works with existing pytest configuration in `pytest.ini`

#### 2. Enhanced Test Mode Configuration
**File**: `device_utils.py`
**Changes**: Add test mode enhancements for deterministic SSE timing

```python
# Around line 9, enhance TEST_MODE configuration
TEST_MODE: bool = False
TEST_SSE_INTERVAL: float = 0.5  # Fast SSE updates in test mode
TEST_SSE_COUNT: int = 5  # Limited number of events in test mode

def configure_test_mode(test_mode: bool):
    """Configure test mode with enhanced settings for E2E testing"""
    global TEST_MODE, DeviceClass
    
    TEST_MODE = test_mode
    DeviceClass = MockPascoDevice if test_mode else PascoDevice
    
    if test_mode:
        logger.info("Test mode enabled with deterministic SSE timing")
    else:
        logger.info(f"Production mode using real {DeviceClass.__name__}")
```

**Integration Points**: Called from existing `main.py:74` argument parsing

#### 3. Stable Test Selectors
**File**: `unified_routes.py`
**Changes**: Add `data-testid` attributes to key interactive elements

```python
# Around line 92, enhance sensor grid with test ID
Div(
    id="dashboard-sensor-grid",
    data_testid="sensor-grid",  # Add stable selector
    # ... existing content
)

# Around line 176, enhance HTMX refresh targets
htmx.ajax('GET', '/refresh-sensor-list', {
    target: '[data-testid="sensor-list"]',  # Use stable selector
    swap: 'outerHTML'
});
```

**Integration Points**: Works with existing HTMX setup and SSE implementation

#### 4. Test Mode Window Object
**File**: `unified_routes.py`
**Changes**: Expose test mode state to browser for test utilities

```javascript
// Around line 146, enhance _sseDebug object
window._sseDebug = {
    eventSource: eventSource,
    sensorGrid: sensorGrid,
    testMode: ${TEST_MODE},  # Inject from server
    testUpdate: function(htmlContent) {
        console.log('🧪 [SSE] Testing manual update...');
        sensorGrid.innerHTML = htmlContent || '<div>Test content</div>';
    }
};

// Add test mode helpers
if (window._sseDebug.testMode) {
    window.TEST = {
        enabled: true,
        noBlockingDialogs: false  # Will be enhanced in Phase 2
    };
}
```

**Integration Points**: Builds on existing SSE debug infrastructure

### Success Criteria:

#### Automated Verification:
- [ ] Tests pass: `pytest tests/e2e/ -v`
- [ ] Playwright browsers install: `playwright install chromium --with-deps`
- [ ] Enhanced test mode works: `make run-test` shows deterministic timing logs
- [ ] Stable selectors accessible: `document.querySelector('[data-testid="sensor-grid"]')` returns element

#### Manual Verification:
- [ ] Test mode page loads with `window.TEST` object available in browser console
- [ ] SSE updates occur every 0.5s in test mode (vs 3s in production)
- [ ] All critical interactive elements have `data-testid` attributes
- [ ] Existing functionality unchanged in production mode

---

## Phase 2: Testing Utilities

### Overview
Create helper utilities for HTMX readiness detection, SSE connection monitoring, and browser dialog capture.

### Changes Required:

#### 1. HTMX Readiness Helper
**File**: `tests/e2e/helpers.py` (new file)
**Changes**: Create utility functions for test reliability

```python
"""E2E testing helper utilities for HTMX + SSE + Alerts"""
import asyncio
from playwright.async_api import Page

async def wait_for_htmx_ready(page: Page, timeout: int = 5000):
    """Wait for HTMX to initialize and settle"""
    # Wait for HTMX to be loaded
    await page.wait_for_function('() => window.htmx', timeout=timeout)
    
    # Wait for any pending HTMX operations to complete
    await page.wait_for_function("""
        () => {
            if (!window.htmx) return false;
            // Check for HTMX activity indicators
            const activeRequests = document.querySelectorAll('.htmx-request, .htmx-settling, .htmx-swapping, .htmx-added');
            return activeRequests.length === 0;
        }
    """, timeout=timeout)

async def wait_for_sse_connection(page: Page, timeout: int = 10000):
    """Wait for SSE EventSource connection to be established"""
    await page.wait_for_function("""
        () => {
            return window._sseDebug && 
                   window._sseDebug.eventSource && 
                   window._sseDebug.eventSource.readyState === 1;  // OPEN
        }
    """, timeout=timeout)

async def capture_next_dialog(page: Page):
    """Capture the next browser dialog that appears"""
    dialog_info = {}
    
    async def handler(dialog):
        dialog_info['type'] = dialog.type
        dialog_info['message'] = dialog.message
        await dialog.accept()
    
    page.once('dialog', handler)
    return dialog_info
```

**Integration Points**: Used by E2E tests to ensure reliable timing

#### 2. Alert Toast Harness
**File**: `static/js/main.js`
**Changes**: Add test-mode toast system for non-blocking alerts

```javascript
// Around line 10, enhance playAlert function
function playAlert(audioId, message) {
    console.log('playAlert called:', { audioId, message, alertsMuted });
    if (alertsMuted) return;
    
    // In test mode, use toast instead of blocking dialog
    if (window.TEST && window.TEST.noBlockingDialogs) {
        showTestToast(message);
        return;
    }
    
    // Existing production alert logic
    const audio = document.getElementById(audioId);
    const alertMessage = document.getElementById('alert-message');
    
    if (audio && alertDialog && alertMessage) {
        console.log('Playing audio and showing dialog...');
        audio.play().catch(error => console.warn('Audio playback failed:', error));
        alertMessage.textContent = message;
        alertDialog.showModal();
    }
}

function showTestToast(message) {
    let toast = document.getElementById('test-toast');
    if (!toast) {
        // Create toast element if it doesn't exist
        toast = document.createElement('div');
        toast.id = 'test-toast';
        toast.setAttribute('data-testid', 'alert-toast');
        toast.setAttribute('data-visible', '0');
        toast.setAttribute('aria-live', 'polite');
        toast.style.cssText = 'position:fixed;top:20px;right:20px;background:#333;color:white;padding:10px;border-radius:4px;z-index:9999;display:none;';
        document.body.appendChild(toast);
    }
    
    toast.textContent = message;
    toast.style.display = 'block';
    toast.setAttribute('data-visible', '1');
    
    // Auto-hide after 2 seconds
    setTimeout(() => {
        toast.setAttribute('data-visible', '0');
        toast.style.display = 'none';
    }, 2000);
}
```

**Integration Points**: Works with existing `playAlert()` function and alert system

#### 3. Enhanced Test Mode Controls
**File**: `unified_routes.py`
**Changes**: Add query parameter support for test mode configuration

```python
# Around line 70, enhance main_page route
@app.get("/")
def main_page(test: bool = False, no_dialogs: bool = False):
    """Single unified page that adapts to sensor configuration."""
    
    # Determine test mode from query params or global state
    test_mode_active = test or TEST_MODE
    no_blocking_dialogs = no_dialogs and test_mode_active
    
    # ... existing page setup ...
    
    # Around line 216, enhance test mode injection
    if (window._sseDebug.testMode) {
        window.TEST = {
            enabled: true,
            noBlockingDialogs: ${str(no_blocking_dialogs).lower()}
        };
        console.log('🧪 [TEST] Test mode active:', window.TEST);
    }
```

**Integration Points**: Builds on existing test mode system and route structure

### Success Criteria:

#### Automated Verification:
- [ ] Helper functions work: `pytest tests/e2e/test_helpers.py -v`
- [ ] HTMX readiness detection: Test can wait for HTMX without race conditions
- [ ] SSE connection monitoring: Test can verify EventSource is connected
- [ ] Toast harness functional: `?test=1&no_dialogs=1` shows toast instead of alert

#### Manual Verification:
- [ ] Test mode toast appears when alert triggered (no blocking dialog)
- [ ] Toast has `data-testid="alert-toast"` and `data-visible="1"` when shown
- [ ] HTMX operations complete before test assertions run
- [ ] SSE connection established before expecting temperature updates

---

## Phase 3: Core E2E Tests

### Overview
Implement comprehensive E2E tests for temperature feed display, continuous updates, alert triggering, and threshold configuration.

### Changes Required:

#### 1. Enhanced E2E Test Suite
**File**: `tests/e2e/test_temperature_monitoring_e2e.py` (new file)
**Changes**: Create comprehensive test coverage for critical flows

```python
"""Comprehensive E2E tests for temperature monitoring with HTMX + SSE + Alerts"""
import pytest
from playwright.async_api import async_playwright, expect
from .helpers import wait_for_htmx_ready, wait_for_sse_connection, capture_next_dialog

@pytest.mark.e2e
@pytest.mark.playwright
class TestTemperatureMonitoringE2E:

    @pytest.fixture
    async def browser_page(self):
        """Setup browser and page for tests"""
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)  # headed for debugging
            page = await browser.new_page()
            yield page
            await browser.close()

    async def test_temperature_feed_displays_via_sse(self, browser_page):
        """Test that SSE temperature feed displays readings"""
        page = browser_page
        
        # Navigate to app in test mode with deterministic timing
        await page.goto('http://localhost:5001?test=1')
        
        # Wait for HTMX to be ready
        await wait_for_htmx_ready(page)
        
        # Wait for SSE connection
        await wait_for_sse_connection(page)
        
        # Wait for temperature reading to appear
        await page.wait_for_selector('[data-testid="sensor-grid"]', state='visible')
        
        # Verify reading has content and proper format
        sensor_grid = page.locator('[data-testid="sensor-grid"]')
        content = await sensor_grid.text_content()
        assert content
        assert '°C' in content or '°F' in content
        
    async def test_temperature_updates_continuously(self, browser_page):
        """Test that temperature readings update over time via SSE"""
        page = browser_page
        
        await page.goto('http://localhost:5001?test=1')
        await wait_for_htmx_ready(page)
        await wait_for_sse_connection(page)
        
        # Get first reading
        await page.wait_for_selector('[data-testid="sensor-grid"]')
        first_reading = await page.locator('[data-testid="sensor-grid"]').text_content()
        
        # Wait for SSE update (test mode sends every 0.5s)
        await page.wait_for_timeout(1000)
        
        # Get second reading
        second_reading = await page.locator('[data-testid="sensor-grid"]').text_content()
        
        # In test mode, readings should be deterministic and change
        assert second_reading
        assert first_reading != second_reading  # Content should update
        
    async def test_alert_shows_on_threshold_breach(self, browser_page):
        """Test that browser alert appears when temperature exceeds threshold"""
        page = browser_page
        
        # Setup dialog capture before navigation
        dialog_captured = await capture_next_dialog(page)
        
        # Navigate with test mode and toast harness
        await page.goto('http://localhost:5001?test=1&no_dialogs=1')
        await wait_for_htmx_ready(page)
        
        # Set a very low threshold that will be breached
        threshold_input = page.locator('[data-testid="threshold-input"]')
        if await threshold_input.count() > 0:
            await threshold_input.fill('0')
            await page.click('[data-testid="set-threshold-button"]')
        
        # Wait for alert toast to appear (should trigger quickly in test mode)
        await page.wait_for_selector('[data-testid="alert-toast"][data-visible="1"]', timeout=10000)
        
        # Verify toast content
        toast = page.locator('[data-testid="alert-toast"]')
        toast_text = await toast.text_content()
        assert 'temperature' in toast_text.lower()
        
    async def test_htmx_requests_to_server(self, browser_page):
        """Test that HTMX makes expected requests to server"""
        page = browser_page
        
        # Setup request interception
        requests_made = []
        
        def log_request(request):
            requests_made.append(request.url)
        
        page.on('request', log_request)
        
        await page.goto('http://localhost:5001?test=1')
        await wait_for_htmx_ready(page)
        
        # Verify SSE endpoint was requested
        assert any('/temperature-stream' in url for url in requests_made)
        
        # Verify main page was loaded
        assert any('localhost:5001' in url for url in requests_made)
```

**Integration Points**: Uses existing server fixture pattern from `test_dual_sensor_workflow.py`

#### 2. SSE Contract Test
**File**: `tests/unit/test_sse_contract.py` (new file)
**Changes**: Fast contract test for SSE endpoint without browser

```python
"""Contract tests for SSE endpoints"""
import pytest
import httpx
from sseclient import SSEClient

@pytest.mark.asyncio
async def test_temperature_stream_contract():
    """Test SSE endpoint returns proper format and content"""
    url = 'http://localhost:5001/temperature-stream?test=1'
    
    timeout = httpx.Timeout(10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream('GET', url, headers={'Accept': 'text/event-stream'}) as response:
            assert response.status_code == 200
            assert response.headers['content-type'].startswith('text/event-stream')
            
            # Read first few SSE events
            content = b''
            async for chunk in response.aiter_bytes():
                content += chunk
                if b'data:' in content and len(content) > 500:  # Got some data
                    break
            
            # Verify SSE format
            content_str = content.decode('utf-8')
            assert 'data:' in content_str
            assert 'temperature' in content_str.lower() or 'sensor' in content_str.lower()
```

**Integration Points**: Runs against same test server as E2E tests

#### 3. Enhanced Existing Tests
**File**: `tests/e2e/test_dual_sensor_workflow.py`
**Changes**: Add stable selectors and HTMX readiness to existing tests

```python
# Around line 88, enhance scan button test
async def test_scan_button_clickable(self, page_fixture: Page, server):
    """Test scan for devices button is clickable and returns results."""
    page_fixture.goto(server + "?test=1")  # Add test mode
    
    # Wait for HTMX readiness
    await wait_for_htmx_ready(page_fixture)
    
    # Enable dual sensor mode
    page_fixture.locator('input[name="dual_sensor_mode"]').check()
    await wait_for_htmx_ready(page_fixture)  # Wait after mode change
    
    # Click scan button using stable selector
    scan_button = page_fixture.locator('[data-testid="scan-devices-button"]')
    expect(scan_button).to_be_visible()
    scan_button.click()
    
    # Wait for HTMX to complete scan operation
    await wait_for_htmx_ready(page_fixture)
    
    # Verify devices appear using stable selector
    device_select = page_fixture.locator('[data-testid="sensor-1-device-select"]')
    expect(device_select).to_be_visible()
```

**Integration Points**: Builds on existing test structure while adding reliability

### Success Criteria:

#### Automated Verification:
- [ ] All E2E tests pass: `pytest tests/e2e/ -v -m e2e`
- [ ] SSE contract test passes: `pytest tests/unit/test_sse_contract.py -v`
- [ ] Enhanced existing tests pass: `pytest tests/e2e/test_dual_sensor_workflow.py -v`
- [ ] Test coverage includes critical flows: temperature display, updates, alerts, thresholds

#### Manual Verification:
- [ ] Tests run reliably without flakiness (3 consecutive passes)
- [ ] Alert toast appears in test mode instead of blocking dialog
- [ ] SSE connection established and monitored correctly
- [ ] HTMX operations complete before assertions run

---

## Phase 4: Integration & CI

### Overview
Enhance Make targets, configure failure-only tracing, and document the testing process for team adoption.

### Changes Required:

#### 1. Enhanced Makefile Targets
**File**: `Makefile`
**Changes**: Improve E2E testing commands and add Playwright installation

```makefile
# Around line 24, enhance help message
	@echo "  test-e2e     - Run Playwright end-to-end tests"
	@echo "  test-fast    - Run unit tests only (no E2E)"
	@echo "  test-full    - Run all tests including E2E"
	@echo "  playwright-install - Install Playwright browsers"

# Around line 162, enhance test-e2e target
# Install Playwright browsers and run E2E tests
playwright-install:
	@echo "Installing Playwright browsers..."
	playwright install chromium --with-deps

# Run unit tests only (fast)
test-fast:
	pytest tests/unit/ -v -m "not e2e"

# Run all tests including E2E
test-full: playwright-install
	pytest tests/ -v

# Enhanced E2E testing with proper setup
test-e2e: playwright-install
	@echo "Starting test server..."
	@make start-test
	@sleep 3
	@echo "Running E2E tests..."
	pytest tests/e2e/ -v -m e2e --headed || (make stop && exit 1)
	@echo "Stopping test server..."
	@make stop
```

**Integration Points**: Builds on existing Makefile structure and server management

#### 2. Playwright Configuration
**File**: `pytest.ini`
**Changes**: Add Playwright-specific configuration for failure handling

```ini
# Around line 11, add Playwright configuration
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
# Playwright configuration
addopts = --tracing=retain-on-failure --screenshot=only-on-failure --video=retain-on-failure
```

**Integration Points**: Enhances existing pytest configuration without breaking current setup

#### 3. CI/CD Integration Documentation
**File**: `tests/README.md`
**Changes**: Update testing guide with E2E testing procedures

```markdown
# Around line 24, add E2E testing section
### End-to-End Tests (E2E)

E2E tests use Playwright to test the full application in a real browser, including HTMX interactions, SSE feeds, and browser alerts.

```bash
# Install Playwright browsers (one-time setup)
make playwright-install

# Run all E2E tests
make test-e2e

# Run E2E tests with visible browser (for debugging)
pytest tests/e2e/ -v -m e2e --headed

# Run specific E2E test
pytest tests/e2e/test_temperature_monitoring_e2e.py::TestTemperatureMonitoringE2E::test_temperature_feed_displays_via_sse -v --headed
```

**E2E tests cover:**
- Temperature feed display via SSE
- Continuous temperature updates
- Browser alert triggering on threshold breach
- HTMX request/response cycles
- Complete user workflows with stable selectors

**Debugging E2E Tests:**
- Use `--headed` flag to see browser during test execution
- Check `test-results/` directory for screenshots/videos on failure
- Use `await page.pause()` in test code to pause execution for debugging
- Monitor browser console for SSE and HTMX debug messages
```

**Integration Points**: Extends existing testing documentation with E2E-specific guidance

#### 4. Failure Artifact Management
**File**: `.gitignore`
**Changes**: Add Playwright test artifacts to ignore list

```gitignore
# Around existing test patterns, add Playwright artifacts
test-results/
playwright-report/
playwright/.cache/
```

**Integration Points**: Prevents test artifacts from being committed while preserving for local debugging

### Success Criteria:

#### Automated Verification:
- [ ] Make targets work: `make test-fast`, `make test-full`, `make test-e2e` all execute successfully
- [ ] Playwright installation: `make playwright-install` completes without errors
- [ ] CI-ready commands: `pytest tests/e2e/ -v -m e2e` runs in headless mode
- [ ] Failure artifacts: Screenshots/videos generated only on test failure

#### Manual Verification:
- [ ] Team can run E2E tests locally with `make test-e2e`
- [ ] Debugging workflow documented and functional with `--headed` flag
- [ ] Test artifacts help diagnose failures (screenshots show actual issue)
- [ ] Documentation covers all E2E testing procedures

---

## Testing Strategy

### Unit Tests:
- **SSE Contract Test**: Verify `/temperature-stream` endpoint format and content without browser
- **Helper Functions**: Test HTMX readiness detection and SSE monitoring utilities
- **Alert System**: Test toast harness functionality in isolation

### Integration Tests:
- **Server Startup**: Verify test server starts correctly with `--test-mode`
- **Configuration**: Test enhanced test mode settings and query parameter handling
- **End-to-End Workflows**: Complete user journeys from page load to alert triggering

### Manual Testing Steps:
1. **Verify test mode enhancements**: Load `/?test=1&no_dialogs=1` and confirm toast behavior
2. **Check stable selectors**: Use browser dev tools to verify `data-testid` attributes exist
3. **Monitor SSE timing**: Confirm test mode uses 0.5s intervals vs 3s in production
4. **Test alert flow**: Set low threshold and verify toast appears instead of blocking dialog
5. **Validate HTMX readiness**: Confirm tests wait for HTMX operations before assertions

## Performance Considerations

- **Test execution time**: E2E tests will be slower than unit tests; use `test-fast` for development
- **Browser resource usage**: Playwright tests consume more memory; run selectively in CI
- **SSE connection overhead**: Test mode limits events to 5 to prevent resource leaks
- **Failure artifact size**: Screenshots/videos only on failure to minimize storage usage

## Migration Notes

**Backward Compatibility**: All existing functionality remains unchanged. New features are additive:
- Production mode behavior identical to current implementation
- Existing E2E tests continue to work with enhanced reliability
- Current alert system preserved; toast harness only active in test mode
- All new dependencies are dev/test only (not required for production)

## Risk Assessment

### Technical Risks:
- **Playwright flakiness**: Mitigated by HTMX readiness helpers and stable selectors
- **SSE timing issues**: Mitigated by deterministic test mode configuration
- **Browser compatibility**: Mitigated by using Chromium in tests (matches production usage patterns)

### Implementation Risks:
- **Breaking existing tests**: Mitigated by incremental approach and thorough testing of current functionality
- **Test maintenance overhead**: Mitigated by stable selectors and comprehensive documentation
- **CI/CD integration complexity**: Mitigated by building on existing Make target patterns

## References

- Original research: `design/research/2025-10-07-e2e-testing-htmx-sse-alerts.md`
- Current E2E implementation: `tests/e2e/test_dual_sensor_workflow.py`
- SSE implementation: `unified_routes.py:104`
- Alert system: `static/js/main.js:10`
- Test mode system: `device_utils.py:9`
- Makefile patterns: `Makefile:163`
- Pytest configuration: `pytest.ini:4`
