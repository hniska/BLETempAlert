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
from .helpers import wait_for_htmx_ready, wait_for_sse_connection, capture_next_dialog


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
        page.goto(f'{test_server}?test=1&no_dialogs=1')
        # Scan and connect
        page.click('button:has-text("Scan for Devices")')
        wait_for_htmx_settle(page)
        page.click('button:has-text("Connect")')
        wait_for_htmx_settle(page)
        # Set a target temperature close to starting temp (~20°C) to trigger alert
        page.fill('input[name="target_temp"]', '21.5')
        page.click('button:has-text("Set Target")')
        wait_for_htmx_settle(page)
        # Enable notifications so alerts will be triggered
        page.check('input[name="notifications_enabled"]')
        wait_for_htmx_settle(page)
        # Start monitoring
        page.click('button:has-text("Start Monitoring")')
        wait_for_htmx_settle(page)
        # Alert toast shown by static/js/main.js when window.TEST.noBlockingDialogs is true
        page.wait_for_selector('[data-testid="alert-toast"][data-visible="1"]', timeout=10000)
        toast_text = page.locator('[data-testid="alert-toast"]').text_content()
        assert toast_text is not None and len(toast_text) > 0

    def test_htmx_requests_to_server(self, page, test_server):
        requests_made = []
        page.on('request', lambda req: requests_made.append(req.url))
        page.goto(f'{test_server}?test=1')
        # Wait briefly to allow connections
        page.wait_for_timeout(500)
        assert any('/temperature-stream' in url for url in requests_made)
        assert any('localhost:5001' in url for url in requests_made)


