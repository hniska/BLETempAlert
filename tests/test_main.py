# test_main.py
import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient, ASGITransport  # Import AsyncClient and ASGITransport from httpx
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime
import asyncio
from main import app, device_manager, config_manager, temperature_monitor
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Setup test client
client = TestClient(app)

# Fixtures
@pytest.fixture
def mock_pasco_device():
    """Mock PASCO BLE device for testing"""
    class MockPASCODevice:
        def __init__(self):
            logger.info("Initializing MockPASCODevice")
            self.connected = False
            self.temperature = 25.0
            
            # Create mock devices with proper string attributes
            device1 = Mock()
            device1.name = "Device 1"
            device1.address = "00:11:22:33:44:55"
            
            device2 = Mock()
            device2.name = "Device 2"
            device2.address = "66:77:88:99:AA:BB"
            
            self._found_devices = [device1, device2]

        def scan(self):
            logger.info("Scanning for devices")
            return self._found_devices

        def connect(self, device):
            logger.info(f"Connecting to device: {getattr(device, 'name', 'Unknown')}")
            if device in self._found_devices:
                self.connected = True
                return True
            raise ValueError("Device not found")

        def disconnect(self):
            logger.info("Disconnecting device")
            self.connected = False
            return True

        def is_connected(self):
            return self.connected

        def read_data(self, data_type):
            if not self.connected:
                raise ValueError("Device not connected")
            if data_type == 'Temperature':
                return self.temperature
            raise ValueError("Invalid data type")

        def set_temperature(self, temp):
            self.temperature = temp

    return MockPASCODevice()

@pytest.fixture
def mock_device_manager(mock_pasco_device):
    """Initialize device manager with mock device"""
    with patch('main.PASCOBLEDevice', return_value=mock_pasco_device):
        device_manager.device = mock_pasco_device
        device_manager.connected_device = None
        yield device_manager

@pytest.fixture
def mock_db_manager():
    """Mock database manager"""
    class MockDBManager:
        def __init__(self):
            self.runs = {}
            self.temperatures = {}
            self.next_run_id = 1

        async def create_run(self, target_temp, direction):
            run_id = self.next_run_id
            self.next_run_id += 1
            self.runs[run_id] = {
                'target_temp': target_temp,
                'direction': direction,
                'start_time': datetime.now()
            }
            self.temperatures[run_id] = []
            return run_id

        async def record_temperature(self, run_id, temperature):
            if run_id in self.temperatures:
                self.temperatures[run_id].append({
                    'temperature': temperature,
                    'timestamp': datetime.now()
                })
                return True
            return False

        async def get_run_data(self, run_id):
            return self.temperatures.get(run_id, [])

    return MockDBManager()

@pytest.fixture
def mock_notification_manager():
    """Mock notification manager"""
    class MockNotificationManager:
        def __init__(self):
            self.notifications = []

        async def send_notification(self, message, title, priority):
            self.notifications.append({
                'message': message,
                'title': title,
                'priority': priority
            })
            return True

    return MockNotificationManager()

# Device Management Tests
class TestDeviceManagement:
    def test_get_devices(self, mock_device_manager):
        """Test device scanning endpoint"""
        response = client.get("/api/devices")
        assert response.status_code == 200
        devices = response.json()
        assert len(devices) == 2
        assert devices[0]["name"] == "Device 1"
        assert devices[0]["address"] == "00:11:22:33:44:55"
        assert devices[1]["name"] == "Device 2"
        assert devices[1]["address"] == "66:77:88:99:AA:BB"

    def test_connect_device_success(self, mock_device_manager):
        """Test device connection endpoint - success case"""
        response = client.post("/api/devices/0/connect")
        assert response.status_code == 200
        assert response.json() == {"success": True}
        assert mock_device_manager.connected_device is not None
        assert mock_device_manager.connected_device.is_connected()

    def test_connect_device_invalid_id(self, mock_device_manager):
        """Test device connection endpoint - invalid device ID"""
        # Test with out of range index
        response = client.post("/api/devices/999/connect")
        assert response.status_code == 400
        assert "Invalid device ID" in response.json()["detail"]
        
        # Test with non-numeric ID
        response = client.post("/api/devices/invalid/connect")
        assert response.status_code == 400
        assert "Invalid device ID format" in response.json()["detail"]

    def test_connect_device_empty_device_list(self, mock_device_manager):
        """Test device connection when no devices are found"""
        mock_device_manager.device._found_devices = []
        response = client.post("/api/devices/0/connect")
        assert response.status_code == 400
        assert "Invalid device ID" in response.json()["detail"]

    def test_disconnect_device(self, mock_device_manager):
        """Test device disconnection endpoint"""
        # First connect
        connect_response = client.post("/api/devices/0/connect")
        assert connect_response.status_code == 200
        assert mock_device_manager.connected_device is not None
        assert mock_device_manager.connected_device.is_connected()
        
        # Then disconnect
        disconnect_response = client.post("/api/devices/disconnect")
        assert disconnect_response.status_code == 200
        assert disconnect_response.json() == {"success": True}
        # After disconnection, connected_device should be None
        assert mock_device_manager.connected_device is None


    def test_disconnect_device_not_connected(self, mock_device_manager):
        """Test disconnecting when no device is connected"""
        response = client.post("/api/devices/disconnect")
        assert response.status_code == 200
        assert response.json() == {"success": True}

