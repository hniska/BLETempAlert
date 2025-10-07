# End-to-End Testing Research: HTMX + SSE + Browser Alerts

**Date:** 2025-10-07
**Purpose:** Research how to test HTMX temperature feed (SSE) and alert popups end-to-end to prevent regressions

## Summary

For testing HTMX applications with SSE feeds and browser alerts, use **Playwright with pytest**. Key requirements:
1. Wait for HTMX to initialize and settle before assertions
2. Use browser evaluation to monitor SSE EventSource connections
3. Register dialog handlers for browser alerts
4. Use stable selectors (data-testid attributes)
5. Test in real browser context (headed mode during development)

## Recommended Testing Stack

**Primary:** Playwright + pytest-playwright
- Native Python support
- Excellent browser automation
- Built-in support for dialogs/alerts
- Can evaluate JavaScript and monitor browser state

**Alternative:** Cypress (JavaScript-based, but excellent HTMX support)

## Testing HTMX Applications

### Key Challenge: Race Conditions

HTMX interactions can happen before HTMX has installed all required callbacks. Must ensure HTMX is ready before proceeding with tests.

**Source:** [HTMX Discussion #2360](https://github.com/bigskysoftware/htmx/discussions/2360)

### Solution 1: Verify HTMX Initialization

```python
# Check that HTMX is loaded before tests
htmx = await page.evaluate("window.htmx")
assert htmx is not None
```

**Alternative:**
```python
await page.wait_for_function("() => window.htmx")
```

### Solution 2: Wait for HTMX to Settle

```python
async def htmx_ready(page):
    """Wait until HTMX has no pending requests or settling operations"""
    await page.wait_for_selector(
        '.htmx-request, .htmx-settling, .htmx-swapping, .htmx-added',
        state='detached',
        timeout=5000
    )
    # Alternative: check that count is 0
    # await expect(page.locator('.htmx-request, .htmx-settling, .htmx-swapping, .htmx-added')).to_have_count(0)
```

**HTMX CSS Classes to Monitor:**
- `.htmx-request` - Active request in progress
- `.htmx-settling` - Content being settled into DOM
- `.htmx-swapping` - Content being swapped
- `.htmx-added` - Newly added content

### Best Practices from Research

**Source:** [StudyRaid - HTMX E2E Testing](https://app.studyraid.com/en/read/14676/503490/setting-up-end-to-end-tests-for-htmx-interactions)

1. **Use stable selectors** - Add `data-testid` attributes for reliable element targeting
2. **Intercept network requests** - Verify HTMX is making expected server calls
3. **Test DOM updates** - Confirm content changes without page reloads
4. **Test complex workflows** - Lazy loading, real-time updates, form submissions

## Testing Server-Sent Events (SSE)

### Challenge: SSE is Asynchronous

SSE connections remain open and events stream continuously. Tests must:
1. Verify EventSource connection is established
2. Wait for specific events to arrive
3. Verify DOM updates in response to events

### Approach 1: Monitor EventSource Directly

```python
# Check if EventSource connection exists
event_source = await page.evaluate("""
    () => {
        // Check if there's an active EventSource
        return window.EventSource && document.querySelector('[sse-connect]') !== null;
    }
""")
assert event_source
```

### Approach 2: Monitor HTMX SSE Events

HTMX SSE extension fires custom events that can be monitored:

```python
# Listen for HTMX SSE connection event
await page.wait_for_event('console',
    lambda msg: 'htmx:sseOpen' in msg.text if msg.type == 'log' else False
)
```

### Approach 3: Wait for Expected Content

Most practical approach - wait for the DOM update that SSE should trigger:

```python
# Wait for temperature data to appear (triggered by SSE)
await page.wait_for_selector('[data-testid="temperature-reading"]', state='visible')
temperature = await page.locator('[data-testid="temperature-reading"]').text_content()
assert temperature  # Verify it's not empty
```

**Source:** [HTMX SSE Extension Docs](https://htmx.org/extensions/sse/)

### Testing SSE with Python Client

For integration tests (not full E2E), can use Python SSE client:

```python
from sseclient import SSEClient

def test_sse_endpoint():
    messages = []
    client = SSEClient('http://localhost:5001/temperature-feed')

    for event in client:
        messages.append(event.data)
        if len(messages) >= 3:  # Get 3 temperature readings
            break

    assert len(messages) == 3
    # Verify message format, etc.
```

**Source:** [sseclient PyPI](https://pypi.org/project/sseclient/)

## Testing Browser Alerts/Dialogs

### Key Concept: Dialog Event Handlers

Playwright auto-dismisses dialogs by default. To test alerts, must register a handler BEFORE triggering the action.

**IMPORTANT:** The dialog handler must handle the dialog, otherwise the action will stall (dialogs are modal and block page execution).

**Source:** [Playwright Dialogs Docs](https://playwright.dev/docs/dialogs)

### Example: Accept Alert and Verify Message

```python
def test_temperature_alert(page):
    # Storage for dialog message
    dialog_message = []

    # Register handler BEFORE triggering alert
    def handle_dialog(dialog):
        dialog_message.append(dialog.message)
        dialog.accept()

    page.on('dialog', handle_dialog)

    # Trigger action that should show alert
    # (e.g., temperature goes above threshold)

    # Wait a moment for alert to trigger
    page.wait_for_timeout(1000)

    # Verify alert was shown with expected message
    assert len(dialog_message) > 0
    assert "Temperature Alert" in dialog_message[0]
```

### Example: Verify Alert Shows on Threshold Breach

```python
async def test_alert_on_high_temperature(page):
    dialog_shown = []

    async def handle_dialog(dialog):
        dialog_shown.append({
            'type': dialog.type,  # 'alert', 'confirm', 'prompt'
            'message': dialog.message,
        })
        await dialog.accept()

    page.on('dialog', handle_dialog)

    # Navigate to app
    await page.goto('http://localhost:5001')

    # Wait for initial load
    await page.wait_for_function('() => window.htmx')

    # Simulate high temperature (might need to mock sensor data)
    # ... trigger condition ...

    # Verify alert appeared
    assert len(dialog_shown) > 0
    assert dialog_shown[0]['type'] == 'alert'
    assert 'high' in dialog_shown[0]['message'].lower()
```

**Source:** [Sling Academy - Playwright Alerts](https://www.slingacademy.com/article/handling-alerts-and-pop-ups-in-playwright-for-python/)

## Recommended Test Structure

### 1. Setup pytest-playwright

```bash
pip install pytest-playwright
playwright install  # Install browsers
```

### 2. Configure pytest

**pytest.ini:**
```ini
[pytest]
markers =
    e2e: end-to-end tests requiring browser (deselect with '-m "not e2e"')
    playwright: tests using playwright
```

### 3. Create Helper Utilities

**tests/e2e/helpers.py:**
```python
async def wait_for_htmx_ready(page):
    """Wait for HTMX to initialize and settle"""
    await page.wait_for_function('() => window.htmx')
    await page.wait_for_selector(
        '.htmx-request, .htmx-settling, .htmx-swapping, .htmx-added',
        state='detached',
        timeout=5000
    )

async def wait_for_sse_connection(page):
    """Wait for SSE connection to be established"""
    # Option 1: Check for HTMX SSE connection
    await page.wait_for_function("""
        () => {
            const element = document.querySelector('[sse-connect]');
            return element && element.sseEventSource;
        }
    """)

async def capture_next_dialog(page):
    """Capture the next dialog that appears"""
    dialog_info = {}

    async def handler(dialog):
        dialog_info['type'] = dialog.type
        dialog_info['message'] = dialog.message
        await dialog.accept()

    page.once('dialog', handler)
    return dialog_info
```

### 4. Example E2E Test Suite

**tests/e2e/test_temperature_monitoring.py:**
```python
import pytest
from playwright.async_api import async_playwright, expect
from .helpers import wait_for_htmx_ready, wait_for_sse_connection, capture_next_dialog

@pytest.mark.e2e
@pytest.mark.playwright
class TestTemperatureMonitoring:

    @pytest.fixture
    async def browser_page(self):
        """Setup browser and page for tests"""
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)  # headed for debugging
            page = await browser.new_page()
            yield page
            await browser.close()

    async def test_temperature_feed_displays(self, browser_page):
        """Test that SSE temperature feed displays readings"""
        page = browser_page

        # Navigate to app
        await page.goto('http://localhost:5001')

        # Wait for HTMX to be ready
        await wait_for_htmx_ready(page)

        # Wait for SSE connection
        await wait_for_sse_connection(page)

        # Wait for temperature reading to appear
        await page.wait_for_selector('[data-testid="temperature-reading"]', state='visible')

        # Verify reading has content
        temperature = await page.locator('[data-testid="temperature-reading"]').text_content()
        assert temperature
        assert '°C' in temperature or '°F' in temperature

    async def test_temperature_updates_continuously(self, browser_page):
        """Test that temperature readings update over time"""
        page = browser_page

        await page.goto('http://localhost:5001')
        await wait_for_htmx_ready(page)
        await wait_for_sse_connection(page)

        # Get first reading
        await page.wait_for_selector('[data-testid="temperature-reading"]')
        first_reading = await page.locator('[data-testid="temperature-reading"]').text_content()

        # Wait for update (SSE should send new data)
        await page.wait_for_timeout(3000)  # Wait 3 seconds for next reading

        # Get second reading
        second_reading = await page.locator('[data-testid="temperature-reading"]').text_content()

        # Readings should have updated (or at least be present)
        assert second_reading
        # Note: In test mode with simulated data, readings may change

    async def test_alert_shows_on_threshold_breach(self, browser_page):
        """Test that browser alert appears when temperature exceeds threshold"""
        page = browser_page
        dialog_captured = await capture_next_dialog(page)

        await page.goto('http://localhost:5001')
        await wait_for_htmx_ready(page)

        # Set a low threshold that will definitely be breached
        await page.fill('[data-testid="threshold-input"]', '0')
        await page.click('[data-testid="set-threshold-button"]')

        # Wait for alert (may take a few seconds for next reading)
        await page.wait_for_timeout(5000)

        # Verify alert was shown
        assert dialog_captured.get('type') == 'alert'
        assert 'temperature' in dialog_captured.get('message', '').lower()

    async def test_htmx_request_to_server(self, browser_page):
        """Test that HTMX makes expected requests to server"""
        page = browser_page

        # Setup request interception
        requests_made = []

        def log_request(request):
            requests_made.append(request.url)

        page.on('request', log_request)

        await page.goto('http://localhost:5001')
        await wait_for_htmx_ready(page)

        # Verify SSE endpoint was requested
        assert any('/temperature-feed' in url for url in requests_made)
```

**Source:** [Better Simple - Playwright pytest](https://www.better-simple.com/django/2025/09/17/playwright-pytest-that-brings-me-joy/)

### 5. Running Tests

```bash
# Run all E2E tests
pytest -m e2e

# Run with visible browser (for debugging)
pytest -m e2e --headed

# Run with Playwright debug mode
PWDEBUG=1 pytest -m e2e

# Run single test
pytest tests/e2e/test_temperature_monitoring.py::TestTemperatureMonitoring::test_temperature_feed_displays -v

# Pause execution for debugging
# Add to test: await page.pause()
```

## Testing Strategy Recommendations

### Test Pyramid (80/15/5 Rule)

**Source:** Multiple E2E testing best practices articles

- **80% Unit Tests** - Fast, isolated tests of individual functions
- **15% Integration Tests** - Test interactions between components
- **5% E2E Tests** - Full browser tests of critical user flows

### Critical E2E Test Cases for This App

1. **Temperature Feed Displays** - Verify SSE connection and data display
2. **Temperature Updates** - Verify readings update over time
3. **Alert Triggers** - Verify alert shows when threshold breached
4. **Threshold Configuration** - Verify user can set alert thresholds
5. **Multiple Sensors** - If applicable, test multiple sensor streams

### Preventing Regressions

1. **Add data-testid attributes** to key UI elements for stable selectors
2. **Run E2E tests in CI/CD** before merging changes
3. **Test critical paths** after any HTMX, SSE, or alert-related changes
4. **Use headed mode during development** to visually verify behavior
5. **Keep tests simple** - One assertion per test when possible

## Additional Resources

- [Playwright Python Docs](https://playwright.dev/python/docs/intro)
- [pytest-playwright Plugin](https://pypi.org/project/pytest-playwright/)
- [HTMX Documentation](https://htmx.org/docs/)
- [HTMX SSE Extension](https://htmx.org/extensions/sse/)
- [HTMX Testing Discussion](https://github.com/bigskysoftware/htmx/discussions/2360)
- [Playwright Dialogs](https://playwright.dev/docs/dialogs)
- [Better Simple Playwright Techniques](https://www.better-simple.com/django/2025/09/17/playwright-pytest-that-brings-me-joy/)

## Implementation Next Steps

1. Install playwright: `pip install pytest-playwright && playwright install`
2. Add `data-testid` attributes to key elements in templates
3. Create `tests/e2e/` directory with `helpers.py` and test files
4. Configure pytest markers for E2E tests
5. Write tests for critical flows (temperature feed, alerts)
6. Add E2E tests to CI/CD pipeline
7. Document testing process in project README

## Notes

- Playwright is preferred over Cypress for Python projects (native language support)
- SSE testing can be tricky - focus on verifying DOM updates rather than EventSource internals
- Browser alerts are modal and will block execution - must handle them in tests
- Use headed mode during development for easier debugging
- Keep E2E tests focused on critical user flows to maintain fast test suite
