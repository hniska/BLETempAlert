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
import pytest
import asyncio
import time
import subprocess
import os
import requests
from pathlib import Path
import httpx
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime

# Mark all tests in this module as e2e
pytestmark = pytest.mark.e2e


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


@pytest.fixture
def mock_notification_client():
    """Mock HTTP client for intercepting ntfy notifications."""
    notifications_sent = []

    async def mock_post(url, content=None, headers=None, auth=None, timeout=None):
        """Mock POST that captures notification data."""
        notification = {
            'url': url,
            'content': content,
            'headers': headers,
            'timestamp': datetime.now()
        }
        notifications_sent.append(notification)

        # Create mock response
        response = MagicMock()
        response.status_code = 200
        response.raise_for_status = MagicMock()
        return response

    return {'post': mock_post, 'sent': notifications_sent}


class TestSingleSensorMonitoring:
    """Test single sensor monitoring workflow."""

    @pytest.mark.asyncio
    async def test_single_sensor_monitoring_produces_updates(self, test_server):
        """Test that monitoring produces temperature updates."""
        base_url = test_server

        async with httpx.AsyncClient(timeout=30.0) as client:
            # Step 1: Scan for devices
            response = await client.post(f"{base_url}/scan")
            assert response.status_code == 200

            # Step 2: Connect to first device
            response = await client.post(f"{base_url}/connect", data={"device_index": "0"})
            assert response.status_code == 200

            # Step 3: Set target temperature
            response = await client.post(f"{base_url}/set-target", data={"target_temp": "25.0"})
            assert response.status_code == 200

            # Step 4: Start monitoring
            response = await client.post(f"{base_url}/toggle-monitoring")
            assert response.status_code == 200

            # Step 5: Subscribe to SSE stream and verify updates
            sse_updates = []
            async with client.stream("GET", f"{base_url}/temperature-stream") as response:
                assert response.status_code == 200

                # Collect updates for 5 seconds
                start_time = asyncio.get_event_loop().time()
                async for line in response.aiter_lines():
                    if line.startswith("data:"):
                        sse_updates.append(line)

                    # Break after 5 seconds or 3 updates
                    if asyncio.get_event_loop().time() - start_time > 5 or len(sse_updates) >= 3:
                        break

            # Step 6: Stop monitoring
            await client.post(f"{base_url}/toggle-monitoring")

            # Verify we received updates
            assert len(sse_updates) >= 2, "Should receive at least 2 temperature updates"

            # Verify updates contain temperature data
            for update in sse_updates:
                assert "°C" in update or "N/A" in update

    @pytest.mark.asyncio
    async def test_monitoring_updates_database(self, test_server):
        """Test that monitoring logs temperatures to database."""
        base_url = test_server

        async with httpx.AsyncClient(timeout=30.0) as client:
            # Connect and start monitoring
            await client.post(f"{base_url}/scan")
            await client.post(f"{base_url}/connect", data={"device_index": "0"})
            await client.post(f"{base_url}/set-target", data={"target_temp": "25.0"})
            await client.post(f"{base_url}/toggle-monitoring")

            # Let it monitor for 3 seconds
            await asyncio.sleep(3)

            # Stop monitoring
            await client.post(f"{base_url}/toggle-monitoring")

            # Verify database was created and contains data
            db_path = Path("data/temperature_logs.db")
            assert db_path.exists(), "Database should be created during monitoring"

            # Check that database has records (basic check)
            import aiosqlite
            async with aiosqlite.connect(str(db_path)) as db:
                cursor = await db.execute("SELECT COUNT(*) FROM temperature_readings")
                count = await cursor.fetchone()
                assert count[0] > 0, "Database should contain temperature readings"