# Temperature Monitoring Tests
class TestTemperatureMonitoring:
    @pytest.mark.asyncio(loop_scope='function')
    async def test_start_monitoring(self, mock_device_manager, mock_db_manager, monkeypatch):
        """Test start monitoring endpoint"""
        monkeypatch.setattr(temperature_monitor, 'db_manager', mock_db_manager)
        
        # Connect device first
        client.post("/api/devices/0/connect")
        
        settings = {
            "target_temperature": 30.0,
            "direction": "increases",
            "notifications_enabled": True,
            "voice_enabled": True
        }
        
        response = client.post("/api/monitoring/start", json=settings)
        assert response.status_code == 200
        assert response.json() == {"success": True}

    @pytest.mark.asyncio
    async def test_stop_monitoring(self, mock_device_manager):
        """Test stop monitoring endpoint"""
        # Create an async test client with explicit ASGI transport
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test"
        ) as ac:
            # Set up monitoring state
            temperature_monitor.monitoring = True
            # Don't create a real task, just mock the monitoring state
            temperature_monitor._monitor_task = None
            
            # Make the request using async client
            response = await ac.post("/api/monitoring/stop")
            assert response.status_code == 200
            assert response.json() == {"success": True}
            assert not temperature_monitor.monitoring

    def test_get_current_temperature(self, mock_device_manager):
        """Test current temperature endpoint"""
        # Connect device first
        client.post("/api/devices/0/connect")
        
        response = client.get("/api/temperature/current")
        assert response.status_code == 200
        data = response.json()
        assert "temperature" in data
        assert "timestamp" in data
        assert isinstance(data["temperature"], (int, float))
        assert data["temperature"] == 25.0  # Default mock temperature

    def test_get_current_temperature_no_device(self, mock_device_manager):
        """Test current temperature endpoint with no device connected"""
        # Ensure device manager is in a clean state with no connected device
        mock_device_manager.connected_device = None
        
        response = client.get("/api/temperature/current")
        assert response.status_code == 400  # Now expecting 400 for "No device connected"
        error_detail = response.json()["detail"]
        assert "No device connected" in error_detail  # Check for specific error message

    @pytest.mark.asyncio
    async def test_temperature_monitoring_cycle(self, mock_device_manager, mock_db_manager, 
                                              mock_notification_manager, monkeypatch):
        """Test complete temperature monitoring cycle"""
        monkeypatch.setattr(temperature_monitor, 'db_manager', mock_db_manager)
        monkeypatch.setattr(temperature_monitor, 'notification_manager', mock_notification_manager)
        
        # Connect device
        client.post("/api/devices/0/connect")
        
        # Start monitoring
        settings = {
            "target_temperature": 30.0,
            "direction": "increases",
            "notifications_enabled": True,
            "voice_enabled": False
        }
        start_response = client.post("/api/monitoring/start", json=settings)
        assert start_response.status_code == 200
        
        # Simulate temperature changes
        temperatures = [25.0, 27.0, 29.0, 31.0]
        for temp in temperatures:
            mock_device_manager.device.set_temperature(temp)
            temp_response = client.get("/api/temperature/current")
            assert temp_response.status_code == 200
            assert temp_response.json()["temperature"] == temp
            await asyncio.sleep(0.1)
        
        # Stop monitoring
        stop_response = client.post("/api/monitoring/stop")
        assert stop_response.status_code == 200

