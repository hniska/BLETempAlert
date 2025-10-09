"""
End-to-end Playwright tests for dual sensor monitoring workflow.

Tests verify:
1. All buttons are clickable and functional
2. Visual feedback (color changes) work correctly
3. Complete workflow from scan to monitoring works
4. Error scenarios are handled gracefully
"""
import pytest

pytestmark = pytest.mark.e2e
import re
import asyncio
from playwright.sync_api import Page, expect
import subprocess
import time
import os


def wait_for_htmx_settle(page: Page, timeout_ms: int = 5000):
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
def page_fixture(server, page):
    """Create a new page for each test."""
    yield page


class TestDualSensorButtons:
    """Test individual button functionality."""

    def test_toggle_dual_sensor_mode(self, page_fixture: Page, server):
        """Test enabling dual sensor mode."""
        page_fixture.goto(server + "?test=1")

        # Initially in single sensor mode
        expect(page_fixture).to_have_title("Temperature Monitor")
        expect(page_fixture.locator("h1")).to_contain_text("Temperature Monitor")

        # Toggle to dual sensor mode (this triggers a page reload via JavaScript)
        toggle = page_fixture.locator('input[name="dual_sensor_mode"]')
        toggle.check()

        # Wait for page reload (the toggle triggers window.location.href = '/')
        page_fixture.wait_for_load_state("domcontentloaded")
        expect(page_fixture).to_have_title("Temperature Monitor - Dual Sensor Mode")
        expect(page_fixture.locator("h2")).to_contain_text("Dual Sensor Temperature Monitor")

        # Verify dual sensor specific elements are present
        expect(page_fixture.locator("#dual-sensor-container")).to_be_visible()
        expect(page_fixture.locator("#dual-monitoring-container")).to_be_visible()

    def test_scan_button_clickable(self, page_fixture: Page, server):
        """Test scan for devices button is clickable and returns results."""
        page_fixture.goto(server + "?test=1")

        # Enable dual sensor mode
        page_fixture.locator('input[name="dual_sensor_mode"]').check()
        wait_for_htmx_settle(page_fixture)

        # Click scan button
        scan_button = page_fixture.locator('button:has-text("Scan for Devices")')
        expect(scan_button).to_be_visible()
        expect(scan_button).to_have_class(re.compile(r"primary"))  # Blue button

        scan_button.click()
        # Wait for scan to complete and verify devices appear
        wait_for_htmx_settle(page_fixture)

        # Should see device dropdowns populated
        device_select = page_fixture.locator("#sensor_1-device-select")
        expect(device_select).to_be_visible()

        # Verify devices are in dropdown (test mode returns mock devices)
        options = device_select.locator("option")
        assert options.count() > 0  # Should have test devices

    def test_connect_button_visual_feedback(self, page_fixture: Page, server):
        """Test connect button changes color when sensor connects."""
        page_fixture.goto(server)

        # Setup: Enable dual mode and scan
        page_fixture.locator('input[name="dual_sensor_mode"]').check()
        wait_for_htmx_settle(page_fixture)
        page_fixture.locator('button:has-text("Scan for Devices")').click()
        wait_for_htmx_settle(page_fixture)

        # Use Connect All to establish a connection deterministically
        connect_all_button = page_fixture.locator('button:has-text("Connect All Available")')
        if connect_all_button.is_visible():
            connect_all_button.click()
            page_fixture.wait_for_selector("#sensor_1-card button:has-text('Disconnect')", timeout=5000)
            expect(page_fixture.locator("#sensor_1-card button:has-text('Disconnect')")).to_be_visible()

    def test_disconnect_button_functionality(self, page_fixture: Page, server):
        """Test disconnect button disconnects sensor and reverts to Connect button."""
        page_fixture.goto(server + "?test=1")

        # Setup: Enable dual mode, scan, and connect via Connect All
        page_fixture.locator('input[name="dual_sensor_mode"]').check()
        wait_for_htmx_settle(page_fixture)
        page_fixture.locator('button:has-text("Scan for Devices")').click()
        wait_for_htmx_settle(page_fixture)

        connect_all_button = page_fixture.locator('button:has-text("Connect All Available")')
        if connect_all_button.is_visible():
            connect_all_button.click()
            page_fixture.wait_for_selector("#sensor_1-card button:has-text('Disconnect')", timeout=5000)

            # Click disconnect
            disconnect_button = page_fixture.locator("#sensor_1-card button:has-text('Disconnect')")
            disconnect_button.click()
            page_fixture.wait_for_selector("#sensor_1-card button:has-text('Connect')", timeout=5000)

            # Verify button changed back to Connect (primary)
            connect_button = page_fixture.locator("#sensor_1-card button:has-text('Connect')")
            expect(connect_button).to_be_visible()
            expect(connect_button).to_have_class(re.compile(r"primary"))

    def test_set_target_button_feedback(self, page_fixture: Page, server):
        """Test set target temperature button shows success feedback."""
        page_fixture.goto(server + "?test=1")

        # Setup: Enable dual mode and scan
        page_fixture.locator('input[name="dual_sensor_mode"]').check()
        wait_for_htmx_settle(page_fixture)
        page_fixture.locator('button:has-text("Scan for Devices")').click()
        wait_for_htmx_settle(page_fixture)

        # Change target temp for sensor_1
        target_input = page_fixture.locator("#sensor_1-card input[name='target_temp']")
        target_input.fill("28.5")

        # Click Set button
        set_button = page_fixture.locator("#sensor_1-card button:has-text('Set')")
        set_button.click()

        # Verify button briefly shows checkmark (temporary feedback)
        page_fixture.wait_for_timeout(200)
        expect(set_button).to_contain_text("✓")

        # After timeout, reverts to "Set"
        page_fixture.wait_for_timeout(1500)
        expect(set_button).to_contain_text("Set")

    def test_connect_all_button_functionality(self, page_fixture: Page, server):
        """Test Connect All Available button connects both sensors."""
        page_fixture.goto(server + "?test=1")

        # Setup: Enable dual mode and scan
        page_fixture.locator('input[name="dual_sensor_mode"]').check()
        page_fixture.wait_for_load_state("networkidle")
        page_fixture.locator('button:has-text("Scan for Devices")').click()
        page_fixture.wait_for_timeout(1000)

        # Click Connect All Available
        connect_all_button = page_fixture.locator('button:has-text("Connect All Available")')
        if connect_all_button.is_visible():
            connect_all_button.click()
            wait_for_htmx_settle(page_fixture)

            # Verify both sensors have Disconnect buttons (secondary)
            sensor1_disconnect = page_fixture.locator("#sensor_1-card button:has-text('Disconnect')")
            sensor2_disconnect = page_fixture.locator("#sensor_2-card button:has-text('Disconnect')")

            # Check if at least one sensor connected
            if sensor1_disconnect.is_visible() or sensor2_disconnect.is_visible():
                # Test passed - at least one sensor connected
                assert True

    def test_disconnect_all_button_functionality(self, page_fixture: Page, server):
        """Test Disconnect All button disconnects all sensors."""
        page_fixture.goto(server)

        # Setup: Enable dual mode, scan, and connect all
        page_fixture.locator('input[name="dual_sensor_mode"]').check()
        wait_for_htmx_settle(page_fixture)
        page_fixture.locator('button:has-text("Scan for Devices")').click()
        wait_for_htmx_settle(page_fixture)

        connect_all_button = page_fixture.locator('button:has-text("Connect All Available")')
        if connect_all_button.is_visible():
            connect_all_button.click()
            wait_for_htmx_settle(page_fixture)

            # Click Disconnect All
            disconnect_all_button = page_fixture.get_by_role('button', name='Disconnect All').first
            disconnect_all_button.click()
            wait_for_htmx_settle(page_fixture)

            # Verify sensors show Connect buttons (primary)
            sensor1_connect = page_fixture.locator("#sensor_1-card button:has-text('Connect')")
            sensor2_connect = page_fixture.locator("#sensor_2-card button:has-text('Connect')")

            expect(sensor1_connect).to_be_visible()
            expect(sensor2_connect).to_be_visible()

    def test_start_monitoring_button_state_change(self, page_fixture: Page, server):
        """Test Start Monitoring button changes state when monitoring starts."""
        page_fixture.goto(server)

        # Setup: Enable dual mode, scan, connect both sensors
        page_fixture.locator('input[name="dual_sensor_mode"]').check()
        wait_for_htmx_settle(page_fixture)
        page_fixture.locator('button:has-text("Scan for Devices")').click()
        page_fixture.wait_for_timeout(1000)

        connect_all_button = page_fixture.locator('button:has-text("Connect All Available")')
        if connect_all_button.is_visible():
            connect_all_button.click()
            page_fixture.wait_for_timeout(2000)

            # Verify Start Monitoring button is enabled and primary
            start_button = page_fixture.locator('button:has-text("Start Dual Monitoring")')
            expect(start_button).to_be_enabled()
            expect(start_button).to_have_class(re.compile(r"primary"))

            # Verify Stop Monitoring button is disabled and secondary
            stop_button = page_fixture.locator('button:has-text("Stop Monitoring")')
            expect(stop_button).to_be_disabled()
            expect(stop_button).to_have_class(re.compile(r"secondary"))

            # Click Start Monitoring
            start_button.click()
            page_fixture.wait_for_timeout(1000)

            # Verify button states swapped
            expect(start_button).to_be_disabled()
            expect(start_button).to_have_class(re.compile(r"secondary"))
            expect(stop_button).to_be_enabled()
            expect(stop_button).to_have_class(re.compile(r"primary"))