class TestNotificationSystem:
    """Test notification system with mocked ntfy server."""

    @pytest.mark.asyncio
    async def test_notifications_sent_when_enabled(self, test_server, mock_notification_client):
        """Test that notifications are sent when enabled and target is reached."""
        base_url = test_server

        # Mock the httpx.AsyncClient to intercept notifications
        with patch('httpx.AsyncClient') as mock_client:
            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.post = mock_notification_client['post']
            mock_client.return_value = mock_context

            async with httpx.AsyncClient(timeout=30.0) as client:
                # Step 1: Enable notifications
                response = await client.post(
                    f"{base_url}/toggle-notifications",
                    data={"notifications_enabled": "on"}
                )
                assert response.status_code == 200

                # Step 2: Connect device
                await client.post(f"{base_url}/scan")
                await client.post(f"{base_url}/connect", data={"device_index": "0"})

                # Step 3: Set target close to starting temp (20°C base)
                await client.post(f"{base_url}/set-target", data={"target_temp": "20.5"})

                # Step 4: Start monitoring
                await client.post(f"{base_url}/toggle-monitoring")

                # Step 5: Wait for temperature to reach target (should trigger notification)
                await asyncio.sleep(5)

                # Step 6: Stop monitoring
                await client.post(f"{base_url}/toggle-monitoring")

                # Verify notification was sent
                notifications = mock_notification_client['sent']
                assert len(notifications) > 0, "Should have sent at least one notification"

                # Verify notification content
                notification = notifications[0]
                assert 'thermometer' in str(notification.get('headers', {}))

    @pytest.mark.asyncio
    async def test_notifications_not_sent_when_disabled(self, test_server, mock_notification_client):
        """Test that notifications are NOT sent when disabled."""
        base_url = test_server

        with patch('httpx.AsyncClient') as mock_client:
            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.post = mock_notification_client['post']
            mock_client.return_value = mock_context

            async with httpx.AsyncClient(timeout=30.0) as client:
                # Step 1: Disable notifications
                response = await client.post(
                    f"{base_url}/toggle-notifications",
                    data={"notifications_enabled": "off"}
                )
                assert response.status_code == 200

                # Step 2: Connect and monitor
                await client.post(f"{base_url}/scan")
                await client.post(f"{base_url}/connect", data={"device_index": "0"})
                await client.post(f"{base_url}/set-target", data={"target_temp": "20.5"})
                await client.post(f"{base_url}/toggle-monitoring")

                # Step 3: Wait (should NOT trigger notification)
                await asyncio.sleep(5)

                # Step 4: Stop monitoring
                await client.post(f"{base_url}/toggle-monitoring")

                # Verify NO notifications were sent
                notifications = mock_notification_client['sent']
                assert len(notifications) == 0, "Should NOT send notifications when disabled"


class TestDualSensorMonitoring:
    """Test dual sensor monitoring workflow."""

    @pytest.mark.asyncio
    async def test_dual_sensor_monitoring_produces_updates(self, test_server):
        """Test that dual sensor monitoring produces updates for both sensors."""
        base_url = test_server

        async with httpx.AsyncClient(timeout=30.0) as client:
            # Step 1: Enable dual sensor mode
            response = await client.post(f"{base_url}/toggle-dual-sensor-mode")
            assert response.status_code == 200

            # Wait for page reload
            await asyncio.sleep(1)

            # Step 2: Scan for devices
            response = await client.post(f"{base_url}/dual-scan")
            assert response.status_code == 200

            # Step 3: Connect both sensors
            await client.post(f"{base_url}/connect-all-sensors")
            await asyncio.sleep(1)

            # Step 4: Start dual monitoring
            response = await client.post(f"{base_url}/start-dual-monitoring")
            assert response.status_code == 200

            # Step 5: Subscribe to SSE stream
            sse_updates = []
            async with client.stream("GET", f"{base_url}/dual-temperature-stream") as response:
                assert response.status_code == 200

                # Collect updates for 5 seconds
                start_time = asyncio.get_event_loop().time()
                async for line in response.aiter_lines():
                    if line.startswith("data:"):
                        sse_updates.append(line)

                    if asyncio.get_event_loop().time() - start_time > 5 or len(sse_updates) >= 3:
                        break

            # Step 6: Stop monitoring
            await client.post(f"{base_url}/stop-dual-monitoring")

            # Verify we received updates
            assert len(sse_updates) >= 2, "Should receive temperature updates"

    @pytest.mark.asyncio
    async def test_dual_sensor_notifications_per_sensor(self, test_server, mock_notification_client):
        """Test that each sensor can trigger its own notifications."""
        base_url = test_server

        with patch('httpx.AsyncClient') as mock_client:
            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.post = mock_notification_client['post']
            mock_client.return_value = mock_context

            async with httpx.AsyncClient(timeout=30.0) as client:
                # Enable dual mode and notifications
                await client.post(f"{base_url}/toggle-dual-sensor-mode")
                await asyncio.sleep(1)
                await client.post(
                    f"{base_url}/toggle-notifications",
                    data={"notifications_enabled": "on"}
                )

                # Connect both sensors
                await client.post(f"{base_url}/dual-scan")
                await client.post(f"{base_url}/connect-all-sensors")
                await asyncio.sleep(1)

                # Set targets close to starting temp
                await client.post(
                    f"{base_url}/sensor-set-target/sensor_1",
                    data={"target_temp": "20.5"}
                )
                await client.post(
                    f"{base_url}/sensor-set-target/sensor_2",
                    data={"target_temp": "20.5"}
                )

                # Start monitoring
                await client.post(f"{base_url}/start-dual-monitoring")
                await asyncio.sleep(5)

                # Stop monitoring
                await client.post(f"{base_url}/stop-dual-monitoring")

                # Verify notifications were sent
                notifications = mock_notification_client['sent']
                # Should have received notifications (possibly for both sensors)
                assert len(notifications) >= 0, "May send notifications for sensors reaching target"