# Configuration Tests
class TestConfiguration:
    def test_get_notification_settings(self):
        """Test get notification settings endpoint"""
        response = client.get("/api/config/notifications")
        assert response.status_code == 200
        data = response.json()
        assert "ntfy_enabled" in data
        assert "voice_enabled" in data
        assert "ntfy_topic" in data

    @pytest.mark.asyncio
    async def test_update_notification_settings(self):
        """Test update notification settings endpoint"""
        settings = {
            "ntfy_enabled": True,
            "voice_enabled": False,
            "ntfy_topic": "test_topic"
        }
        
        response = client.post("/api/config/notifications", params=settings)
        assert response.status_code == 200
        assert response.json() == {"success": True}
        
        # Verify settings were updated
        get_response = client.get("/api/config/notifications")
        updated_settings = get_response.json()
        assert updated_settings["ntfy_enabled"] == settings["ntfy_enabled"]
        assert updated_settings["voice_enabled"] == settings["voice_enabled"]
        assert updated_settings["ntfy_topic"] == settings["ntfy_topic"]

# Integration Tests
class TestIntegration:
    @pytest.mark.asyncio
    async def test_full_monitoring_cycle(self, mock_device_manager, mock_db_manager, 
                                       mock_notification_manager, monkeypatch):
        """Test a full monitoring cycle: connect, start, read, stop"""
        monkeypatch.setattr(temperature_monitor, 'db_manager', mock_db_manager)
        monkeypatch.setattr(temperature_monitor, 'notification_manager', mock_notification_manager)
        
        # 1. Connect device
        connect_response = client.post("/api/devices/0/connect")
        assert connect_response.status_code == 200
        
        # 2. Start monitoring
        settings = {
            "target_temperature": 30.0,
            "direction": "increases",
            "notifications_enabled": True,
            "voice_enabled": True
        }
        start_response = client.post("/api/monitoring/start", json=settings)
        assert start_response.status_code == 200
        
        # 3. Read temperatures with increasing values
        temperatures = [25.0, 27.0, 29.0, 31.0]
        for temp in temperatures:
            mock_device_manager.device.set_temperature(temp)
            temp_response = client.get("/api/temperature/current")
            assert temp_response.status_code == 200
            assert temp_response.json()["temperature"] == temp
            await asyncio.sleep(0.1)
        
        # 4. Stop monitoring
        stop_response = client.post("/api/monitoring/stop")
        assert stop_response.status_code == 200
        
        # 5. Disconnect
        disconnect_response = client.post("/api/devices/disconnect")
        assert disconnect_response.status_code == 200

# Error Handling Tests
class TestErrorHandling:
    @pytest.mark.asyncio
    async def test_start_monitoring_already_running(self, mock_device_manager):
        """Test starting monitoring when already running"""
        temperature_monitor.monitoring = True
        
        settings = {
            "target_temperature": 30.0,
            "direction": "increases",
            "notifications_enabled": True,
            "voice_enabled": True
        }
        
        response = client.post("/api/monitoring/start", json=settings)
        assert response.status_code == 400
        assert "Already monitoring" in response.json()["detail"]

    def test_start_monitoring_no_device(self, mock_device_manager):
        """Test starting monitoring without connected device"""
        # Ensure clean state
        temperature_monitor.monitoring = False
        temperature_monitor._monitor_task = None
        mock_device_manager.connected_device = None
        
        settings = {
            "target_temperature": 30.0,
            "direction": "increases",
            "notifications_enabled": True,
            "voice_enabled": True
        }
        
        response = client.post("/api/monitoring/start", json=settings)
        assert response.status_code == 400
        assert "No device connected" in response.json()["detail"]

    def test_invalid_temperature_input(self, mock_device_manager):
        """Test monitoring with invalid temperature input"""
        # Connect device first
        client.post("/api/devices/0/connect")
        
        settings = {
            "target_temperature": "invalid",  # Invalid temperature
            "direction": "increases",
            "notifications_enabled": True,
            "voice_enabled": True
        }
        
        response = client.post("/api/monitoring/start", json=settings)
        assert response.status_code == 422  # Validation error

# Cleanup
@pytest.fixture(autouse=True)
async def cleanup():
    """Cleanup after each test"""
    yield
    
    # Reset monitoring state
    if temperature_monitor.monitoring:
        try:
            await temperature_monitor.stop_monitoring()
        except Exception:
            pass
    
    # Reset device connection
    if device_manager.connected_device:
        try:
            await device_manager.disconnect_device()
        except Exception:
            pass
    
    # Reset device manager state
    device_manager.connected_device = None
    
    # Reset temperature monitor state
    temperature_monitor.target_temperature = None
    temperature_monitor.current_run_id = None
    
    # Cancel any pending tasks
    if temperature_monitor._monitor_task:
        if not temperature_monitor._monitor_task.done():
            temperature_monitor._monitor_task.cancel()
            try:
                await temperature_monitor._monitor_task
            except (asyncio.CancelledError, Exception):
                pass
        temperature_monitor._monitor_task = None

if __name__ == "__main__":
    pytest.main(["-v"])