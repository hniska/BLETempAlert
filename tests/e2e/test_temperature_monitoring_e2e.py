"""
ABOUTME: Comprehensive E2E tests for HTMX, SSE, and Alerts behaviors.
ABOUTME: Validates sensor grid rendering, continuous updates, and alert surfacing.
"""
import pytest
import subprocess
import time
import os
import requests
from playwright.async_api import async_playwright
from playwright.sync_api import expect
from .helpers import wait_for_htmx_ready, wait_for_sse_connection, capture_next_dialog


FAKE_EVENTSOURCE_SCRIPT = """
(function(){
    console.log('[TEST] Init script is running!');
    class FakeEventSource {
        constructor(url) {
            this.url = url;
            this.onmessage = null;
            this.onerror = null;
            this._open = true;
            this.readyState = 1;  // OPEN state
            // Automatically call onopen if set
            setTimeout(() => {
                if (this.onopen) {
                    this.onopen({ type: 'open' });
                }
            }, 0);
        }

        _emit(eventType, data) {
            console.log('[TEST] Emitting SSE event:', eventType, data);

            // Wait for HTMX to be ready, then simulate HTMX SSE extension behavior
            const emitWhenReady = () => {
                if (typeof htmx === 'undefined') {
                    console.log('[TEST] HTMX not ready, retrying...');
                    setTimeout(emitWhenReady, 50);
                    return;
                }

                console.log('[TEST] HTMX ready, dispatching events');

                if (eventType === 'message') {
                    // For temperature updates, HTMX does an hx-swap on the element
                    const tempDisplay = document.querySelector('#temperature-display');
                    if (tempDisplay) {
                        console.log('[TEST] Swapping content in temperature-display');
                        // Simulate HTMX swap behavior
                        tempDisplay.innerHTML = data;
                    }
                } else if (eventType === 'ui-alert') {
                    // Dispatch on alert-receiver element for HTMX swap
                    const alertReceiver = document.querySelector('#alert-receiver');
                    if (alertReceiver) {
                        console.log('[TEST] Dispatching ui-alert event on alert-receiver');
                        alertReceiver.dispatchEvent(new CustomEvent('htmx:sseMessage', {
                            detail: { type: eventType, data: data },
                            bubbles: true,
                            cancelable: true
                        }));
                    } else {
                        console.error('[TEST] alert-receiver element not found!');
                    }
                }
            };

            emitWhenReady();

            // Also call onmessage for compatibility
            if (this.onmessage) {
                this.onmessage({
                    type: eventType,
                    data: data
                });
            }
        }

        close() {
            this._open = false;
            this.readyState = 2;  // CLOSED state
        }
    }

    // Expose fake for test control
    window.__fakeES = new FakeEventSource('test://sse');

    // Intercept EventSource constructor
    const RealES = window.EventSource;
    window.EventSource = function(url) {
        console.log('[TEST] EventSource constructor called with URL:', url);
        if (url.includes('/temperature-stream')) {
            console.log('[TEST] Intercepted EventSource, returning fake');
            return window.__fakeES;
        }
        console.log('[TEST] Creating real EventSource for:', url);
        return new RealES(url);
    };

    console.log('[TEST] Fake EventSource installed');
})();
"""


pytestmark = pytest.mark.e2e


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


@pytest.fixture(scope="module")
def test_server():
    """Start the test server and clean up after tests."""
    # Start server in background
    process = subprocess.Popen(
        ["make", "start-test"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        preexec_fn=os.setsid
    )

    # Wait for server to be ready
    time.sleep(5)

    # Verify server is running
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
    time.sleep(2)


@pytest.mark.playwright
class TestTemperatureMonitoringE2E:

    def test_temperature_feed_displays_via_sse(self, page, test_server):
        page.goto(f'{test_server}?test=1')
        # Wait for HTMX load and SSE connection implicitly by waiting for display
        # Single sensor mode updates into #temperature-display via SSE
        page.wait_for_selector('#temperature-display', state='visible')
        content = page.locator('#temperature-display').text_content()
        assert content is not None and content.strip() != ''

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

    def test_alert_shows_on_threshold_breach(self, page, test_server):
        """Test alert with controlled SSE events via Fake EventSource"""
        
        # Install fake EventSource BEFORE page loads
        page.add_init_script(FAKE_EVENTSOURCE_SCRIPT)
        
        page.goto(f'{test_server}?test=1&no_dialogs=1')
        
        # Wait for page to fully load (HTMX, main.js, event listeners)
        page.wait_for_load_state('networkidle')
        page.wait_for_timeout(500)  # Extra time for HTMX SSE extension and main.js to initialize
        
        # Verify fake EventSource is installed
        fake_installed = page.evaluate('() => window.__fakeES !== undefined')
        assert fake_installed, "Fake EventSource was not installed"
        
        # Verify test mode is enabled
        test_mode = page.evaluate('() => window.TEST')
        assert test_mode and test_mode.get('noBlockingDialogs'), "Test mode with noBlockingDialogs not enabled"
        
        # Verify alert-receiver element exists
        alert_receiver_exists = page.evaluate('() => document.querySelector("#alert-receiver") !== null')
        assert alert_receiver_exists, "alert-receiver element not found"
        
        # Inject ui-alert event via fake EventSource to trigger full flow
        # This simulates the backend sending a ui-alert SSE event
        page.evaluate("""
            console.log('[TEST] Emitting ui-alert via fake EventSource');
            window.__fakeES._emit('ui-alert', JSON.stringify({
                audioId: 'temp-warning',
                message: 'Approaching target temperature! Current: 21.8°C'
            }));
        """)
        
        # Wait briefly for HTMX to process the event and trigger playAlert -> showTestToast
        page.wait_for_timeout(500)
        
        # Use web-first assertions with auto-retry
        toast = page.locator('[data-testid="alert-toast"]')
        expect(toast).to_be_visible(timeout=3000)
        expect(toast).to_have_attribute('data-visible', '1')
        expect(toast).to_contain_text('Approaching')

    def test_htmx_requests_to_server(self, page, test_server):
        requests_made = []
        page.on('request', lambda req: requests_made.append(req.url))
        page.goto(f'{test_server}?test=1')
        # Wait briefly to allow connections
        page.wait_for_timeout(500)
        assert any('/temperature-stream' in url for url in requests_made)
        assert any('localhost:5001' in url for url in requests_made)