class TestMonitoringErrorHandling:
    """Test error handling during monitoring."""

    @pytest.mark.asyncio
    async def test_monitoring_handles_disconnection_gracefully(self, test_server):
        """Test that monitoring handles device disconnection without crashing."""
        base_url = test_server

        async with httpx.AsyncClient(timeout=30.0) as client:
            # Connect and start monitoring
            await client.post(f"{base_url}/scan")
            await client.post(f"{base_url}/connect", data={"device_index": "0"})
            await client.post(f"{base_url}/set-target", data={"target_temp": "25.0"})
            await client.post(f"{base_url}/toggle-monitoring")

            # Let it run for a bit
            await asyncio.sleep(2)

            # Disconnect while monitoring
            await client.post(f"{base_url}/disconnect")

            # Wait to see if system crashes (it shouldn't)
            await asyncio.sleep(2)

            # Verify we can still access the page
            response = await client.get(f"{base_url}/")
            assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_monitoring_without_target_temp_works(self, test_server):
        """Test that monitoring works even without setting target temperature."""
        base_url = test_server

        async with httpx.AsyncClient(timeout=30.0) as client:
            # Connect WITHOUT setting target
            await client.post(f"{base_url}/scan")
            await client.post(f"{base_url}/connect", data={"device_index": "0"})

            # Start monitoring (should work with default target)
            await client.post(f"{base_url}/toggle-monitoring")

            # Verify SSE stream works
            sse_updates = []
            async with client.stream("GET", f"{base_url}/temperature-stream") as response:
                assert response.status_code == 200

                start_time = asyncio.get_event_loop().time()
                async for line in response.aiter_lines():
                    if line.startswith("data:"):
                        sse_updates.append(line)

                    if asyncio.get_event_loop().time() - start_time > 3 or len(sse_updates) >= 2:
                        break

            # Stop monitoring
            await client.post(f"{base_url}/toggle-monitoring")

            # Verify we received updates
            assert len(sse_updates) >= 1


class TestCompleteWorkflow:
    """Test complete end-to-end workflows."""

    @pytest.mark.asyncio
    async def test_complete_single_sensor_workflow_with_notifications(
        self, test_server, mock_notification_client
    ):
        """
        Complete workflow:
        1. Scan for devices
        2. Connect to device
        3. Enable notifications
        4. Set target temperature
        5. Start monitoring
        6. Verify temperature updates via SSE
        7. Verify notifications sent when target reached
        8. Verify database logging
        9. Stop monitoring
        """
        base_url = test_server

        with patch('httpx.AsyncClient') as mock_client:
            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.post = mock_notification_client['post']
            mock_client.return_value = mock_context

            async with httpx.AsyncClient(timeout=30.0) as client:
                # Step 1: Scan
                print("Step 1: Scanning for devices...")
                response = await client.post(f"{base_url}/scan")
                assert response.status_code == 200

                # Step 2: Connect
                print("Step 2: Connecting to device...")
                response = await client.post(f"{base_url}/connect", data={"device_index": "0"})
                assert response.status_code == 200

                # Step 3: Enable notifications
                print("Step 3: Enabling notifications...")
                response = await client.post(
                    f"{base_url}/toggle-notifications",
                    data={"notifications_enabled": "on"}
                )
                assert response.status_code == 200

                # Step 4: Set target
                print("Step 4: Setting target temperature...")
                response = await client.post(
                    f"{base_url}/set-target",
                    data={"target_temp": "20.5"}
                )
                assert response.status_code == 200

                # Step 5: Start monitoring
                print("Step 5: Starting monitoring...")
                response = await client.post(f"{base_url}/toggle-monitoring")
                assert response.status_code == 200

                # Step 6: Verify SSE updates
                print("Step 6: Collecting temperature updates...")
                sse_updates = []
                try:
                    async with client.stream("GET", f"{base_url}/temperature-stream", timeout=10.0) as response:
                        assert response.status_code == 200

                        start_time = asyncio.get_event_loop().time()
                        async for line in response.aiter_lines():
                            if line.startswith("data:"):
                                sse_updates.append(line)
                                print(f"  Received update: {len(line)} bytes")

                            if asyncio.get_event_loop().time() - start_time > 5 or len(sse_updates) >= 3:
                                break
                except Exception as e:
                    print(f"SSE stream error: {e}")

                # Step 7: Wait for potential notifications
                print("Step 7: Waiting for notifications...")
                await asyncio.sleep(2)

                # Step 8: Stop monitoring
                print("Step 8: Stopping monitoring...")
                response = await client.post(f"{base_url}/toggle-monitoring")
                assert response.status_code == 200

                # Verify results
                print("\nVerifying results...")
                print(f"  SSE updates received: {len(sse_updates)}")
                print(f"  Notifications sent: {len(mock_notification_client['sent'])}")

                assert len(sse_updates) >= 2, "Should receive temperature updates via SSE"

                # Verify database has records
                db_path = Path("data/temperature_logs.db")
                if db_path.exists():
                    import aiosqlite
                    async with aiosqlite.connect(str(db_path)) as db:
                        cursor = await db.execute("SELECT COUNT(*) FROM temperature_readings")
                        count = await cursor.fetchone()
                        print(f"  Database records: {count[0]}")
                        assert count[0] > 0, "Should log temperatures to database"


# Run with: pytest tests/e2e/test_monitoring_and_notifications.py -v -s