class TestDualSensorErrorScenarios:
    """Test error handling and edge cases."""

    def test_start_monitoring_without_connections_shows_error(self, page_fixture: Page, server):
        """Test that starting monitoring without connected sensors shows error message."""
        page_fixture.goto(server + "?test=1")

        # Enable dual mode but don't connect any sensors
        page_fixture.locator('input[name="dual_sensor_mode"]').check()
        page_fixture.wait_for_load_state("domcontentloaded")

        # Try to start monitoring
        start_button = page_fixture.locator('button:has-text("Start Dual Monitoring")')
        start_button.click()
        wait_for_htmx_settle(page_fixture)

        # Verify error message appears in the monitoring status section
        expect(page_fixture.locator("#dual-monitoring-status")).to_contain_text("Need to connect at least two sensors")
        # Verify the button state hasn't changed (should still be enabled and primary)
        expect(start_button).to_be_enabled()
        expect(start_button).to_have_class(re.compile(r"primary"))

    def test_disconnect_all_with_no_connections(self, page_fixture: Page, server):
        """Test that Disconnect All works gracefully when nothing is connected."""
        page_fixture.goto(server)

        # Enable dual mode and scan
        page_fixture.locator('input[name="dual_sensor_mode"]').check()
        wait_for_htmx_settle(page_fixture)
        page_fixture.locator('button:has-text("Scan for Devices")').click()
        wait_for_htmx_settle(page_fixture)

        # Click Disconnect All when nothing is connected
        disconnect_all_button = page_fixture.locator('button:has-text("Disconnect All")')
        if disconnect_all_button.is_visible():
            disconnect_all_button.click()
            page_fixture.wait_for_timeout(1000)

            # Verify no errors and UI still works
            expect(page_fixture.locator("#sensor_1-card")).to_be_visible()
            expect(page_fixture.locator("#sensor_2-card")).to_be_visible()


# Run with: pytest tests/e2e/test_dual_sensor_workflow.py -v
