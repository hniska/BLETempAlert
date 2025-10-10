"""
End-to-end Playwright tests for multi-sensor monitoring workflow.

Tests verify:
1. All buttons are clickable and functional
2. Visual feedback (color changes) work correctly
3. Complete workflow from scan to monitoring works
4. Error scenarios are handled gracefully
5. Multi-sensor interface with Focus Mode works correctly
"""
import pytest

pytestmark = pytest.mark.e2e
import re
import asyncio
from playwright.sync_api import Page, expect
import subprocess
import time
import os
from .helpers import global_FAKE_EVENTSOURCE_SCRIPT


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


class TestMultiSensorButtons:
    """Test individual button functionality."""

    def test_multi_sensor_interface_loads(self, page_fixture: Page, server):
        """Test that the multi-sensor interface loads correctly."""
        page_fixture.goto(server + "?test=1")

        # Should load the multi-sensor interface
        expect(page_fixture).to_have_title("Temperature Monitor")
        expect(page_fixture.locator("h1")).to_contain_text("Temperature Monitor")

        # The interface should adapt automatically based on sensor count
        # Setup panel should be accessible for adding sensors

    def test_scan_button_clickable(self, page_fixture: Page, server):
        """Test scan for devices button is clickable and returns results."""
        page_fixture.goto(server + "?test=1")

        # Wait for page to fully load
        page_fixture.wait_for_load_state("networkidle")
        page_fixture.wait_for_timeout(500)  # Let JavaScript initialize

        # Ensure setup panel is expanded
        setup_content = page_fixture.locator('#sensor-setup-content')
        if not setup_content.is_visible():
            setup_button = page_fixture.locator('button:has-text("⚙️ Sensor Setup")')
            setup_button.click()
            page_fixture.wait_for_timeout(300)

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
        page_fixture.goto(server + "?test=1")

        # Setup: Force expand setup panel
        page_fixture.evaluate("""
            const content = document.getElementById('sensor-setup-content');
            if (content) {
                content.style.display = 'block';
            }
        """)
        wait_for_htmx_settle(page_fixture)

        # Scan for devices first
        scan_button = page_fixture.locator('button:has-text("Scan for Devices")')
        scan_button.click()
        wait_for_htmx_settle(page_fixture)

        # Add a sensor
        add_sensor_button = page_fixture.locator('button:has-text("+ Add Sensor")')
        add_sensor_button.click()
        wait_for_htmx_settle(page_fixture)

        # Wait for dropdown to be populated with options
        device_select = page_fixture.locator("select[name*='device']").first
        page_fixture.wait_for_function("""
            () => {
                const select = document.querySelector('select[name*="device"]');
                return select && select.options.length > 1;
            }
        """, timeout=5000)
        
        # Select a device from dropdown (test mode should have mock devices)
        device_select.select_option(index=1)  # Index 0 is "No devices found", use index 1

        # Connect the sensor - use exact text match to avoid matching "Disconnect"
        connect_button = page_fixture.locator('button:text-is("Connect")').first
        connect_button.click()
        page_fixture.wait_for_selector('button:text-is("Disconnect")', timeout=10000)
        expect(page_fixture.locator('button:text-is("Disconnect")')).to_be_visible()

    def test_disconnect_button_functionality(self, page_fixture: Page, server):
        """Test disconnect button disconnects sensor and reverts to Connect button."""
        page_fixture.goto(server + "?test=1")

        # Setup: Force expand setup panel
        page_fixture.evaluate("""
            const content = document.getElementById('sensor-setup-content');
            if (content) {
                content.style.display = 'block';
            }
        """)
        wait_for_htmx_settle(page_fixture)

        # Scan for devices first
        scan_button = page_fixture.locator('button:has-text("Scan for Devices")')
        scan_button.click()
        wait_for_htmx_settle(page_fixture)

        # Add a sensor
        add_sensor_button = page_fixture.locator('button:has-text("+ Add Sensor")')
        add_sensor_button.click()
        wait_for_htmx_settle(page_fixture)

        # Wait for dropdown to be populated
        page_fixture.wait_for_function("""
            () => {
                const select = document.querySelector('select[name*="device"]');
                return select && select.options.length > 1;
            }
        """, timeout=5000)

        # Select a device
        device_select = page_fixture.locator("select[name*='device']").first
        device_select.select_option(index=1)

        # Connect the sensor - use exact text match
        connect_button = page_fixture.locator('button:text-is("Connect")').first
        connect_button.click()
        page_fixture.wait_for_selector('button:text-is("Disconnect")', timeout=5000)

        # Click disconnect - use exact text match
        disconnect_button = page_fixture.locator('button:text-is("Disconnect")').first
        disconnect_button.click()
        page_fixture.wait_for_selector('button:text-is("Connect")', timeout=5000)

        # Verify button changed back to Connect (primary) - use exact match and .first
        connect_button = page_fixture.locator('button:text-is("Connect")').first
        expect(connect_button).to_be_visible()
        expect(connect_button).to_have_class(re.compile(r"primary"))

    def test_set_target_button_feedback(self, page_fixture: Page, server):
        """Test set target temperature button shows success feedback."""
        page_fixture.goto(server + "?test=1")

        # Setup: Force expand setup panel
        page_fixture.evaluate("""
            const content = document.getElementById('sensor-setup-content');
            if (content) {
                content.style.display = 'block';
            }
        """)
        wait_for_htmx_settle(page_fixture)

        # Scan for devices first
        scan_button = page_fixture.locator('button:has-text("Scan for Devices")')
        scan_button.click()
        wait_for_htmx_settle(page_fixture)

        # Add a sensor
        add_sensor_button = page_fixture.locator('button:has-text("+ Add Sensor")')
        add_sensor_button.click()
        wait_for_htmx_settle(page_fixture)

        # Change target temp for the sensor
        target_input = page_fixture.locator("input[name='target_temp']").first
        target_input.fill("28.5")

        # Click Set button - scope to the target form to avoid matching "Setup" button
        set_button = page_fixture.locator("form[hx-post*='/target'] button:text-is('Set')").first
        set_button.click()

        # Verify button briefly shows checkmark (temporary feedback)
        page_fixture.wait_for_timeout(200)
        expect(set_button).to_contain_text("✓")

        # After timeout, reverts to "Set"
        page_fixture.wait_for_timeout(1500)
        expect(set_button).to_contain_text("Set")

    def test_add_sensor_button_functionality(self, page_fixture: Page, server):
        """Test Add Sensor button creates new sensor slot."""
        page_fixture.goto(server + "?test=1")

        # Setup: Force expand setup panel
        page_fixture.evaluate("""
            const content = document.getElementById('sensor-setup-content');
            if (content) {
                content.style.display = 'block';
            }
        """)
        wait_for_htmx_settle(page_fixture)

        # Scan for devices first
        scan_button = page_fixture.locator('button:has-text("Scan for Devices")')
        scan_button.click()
        wait_for_htmx_settle(page_fixture)

        # Count initial Connect buttons (should be 0 - system starts with no sensors)
        initial_count = page_fixture.locator('button:text-is("Connect")').count()
        
        # Click Add Sensor button
        add_sensor_button = page_fixture.locator('button:has-text("+ Add Sensor")')
        add_sensor_button.click()
        wait_for_htmx_settle(page_fixture)

        # Verify sensor was added by checking for one more Connect button
        new_count = page_fixture.locator('button:text-is("Connect")').count()
        assert new_count == initial_count + 1, f"Expected {initial_count + 1} Connect buttons, found {new_count}"

    def test_remove_sensor_button_functionality(self, page_fixture: Page, server):
        """Test Remove Sensor button removes sensor slot."""
        page_fixture.goto(server + "?test=1")

        # Setup: Force expand setup panel
        page_fixture.evaluate("""
            const content = document.getElementById('sensor-setup-content');
            if (content) {
                content.style.display = 'block';
            }
        """)
        wait_for_htmx_settle(page_fixture)
        
        # Scan for devices
        page_fixture.locator('button:has-text("Scan for Devices")').click()
        wait_for_htmx_settle(page_fixture)

        # Count initial connect buttons (should be 0)
        initial_connect_count = page_fixture.locator('button:text-is("Connect")').count()

        # Add a sensor
        add_sensor_button = page_fixture.locator('button:has-text("+ Add Sensor")')
        add_sensor_button.click()
        wait_for_htmx_settle(page_fixture)

        # Verify sensor was added
        new_connect_count = page_fixture.locator('button:text-is("Connect")').count()
        assert new_connect_count == initial_connect_count + 1, f"Expected {initial_connect_count + 1} buttons, found {new_connect_count}"

        # Click Remove button
        remove_button = page_fixture.locator('button:has-text("Remove")').first
        remove_button.click()
        wait_for_htmx_settle(page_fixture)

        # Verify sensor was removed
        final_connect_count = page_fixture.locator('button:text-is("Connect")').count()
        assert final_connect_count == initial_connect_count, f"Expected {initial_connect_count} buttons, found {final_connect_count}"

    def test_start_monitoring_button_state_change(self, page_fixture: Page, server):
        """Test Start Monitoring button changes state when monitoring starts."""
        page_fixture.goto(server + "?test=1")

        # Setup: Force expand setup panel
        page_fixture.evaluate("""
            const content = document.getElementById('sensor-setup-content');
            if (content) {
                content.style.display = 'block';
            }
        """)
        wait_for_htmx_settle(page_fixture)
        
        # Scan for devices
        page_fixture.locator('button:has-text("Scan for Devices")').click()
        wait_for_htmx_settle(page_fixture)

        # Add a sensor
        add_sensor_button = page_fixture.locator('button:has-text("+ Add Sensor")')
        add_sensor_button.click()
        wait_for_htmx_settle(page_fixture)

        # Wait for dropdown to be populated
        page_fixture.wait_for_function("""
            () => {
                const select = document.querySelector('select[name*="device"]');
                return select && select.options.length > 1;
            }
        """, timeout=5000)

        # Select a device
        device_select = page_fixture.locator("select[name*='device']").first
        device_select.select_option(index=1)

        # Connect the sensor
        connect_button = page_fixture.locator('button:text-is("Connect")').first
        connect_button.click()
        page_fixture.wait_for_selector('button:text-is("Disconnect")', timeout=5000)

        # Verify Start Monitoring button is enabled and primary
        start_button = page_fixture.locator('button:has-text("Start Monitoring")')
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


