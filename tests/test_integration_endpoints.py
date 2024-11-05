from fastapi.testclient import TestClient
from typing import Generator, Dict
import pytest
import asyncio
from main import app, device_manager, temperature_monitor, db_manager
from dataclasses import dataclass
import sqlite3
import os
from pathlib import Path

# Mark all tests in this module as integration tests
pytestmark = pytest.mark.integration

@dataclass
class TestData:
    """Test data model for storing device information between tests"""
    device_id: str = ""
    target_temp: float = 25.0

# Store test data between tests
test_data = TestData()

# Test database path
TEST_DB_PATH = Path("test_temperature.db")

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="session")
def test_db():
    """Create a test database"""
    # Create test database directory if it doesn't exist
    TEST_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    
    # Create test database
    conn = sqlite3.connect(TEST_DB_PATH)
    cursor = conn.cursor()
    
    # Create necessary tables
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS monitoring_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            target_temperature REAL,
            direction TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS temperature_readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER,
            temperature REAL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (run_id) REFERENCES monitoring_runs (id)
        )
    """)
    
    conn.commit()
    conn.close()
    
    yield TEST_DB_PATH
    
    # Cleanup after tests
    try:
        TEST_DB_PATH.unlink(missing_ok=True)
    except OSError:
        pass

@pytest.fixture
async def setup_db(test_db, event_loop):
    """Setup database connection for tests"""
    # Configure database manager with test database
    db_manager.db_path = test_db  # test_db is already a Path object
    await db_manager.initialize()
    yield
    await db_manager.close()

@pytest.fixture
def client(setup_db) -> Generator:
    """
    Creates a test client for the FastAPI application.
    
    Returns:
        Generator: A TestClient instance for making requests to the API
    """
    with TestClient(app) as test_client:
        yield test_client

@pytest.mark.asyncio
async def test_scan_devices(client: TestClient):
    """
    Test the device scanning endpoint.
    
    This test requires a physical PASCO device nearby.
    """
    response = client.get("/api/devices")
    assert response.status_code == 200
    devices = response.json()
    assert isinstance(devices, list)
    
    # Store first device ID for subsequent tests
    if devices:
        test_data.device_id = devices[0]["id"]
        print(f"Found device: {devices[0]}")
    
    # Basic validation of device info
    for device in devices:
        assert "id" in device
        assert "name" in device
        assert "address" in device

@pytest.mark.asyncio
async def test_connect_device(client: TestClient):
    """
    Test connecting to a device.
    
    Requires a device ID from the scan test.
    """
    if not test_data.device_id:
        pytest.skip("No device found to connect to")
    
    response = client.post(f"/api/devices/{test_data.device_id}/connect")
    assert response.status_code == 200
    assert response.json()["success"] is True

@pytest.mark.asyncio
async def test_get_current_temperature(client: TestClient):
    """
    Test reading current temperature.
    
    Requires a connected device.
    """
    if not device_manager.connected_device:
        pytest.skip("No device connected")
    
    response = client.get("/api/temperature/current")
    assert response.status_code == 200
    data = response.json()
    assert "temperature" in data
    assert "timestamp" in data
    assert isinstance(data["temperature"], float)
    
    # Store current temperature for monitoring test
    test_data.target_temp = data["temperature"] + 1.0

@pytest.mark.asyncio
async def test_start_monitoring(client: TestClient):
    """
    Test starting temperature monitoring.
    
    Requires a connected device.
    Monitors temperature for 10 seconds to ensure proper operation.
    """
    if not device_manager.connected_device:
        pytest.skip("No device connected")
    
    settings = {
        "target_temperature": test_data.target_temp,
        "direction": "increases",
        "notifications_enabled": True,
        "voice_enabled": True
    }
    
    response = client.post("/api/monitoring/start", json=settings)
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert temperature_monitor.monitoring is True

    # Monitor for 10 seconds and check readings
    start_time = asyncio.get_event_loop().time()
    readings = []
    
    while (asyncio.get_event_loop().time() - start_time) < 10:
        response = client.get("/api/temperature/current")
        assert response.status_code == 200
        reading = response.json()
        readings.append(reading["temperature"])
        await asyncio.sleep(2)  # Sample every 2 seconds
    
    # Verify we got some readings
    assert len(readings) > 0, "No temperature readings recorded during monitoring"
    
    # Verify readings are within reasonable range (15-35°C)
    assert all(15 <= temp <= 35 for temp in readings), (
        f"Temperature readings outside expected range: {readings}"
    )
    
    # Verify readings are being recorded consistently
    assert len(readings) >= 4, (
        f"Not enough readings collected. Expected at least 4, got {len(readings)}"
    )
    
    # Verify the temperature values are numeric and reasonable
    first_temp = readings[0]
    max_deviation = 5.0  # Maximum expected temperature deviation in °C
    
    for temp in readings:
        assert isinstance(temp, float), f"Temperature reading not float: {temp}"
        assert abs(temp - first_temp) <= max_deviation, (
            f"Temperature deviation too large. First: {first_temp}°C, Current: {temp}°C"
        )

@pytest.mark.asyncio
async def test_stop_monitoring(client: TestClient):
    """
    Test stopping temperature monitoring.
    First starts monitoring, then verifies that stopping works properly.
    """
    if not device_manager.connected_device:
        pytest.skip("No device connected")
        
    # First start monitoring
    settings = {
        "target_temperature": test_data.target_temp,
        "direction": "increases",
        "notifications_enabled": True,
        "voice_enabled": True
    }
    
    start_response = client.post("/api/monitoring/start", json=settings)
    assert start_response.status_code == 200
    assert start_response.json()["success"] is True
    assert temperature_monitor.monitoring is True
    
    # Wait a bit to ensure monitoring is running and get initial reading count
    await asyncio.sleep(2)
    
    # Now test stopping
    stop_response = client.post("/api/monitoring/stop")
    assert stop_response.status_code == 200
    assert stop_response.json()["success"] is True
    assert temperature_monitor.monitoring is False

    # Verify monitoring has actually stopped by waiting and checking status
    await asyncio.sleep(2)
    assert not temperature_monitor.monitoring, "Monitoring did not stop properly"

    # Get the current run's readings before and after a delay
    async with db_manager.connection.execute(
        "SELECT COUNT(*) FROM temperature_logs WHERE run_id = ?",
        (temperature_monitor.current_run_id,)
    ) as cursor:
        initial_count = (await cursor.fetchone())[0]

    # Wait and check if any new readings were added
    await asyncio.sleep(3)
    
    async with db_manager.connection.execute(
        "SELECT COUNT(*) FROM temperature_logs WHERE run_id = ?",
        (temperature_monitor.current_run_id,)
    ) as cursor:
        final_count = (await cursor.fetchone())[0]

    assert initial_count == final_count, (
        f"Readings continued after monitoring was stopped. "
        f"Initial: {initial_count}, Final: {final_count}"
    )

@pytest.mark.asyncio
async def test_disconnect_device(client: TestClient):
    """
    Test disconnecting from device.
    
    Should be run last.
    """
    if not device_manager.connected_device:
        pytest.skip("No device connected")
    
    response = client.post("/api/devices/disconnect")
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert device_manager.connected_device is None

@pytest.mark.asyncio
async def test_notification_settings(client: TestClient):
    """
    Test getting and updating notification settings.
    """
    # Test getting settings
    response = client.get("/api/config/notifications")
    assert response.status_code == 200
    initial_settings = response.json()
    
    # Test updating settings
    new_settings = {
        "ntfy_enabled": not initial_settings["ntfy_enabled"],
        "voice_enabled": not initial_settings["voice_enabled"],
        "ntfy_topic": "test_topic"
    }
    
    response = client.post("/api/config/notifications", params=new_settings)
    assert response.status_code == 200
    assert response.json()["success"] is True
    
    # Verify settings were updated
    response = client.get("/api/config/notifications")
    assert response.status_code == 200
    updated_settings = response.json()
    assert updated_settings["ntfy_enabled"] == new_settings["ntfy_enabled"]
    assert updated_settings["voice_enabled"] == new_settings["voice_enabled"]
    assert updated_settings["ntfy_topic"] == new_settings["ntfy_topic"]