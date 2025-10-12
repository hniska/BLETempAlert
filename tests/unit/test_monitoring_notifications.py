"""
Unit tests for monitoring and notification system.

These tests run WITHOUT a live server, using mocked components.
They test the monitoring loop and notification logic in isolation.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch, call
from datetime import datetime
from pathlib import Path
import tempfile

from monitoring import monitor_temperature, handle_sensor_notifications
from notification_manager import NotificationManager
from config_manager import NtfyConfig
from test_utils import MockPASCODevice


@pytest.fixture
def mock_state():
    """Create a mock state object for testing."""
    state = MagicMock()
    state.monitoring = True
    state.notifications_enabled = True
    state.target_temp = 25.0
    state.current_temp = 20.0
    state.last_update = None
    state.error_message = None
    state.temperature_data = []
    state.timestamp_data = []
    state.current_run_id = 1
    state.temp_sensor = MockPASCODevice()
    state.temp_sensor.connected = True
    state._shutdown_event = asyncio.Event()
    state.lock = asyncio.Lock()
    state.ui_alert = None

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
    state.config_manager.threshold_config.alert_threshold = 2.0
    state.config_manager.threshold_config.differential = 5.0

    return state


@pytest.fixture
def ntfy_config():
    """Create a test ntfy configuration."""
    return NtfyConfig(
        enabled=True,
        server="https://ntfy.sh",
        topic="test-topic",
        username=None,
        password=None,
        priority="default",
        tags=["thermometer", "test"]
    )


@pytest.fixture
def notification_manager(ntfy_config):
    """Create a NotificationManager instance for testing."""
    return NotificationManager(ntfy_config)


class TestMonitoringLoop:
    """Test the monitoring loop logic."""

    @pytest.mark.asyncio
    async def test_monitoring_reads_temperature(self, mock_state):
        """Test that monitoring loop reads temperature from device."""
        # Set up mock to stop after 2 iterations
        read_count = 0

        async def stop_after_reads(*args):
            nonlocal read_count
            read_count += 1
            if read_count >= 2:
                mock_state.monitoring = False
            return 22.5

        mock_state.temp_sensor.async_read_data = AsyncMock(side_effect=stop_after_reads)

        # Run monitoring with patched state
        with patch('monitoring.state', mock_state):
            await monitor_temperature()

        # Verify temperature was read
        assert mock_state.temp_sensor.async_read_data.call_count >= 2
        assert mock_state.db_manager.record_temperature.called

    @pytest.mark.asyncio
    async def test_monitoring_updates_state(self, mock_state):
        """Test that monitoring updates state with new temperature."""
        read_count = 0
        test_temp = 23.5

        async def stop_after_reads(*args):
            nonlocal read_count
            read_count += 1
            if read_count >= 1:
                mock_state.monitoring = False
            return test_temp

        mock_state.temp_sensor.async_read_data = AsyncMock(side_effect=stop_after_reads)

        with patch('monitoring.state', mock_state):
            await monitor_temperature()

        # Verify state was updated
        assert mock_state.current_temp == test_temp

    @pytest.mark.asyncio
    async def test_monitoring_logs_to_database(self, mock_state):
        """Test that monitoring logs temperatures to database."""
        read_count = 0

        async def stop_after_reads(*args):
            nonlocal read_count
            read_count += 1
            if read_count >= 3:
                mock_state.monitoring = False
            return 24.0

        mock_state.temp_sensor.async_read_data = AsyncMock(side_effect=stop_after_reads)

        with patch('monitoring.state', mock_state):
            await monitor_temperature()

        # Verify database logging
        assert mock_state.db_manager.record_temperature.call_count >= 3
        mock_state.db_manager.record_temperature.assert_called_with(1, 24.0)

    @pytest.mark.asyncio
    async def test_monitoring_handles_read_errors(self, mock_state):
        """Test that monitoring handles device read errors gracefully."""
        read_count = 0

        async def fail_then_succeed(*args):
            nonlocal read_count
            read_count += 1
            if read_count == 1:
                raise Exception("Simulated read error")
            elif read_count >= 2:
                mock_state.monitoring = False
                return 22.0
            return 22.0

        mock_state.temp_sensor.async_read_data = AsyncMock(side_effect=fail_then_succeed)

        with patch('monitoring.state', mock_state):
            await monitor_temperature()

        # Verify error was recorded - the error should have been set when the exception occurred
        # Note: The error handling sets state.error_message inside an async with state.lock block
        # For the mock, we need to check if the error_message was set at some point
        # The test verifies that the monitoring continues after an error (successful second read)
        assert mock_state.temp_sensor.async_read_data.call_count >= 2
        # The monitoring should have continued and read temperature successfully after the error
        assert mock_state.current_temp == 22.0


class TestNotificationLogic:
    """Test notification triggering logic."""

    @pytest.mark.asyncio
    async def test_notification_sent_when_target_reached(self, mock_state):
        """Test that notification is sent when temperature reaches target."""
        # Temperature very close to target
        mock_state.current_temp = 24.8
        mock_state.target_temp = 25.0

        read_count = 0

        async def stop_after_one_read(*args):
            nonlocal read_count
            read_count += 1
            if read_count >= 1:
                mock_state.monitoring = False
            return 25.0  # Reaches target

        mock_state.temp_sensor.async_read_data = AsyncMock(side_effect=stop_after_one_read)

        with patch('monitoring.state', mock_state):
            await monitor_temperature()

        # Verify notification was sent
        assert mock_state.notification_manager.send_notification.called
        call_args = mock_state.notification_manager.send_notification.call_args
        assert "target" in call_args[1]['message'].lower() or "reached" in call_args[1]['message'].lower()

    @pytest.mark.asyncio
    async def test_ui_alert_fires_when_notifications_disabled(self, mock_state):
        """Test that UI alert is set even when external notifications are disabled.

        This ensures that 'Send External Notifications' only controls ntfy,
        not the UI/audio alerts which should fire whenever a target is set.
        """
        with patch('monitoring.state', mock_state):
            # Disable external notifications but alert should still fire
            mock_state.notifications_enabled = False

            # Target reached
            approaching, target = await handle_sensor_notifications(
                sensor_id="test",
                temperature=25.0,
                target_temp=25.0,
                approaching_alerted=False,
                target_alerted=False
            )

            # Verify ntfy notification was NOT sent
            assert not mock_state.notification_manager.send_notification.called

            # Verify UI alert WAS set (this is the key behavior)
            assert mock_state.ui_alert is not None
            assert mock_state.ui_alert['audioId'] == 'temp-alert'
            assert 'Target temperature reached' in mock_state.ui_alert['message']

            # Verify alert state was updated
            assert target is True

    @pytest.mark.asyncio
    async def test_ntfy_notification_sent_when_enabled(self, mock_state):
        """Test that ntfy notification is sent when notifications are enabled."""
        with patch('monitoring.state', mock_state):
            # Enable external notifications
            mock_state.notifications_enabled = True

            # Target reached
            approaching, target = await handle_sensor_notifications(
                sensor_id="test",
                temperature=25.0,
                target_temp=25.0,
                approaching_alerted=False,
                target_alerted=False
            )

            # Verify ntfy notification WAS sent
            assert mock_state.notification_manager.send_notification.called

            # Verify UI alert was also set
            assert mock_state.ui_alert is not None

            # Verify alert state was updated
            assert target is True

    @pytest.mark.asyncio
    async def test_approaching_alert_sent_once(self, mock_state):
        """Test that approaching alert is sent only once until target reached."""
        with patch('monitoring.state', mock_state):
            # First call - should send approaching alert
            approaching1, target1 = await handle_sensor_notifications(
                sensor_id="test",
                temperature=23.5,  # Within 2.0°C, more than 0.5°C away
                target_temp=25.0,
                approaching_alerted=False,
                target_alerted=False
            )

            assert approaching1 is True
            assert target1 is False
            assert mock_state.notification_manager.send_notification.called

            # Second call with same temperature - should NOT send again
            mock_state.notification_manager.send_notification.reset_mock()
            approaching2, target2 = await handle_sensor_notifications(
                sensor_id="test",
                temperature=23.6,
                target_temp=25.0,
                approaching_alerted=True,  # Already alerted
                target_alerted=False
            )

            assert approaching2 is True
            assert target2 is False
            assert not mock_state.notification_manager.send_notification.called

    @pytest.mark.asyncio
    async def test_target_reached_resets_approaching(self, mock_state):
        """Test that target reached alert resets approaching flag."""
        with patch('monitoring.state', mock_state):
            # Target reached
            approaching, target = await handle_sensor_notifications(
                sensor_id="test",
                temperature=25.0,
                target_temp=25.0,
                approaching_alerted=True,  # Was previously alerted
                target_alerted=False
            )

            assert approaching is False  # Reset
            assert target is True
            assert mock_state.notification_manager.send_notification.called


class TestNotificationManager:
    """Test NotificationManager class."""

    @pytest.mark.asyncio
    async def test_send_notification_when_enabled(self, notification_manager):
        """Test sending notification when enabled."""
        with patch('httpx.AsyncClient') as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.raise_for_status = MagicMock()

            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.post = AsyncMock(return_value=mock_response)
            mock_client.return_value = mock_context

            result = await notification_manager.send_notification(
                message="Test message",
                title="Test Title"
            )

            assert result is True

    @pytest.mark.asyncio
    async def test_send_notification_when_disabled(self):
        """Test that notification is not sent when disabled."""
        config = NtfyConfig(
            enabled=False,
            server="https://ntfy.sh",
            topic="test",
            tags=[]
        )
        manager = NotificationManager(config)

        result = await manager.send_notification(
            message="Test message"
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_notification_includes_correct_headers(self, notification_manager):
        """Test that notification includes correct headers."""
        with patch('httpx.AsyncClient') as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.raise_for_status = MagicMock()

            mock_post = AsyncMock(return_value=mock_response)
            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.post = mock_post
            mock_client.return_value = mock_context

            await notification_manager.send_notification(
                message="Test message",
                title="Custom Title",
                priority="high",
                tags=["custom-tag"]
            )

            # Verify post was called with correct headers
            assert mock_post.called
            call_kwargs = mock_post.call_args[1]
            headers = call_kwargs['headers']

            assert headers['Title'] == "Custom Title"
            assert headers['Priority'] == "high"
            assert "custom-tag" in headers['Tags']
            assert "thermometer" in headers['Tags']  # From config

    @pytest.mark.asyncio
    async def test_notification_handles_network_errors(self, notification_manager):
        """Test that notification handles network errors gracefully."""
        with patch('httpx.AsyncClient') as mock_client:
            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.post = AsyncMock(
                side_effect=Exception("Network error")
            )
            mock_client.return_value = mock_context

            result = await notification_manager.send_notification(
                message="Test message"
            )

            assert result is False


class TestUIAlerts:
    """Test UI alert generation."""

    @pytest.mark.asyncio
    async def test_ui_alert_set_on_target_reached(self, mock_state):
        """Test that UI alert is set when target is reached."""
        read_count = 0

        async def stop_after_one_read(*args):
            nonlocal read_count
            read_count += 1
            if read_count >= 1:
                mock_state.monitoring = False
            return 25.0  # Reaches target

        mock_state.temp_sensor.async_read_data = AsyncMock(side_effect=stop_after_one_read)
        mock_state.current_temp = 24.8
        mock_state.target_temp = 25.0

        with patch('monitoring.state', mock_state):
            await monitor_temperature()

        # Verify UI alert was set
        assert mock_state.ui_alert is not None
        assert 'audioId' in mock_state.ui_alert
        assert 'message' in mock_state.ui_alert

    @pytest.mark.asyncio
    async def test_ui_alert_includes_audio_id(self, mock_state):
        """Test that UI alert includes correct audio element ID."""
        read_count = 0

        async def stop_after_one_read(*args):
            nonlocal read_count
            read_count += 1
            if read_count >= 1:
                mock_state.monitoring = False
            return 25.0

        mock_state.temp_sensor.async_read_data = AsyncMock(side_effect=stop_after_one_read)
        mock_state.current_temp = 24.8
        mock_state.target_temp = 25.0

        with patch('monitoring.state', mock_state):
            await monitor_temperature()

        assert mock_state.ui_alert['audioId'] in ['temp-alert', 'temp-warning']

    @pytest.mark.asyncio
    async def test_no_alert_when_far_from_target(self, mock_state):
        """Test that no alert is sent when temperature exceeds target by > 2°C."""
        with patch('monitoring.state', mock_state):
            # Temperature way above target
            approaching, target = await handle_sensor_notifications(
                sensor_id="test",
                temperature=30.0,  # 5°C above target
                target_temp=25.0,
                approaching_alerted=False,
                target_alerted=False
            )

            # No alert should be sent (too far from target)
            assert approaching is False
            assert target is False
            assert not mock_state.notification_manager.send_notification.called


# Run with: pytest tests/unit/test_monitoring_notifications.py -v