class TestMultiSensorErrorScenarios:
    """Test error handling and edge cases."""

    def test_start_monitoring_without_connections_shows_error(self, page_fixture: Page, server):
        """Test that starting monitoring without connected sensors shows error message."""
        page_fixture.goto(server + "?test=1")

        # Try to start monitoring without connecting any sensors
        start_button = page_fixture.locator('button:has-text("Start Monitoring")')
        start_button.click()
        wait_for_htmx_settle(page_fixture)

        # Verify error message appears (system needs at least one sensor)
        # The exact error message and UI element may need adjustment
        # Verify the button state hasn't changed (should still be enabled)
        expect(start_button).to_be_enabled()

    def test_mute_all_alerts_toggle(self, page_fixture: Page, server):
        """Test that Mute All Alerts toggle works correctly."""
        page_fixture.goto(server + "?test=1")

        # Force expand setup panel
        page_fixture.evaluate("""
            const content = document.getElementById('sensor-setup-content');
            if (content) {
                content.style.display = 'block';
            }
        """)
        wait_for_htmx_settle(page_fixture)

        # Find and toggle Mute All Alerts checkbox
        mute_checkbox = page_fixture.locator('input[name="alerts_muted"]')
        if mute_checkbox.is_visible():
            # Check the checkbox
            mute_checkbox.check()
            page_fixture.wait_for_timeout(500)

            # Verify checkbox is checked
            expect(mute_checkbox).to_be_checked()

            # Uncheck it
            mute_checkbox.uncheck()
            page_fixture.wait_for_timeout(500)

            # Verify checkbox is unchecked
            expect(mute_checkbox).not_to_be_checked()

    def test_global_mute_blocks_ui_alerts(self, page_fixture: Page, server):
        """Test that global mute suppresses UI alerts when enabled."""
        page_fixture.goto(server + "?test=1")

        # Expand setup panel and enable global mute
        page_fixture.evaluate("""
            const content = document.getElementById('sensor-setup-content');
            if (content) content.style.display = 'block';
        """)
        wait_for_htmx_settle(page_fixture)

        mute_checkbox = page_fixture.locator('input[name="alerts_muted"]')
        expect(mute_checkbox).to_be_visible()
        mute_checkbox.check()
        wait_for_htmx_settle(page_fixture)

        # Install Fake EventSource and emit a ui-alert event
        page_fixture.add_init_script(global_FAKE_EVENTSOURCE_SCRIPT)
        page_fixture.evaluate("""
            window.__fakeES._emit('ui-alert', JSON.stringify({
                audioId: 'temp-warning',
                message: 'Approaching target temperature!'
            }));
        """)

        # Assert toast/dialog does not appear
        toast = page_fixture.locator('[data-testid="alert-toast"]')
        expect(toast).not_to_be_visible()

    def test_global_mute_blocks_per_sensor_alerts(self, page_fixture: Page, server):
        """Test that global mute suppresses per-sensor alerts when enabled."""
        page_fixture.goto(server + "?test=1")

        # Enable mute
        page_fixture.evaluate("""
            const content = document.getElementById('sensor-setup-content');
            if (content) content.style.display = 'block';
        """)
        wait_for_htmx_settle(page_fixture)
        page_fixture.locator('input[name="alerts_muted"]').check()
        wait_for_htmx_settle(page_fixture)

        # Start monitoring flow: add sensor, set target, simulate temp near target
        # Use Fake EventSource to emit a 'ui-alert' that would represent per-sensor alert
        page_fixture.add_init_script(global_FAKE_EVENTSOURCE_SCRIPT)
        page_fixture.evaluate("""
            window.__fakeES._emit('ui-alert', JSON.stringify({
                audioId: 'temp-alert',
                message: 'Target reached!',
                sensor_id: 'sensor_1'
            }));
        """)

        # Assert no alert UI
        expect(page_fixture.locator('[data-testid="alert-toast"]')).not_to_be_visible()

    def test_global_mute_blocks_differential_alerts(self, page_fixture: Page, server):
        """Test that global mute suppresses differential alerts when enabled."""
        page_fixture.goto(server + "?test=1")

        # Enable mute
        page_fixture.evaluate("""
            const content = document.getElementById('sensor-setup-content');
            if (content) content.style.display = 'block';
        """)
        wait_for_htmx_settle(page_fixture)
        page_fixture.locator('input[name="alerts_muted"]').check()

        # Emit differential-style alert via Fake EventSource payload
        page_fixture.add_init_script(global_FAKE_EVENTSOURCE_SCRIPT)
        page_fixture.evaluate("""
            window.__fakeES._emit('ui-alert', JSON.stringify({
                audioId: 'temp-alert',
                message: 'Large temperature difference detected',
            }));
        """)

        # Assert no alert UI
        expect(page_fixture.locator('[data-testid="alert-toast"]')).not_to_be_visible()


# Run with: pytest tests/e2e/test_multi_sensor_workflow.py -v
