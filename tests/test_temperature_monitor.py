import pytest
from fasthtml.common import *
from starlette.testclient import TestClient
from datetime import datetime
import json
from unittest.mock import Mock, patch, AsyncMock
from temperature_monitor import AppState, temp_monitor_ui
import asyncio

@pytest.fixture
def app():
    """Create a fresh app instance for each test."""
    from temperature_monitor import app as temperature_app, state
    # Reset state before each test
    state.current_temp = None
    state.target_temp = None
    state.last_update = None
    state.monitoring = False
    state.temp_sensor = None
    state.temperature_data = []
    state.timestamp_data = []
    return temperature_app

@pytest.fixture
def client(app):
    """Create a test client."""
    return TestClient(app)

@pytest.fixture
def mock_pasco(monkeypatch):
    """Create a mock PASCO BLE device."""
    mock = Mock()
    mock.return_value = Mock()
    mock.return_value._async_scan = AsyncMock()
    monkeypatch.setattr('temperature_monitor.PASCOBLEDevice', mock)
    return mock

def test_home_page(client):
    """Test that home page loads correctly."""
    response = client.get("/")
    assert response.status_code == 200
    assert "Temperature Monitor" in response.text
    assert "Scan for Devices" in response.text

@pytest.mark.asyncio
async def test_scan_devices(client, mock_pasco):
    """Test device scanning functionality."""
    # Create a mock device that will be returned by scan
    mock_device = Mock()
    mock_device.name = "Test Device"
    
    # Configure the mock instance
    mock_instance = mock_pasco.return_value
    mock_instance._async_scan.return_value = [mock_device]
    mock_instance._loop = asyncio.get_event_loop()
    mock_instance.found_devices = [mock_device]
    
    # Perform the scan
    response = client.post("/scan")
    
    # Debug output
    print(f"Mock device name: {mock_device.name}")
    print(f"Mock _async_scan was called: {mock_instance._async_scan.called}")
    print(f"Mock _async_scan call count: {mock_instance._async_scan.call_count}")
    print(f"Mock _async_scan return value: {mock_instance._async_scan.return_value}")
    print(f"Mock found devices: {mock_instance.found_devices}")
    print(f"Response text: {response.text}")
    
    # Verify the mock was called correctly
    assert mock_instance._async_scan.called
    
    # Assert that the response contains the device name
    assert "Test Device" in response.text
    assert "Connect to Test Device" in response.text

def test_connect_device(client, mock_pasco):
    """Test device connection."""
    # Create mock device
    mock_device = Mock()
    mock_device.name = "Test Device"
    
    # Setup mock PASCO device
    mock_pasco_instance = Mock()
    mock_pasco_instance.found_devices = [mock_device]
    mock_pasco_instance.is_connected.return_value = True
    mock_pasco_instance._async_connect = AsyncMock()  # Mock the async connect method
    mock_pasco.return_value = mock_pasco_instance
    
    # First scan to populate found_devices
    client.post("/scan")
    
    # Mock the _async_connect method to return None (successful connection)
    mock_pasco_instance._async_connect.return_value = None
    
    # Then try to connect
    response = client.post("/connect/0")
    
    # Verify the connection attempt
    assert response.status_code == 200
    assert mock_pasco_instance._async_connect.called
    assert "Connected to Test Device" in response.text

def test_set_target_temperature(client):
    """Test setting target temperature."""
    test_temp = 25.5
    response = client.post("/set-target", data={"target_temp": test_temp})
    assert response.status_code == 200
    assert f"{test_temp}°C" in response.text

def test_toggle_monitoring_without_device(client):
    """Test monitoring toggle without device connected."""
    from temperature_monitor import state
    # Ensure clean state
    state.temp_sensor = None
    state.monitoring = False
    
    response = client.post("/toggle-monitoring")
    assert response.status_code == 200
    assert "Please connect to a device first" in response.text

def test_toggle_monitoring_without_target(client, mock_pasco):
    """Test monitoring toggle without target temperature."""
    from temperature_monitor import state
    # Set up mock device
    mock_device = Mock()
    mock_device.name = "Test Device"
    mock_pasco.return_value.found_devices = [mock_device]
    mock_pasco.return_value.is_connected.return_value = True
    
    # Ensure clean state
    state.target_temp = None
    state.monitoring = False
    
    # First connect a device
    client.post("/connect/0")
    
    # Try to start monitoring without target temperature
    response = client.post("/toggle-monitoring")
    assert response.status_code == 200
    assert "Please set a target temperature first" in response.text

@pytest.mark.asyncio
async def test_monitor_temperature_alert(client, mock_pasco):
    """Test temperature monitoring with alert condition."""
    # Set up mock device
    mock_device = Mock()
    mock_device.name = "Test Device"
    mock_pasco.return_value.found_devices = [mock_device]
    mock_pasco.return_value.is_connected.return_value = True
    mock_pasco.return_value.read_temperature.return_value = 25.0
    
    # Connect device and set target temperature
    client.post("/connect/0")
    client.post("/set-target", data={"target_temp": 20.0})  # Set target below mock temp (25.0)
    
    # Start monitoring
    response = client.post("/toggle-monitoring")
    assert response.status_code == 200
    assert "Stop Monitoring" in response.text

    # Give some time for monitoring loop to run
    await asyncio.sleep(2)

    # Stop monitoring
    response = client.post("/toggle-monitoring")
    assert response.status_code == 200
    assert "Start Monitoring" in response.text

if __name__ == "__main__":
    pytest.main([__file__])