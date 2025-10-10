import pytest
import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from dataclasses import dataclass
from typing import Dict, Optional, Any

# Import the application state classes from state_manager
from state_manager import MultiSensorState, SensorManager, AlertManager


class TestMultiSensorState:
    """Test cases for multi-sensor state management."""

    def test_multi_sensor_state_initialization(self):
        """Test initialization of multi-sensor state."""
        state = MultiSensorState()
        
        assert state.sensors == {}
        assert state.current_temps == {}
        assert state.target_temps == {}
        assert state.sensor_names == {}
        assert state.last_updates == {}
        assert state.connection_states == {}
        assert state.active_runs == {}

    def test_add_sensor_to_state(self):
        """Test adding a sensor to the application state."""
        state = MultiSensorState()
        sensor_id = "sensor_1"
        sensor_name = "Primary Sensor"
        target_temp = 25.0
        
        state.add_sensor(sensor_id, sensor_name, target_temp)
        
        assert sensor_id in state.sensors
        assert state.sensor_names[sensor_id] == sensor_name
        assert state.target_temps[sensor_id] == target_temp
        assert state.connection_states[sensor_id] == "disconnected"
        assert sensor_id not in state.current_temps  # No temperature yet

    def test_update_sensor_temperature(self):
        """Test updating temperature for a specific sensor."""
        state = MultiSensorState()
        sensor_id = "sensor_1"
        state.add_sensor(sensor_id, "Test Sensor", 25.0)
        
        temperature = 23.5
        timestamp = datetime.now()
        
        state.update_temperature(sensor_id, temperature, timestamp)
        
        assert state.current_temps[sensor_id] == temperature
        assert state.last_updates[sensor_id] == timestamp

    def test_update_sensor_connection_state(self):
        """Test updating connection state for sensors."""
        state = MultiSensorState()
        sensor_id = "sensor_1"
        state.add_sensor(sensor_id, "Test Sensor", 25.0)
        
        # Test connection
        state.set_connection_state(sensor_id, "connected")
        assert state.connection_states[sensor_id] == "connected"
        assert state.is_sensor_connected(sensor_id) is True
        
        # Test disconnection
        state.set_connection_state(sensor_id, "disconnected")
        assert state.connection_states[sensor_id] == "disconnected"
        assert state.is_sensor_connected(sensor_id) is False

    def test_get_connected_sensors(self):
        """Test retrieving list of connected sensors."""
        state = MultiSensorState()
        
        # Add multiple sensors
        state.add_sensor("sensor_1", "Sensor 1", 25.0)
        state.add_sensor("sensor_2", "Sensor 2", 30.0)
        state.add_sensor("sensor_3", "Sensor 3", 28.0)
        
        # Connect some sensors
        state.set_connection_state("sensor_1", "connected")
        state.set_connection_state("sensor_2", "connected")
        state.set_connection_state("sensor_3", "disconnected")
        
        connected = state.get_connected_sensors()
        
        assert len(connected) == 2
        assert "sensor_1" in connected
        assert "sensor_2" in connected
        assert "sensor_3" not in connected

    def test_sensor_run_management(self):
        """Test managing monitoring runs for individual sensors."""
        state = MultiSensorState()
        sensor_id = "sensor_1"
        state.add_sensor(sensor_id, "Test Sensor", 25.0)
        
        run_id = 123
        
        # Start run for sensor
        state.start_sensor_run(sensor_id, run_id)
        assert state.active_runs[sensor_id] == run_id
        assert state.is_sensor_running(sensor_id) is True
        
        # Stop run for sensor
        state.stop_sensor_run(sensor_id)
        assert sensor_id not in state.active_runs
        assert state.is_sensor_running(sensor_id) is False

    def test_get_all_current_temperatures(self):
        """Test retrieving current temperatures for all sensors."""
        state = MultiSensorState()
        
        # Add sensors with temperatures
        state.add_sensor("sensor_1", "Sensor 1", 25.0)
        state.add_sensor("sensor_2", "Sensor 2", 30.0)
        
        now = datetime.now()
        state.update_temperature("sensor_1", 23.5, now)
        state.update_temperature("sensor_2", 28.2, now)
        
        temps = state.get_all_current_temperatures()
        
        assert len(temps) == 2
        assert temps["sensor_1"] == 23.5
        assert temps["sensor_2"] == 28.2

    def test_sensor_state_serialization(self):
        """Test serializing sensor state for API responses."""
        state = MultiSensorState()
        sensor_id = "sensor_1"
        
        state.add_sensor(sensor_id, "Primary Sensor", 25.0)
        state.set_connection_state(sensor_id, "connected")
        state.update_temperature(sensor_id, 23.5, datetime.now())
        state.start_sensor_run(sensor_id, 123)
        
        serialized = state.serialize_sensor_state(sensor_id)
        
        expected_keys = {
            'sensor_id', 'name', 'current_temp', 'target_temp',
            'connection_state', 'is_running', 'last_update', 'run_id'
        }
        
        assert set(serialized.keys()) == expected_keys
        assert serialized['sensor_id'] == sensor_id
        assert serialized['name'] == "Primary Sensor"
        assert serialized['current_temp'] == 23.5
        assert serialized['target_temp'] == 25.0
        assert serialized['connection_state'] == "connected"
        assert serialized['is_running'] is True
        assert serialized['run_id'] == 123

    def test_remove_sensor_from_state(self):
        """Test removing a sensor from application state."""
        state = MultiSensorState()
        sensor_id = "sensor_1"
        
        state.add_sensor(sensor_id, "Test Sensor", 25.0)
        state.set_connection_state(sensor_id, "connected")
        state.update_temperature(sensor_id, 23.5, datetime.now())
        state.start_sensor_run(sensor_id, 123)
        
        # Remove sensor
        state.remove_sensor(sensor_id)
        
        # Verify all traces are removed
        assert sensor_id not in state.sensors
        assert sensor_id not in state.sensor_names
        assert sensor_id not in state.current_temps
        assert sensor_id not in state.target_temps
        assert sensor_id not in state.last_updates
        assert sensor_id not in state.connection_states
        assert sensor_id not in state.active_runs


class TestSensorManager:
    """Test cases for sensor device management."""

    @pytest.fixture
    def mock_sensors(self):
        """Create mock sensor devices for testing."""
        sensor1 = AsyncMock()
        sensor1.name = "Sensor 1"
        sensor1.address = "00:11:22:33:44:55"
        sensor1.connected = False
        
        sensor2 = AsyncMock()
        sensor2.name = "Sensor 2"
        sensor2.address = "00:11:22:33:44:66"
        sensor2.connected = False
        
        return {"sensor_1": sensor1, "sensor_2": sensor2}

    async def test_sensor_manager_initialization(self):
        """Test SensorManager initialization."""
        manager = SensorManager()
        
        assert manager.sensors == {}
        assert manager.state is not None
        assert isinstance(manager.state, MultiSensorState)

    async def test_discover_multiple_sensors(self, mock_sensors):
        """Test discovering multiple PASCO sensors."""
        manager = SensorManager()
        
        with patch('asyncpascodevice.AsyncPASCODevice.scan') as mock_scan:
            mock_scan.return_value = list(mock_sensors.values())
            
            discovered = await manager.discover_sensors()
            
            assert len(discovered) == 2
            mock_scan.assert_called_once()

    async def test_connect_specific_sensors(self, mock_sensors):
        """Test connecting to specific sensors by ID."""
        manager = SensorManager()
        sensor_ids = ["sensor_1", "sensor_2"]
        
        # Mock successful connections
        for sensor in mock_sensors.values():
            sensor.connect = AsyncMock(return_value=True)
            sensor.connected = True
        
        with patch.object(manager, 'discover_sensors', return_value=list(mock_sensors.values())):
            results = await manager.connect_sensors(sensor_ids)
            
            assert len(results) == 2
            assert all(result['success'] for result in results)
            
            # Verify sensors are added to state
            for sensor_id in sensor_ids:
                assert manager.state.is_sensor_connected(sensor_id)

    async def test_connect_sensor_failure_handling(self, mock_sensors):
        """Test handling of sensor connection failures."""
        manager = SensorManager()
        
        # Mock connection failure
        sensor = list(mock_sensors.values())[0]
        sensor.connect = AsyncMock(side_effect=Exception("Connection failed"))
        
        with patch.object(manager, 'discover_sensors', return_value=[sensor]):
            results = await manager.connect_sensors(["sensor_1"])
            
            assert len(results) == 1
            assert results[0]['success'] is False
            assert "Connection failed" in results[0]['error']

    async def test_concurrent_sensor_monitoring(self, mock_sensors):
        """Test monitoring multiple sensors concurrently."""
        manager = SensorManager()
        
        # Setup connected sensors
        for sensor_id, sensor in mock_sensors.items():
            sensor.connected = True
            sensor.async_read_data = AsyncMock(return_value=25.0 + float(sensor_id[-1]))
            manager.sensors[sensor_id] = sensor
            manager.state.add_sensor(sensor_id, f"Sensor {sensor_id[-1]}", 25.0)
            manager.state.set_connection_state(sensor_id, "connected")
        
        # Start monitoring
        await manager.read_all_temperatures()
        
        # Verify temperatures were read and updated
        temps = manager.state.get_all_current_temperatures()
        assert len(temps) == 2
        assert "sensor_1" in temps
        assert "sensor_2" in temps
        
        # Verify async_read_data was called for each sensor
        for sensor in mock_sensors.values():
            sensor.async_read_data.assert_called_once_with('Temperature')

    async def test_sensor_disconnection_handling(self, mock_sensors):
        """Test handling sensor disconnections during monitoring."""
        manager = SensorManager()
        sensor = list(mock_sensors.values())[0]
        sensor_id = "sensor_1"
        
        # Setup connected sensor
        sensor.connected = True
        sensor.async_read_data = AsyncMock(side_effect=Exception("Device disconnected"))
        manager.sensors[sensor_id] = sensor
        manager.state.add_sensor(sensor_id, "Test Sensor", 25.0)
        manager.state.set_connection_state(sensor_id, "connected")
        
        # Attempt to read temperature
        await manager.read_sensor_temperature(sensor_id)
        
        # Verify sensor is marked as disconnected
        assert not manager.state.is_sensor_connected(sensor_id)

    async def test_sensor_reconnection_logic(self, mock_sensors):
        """Test automatic sensor reconnection attempts."""
        manager = SensorManager()
        sensor = list(mock_sensors.values())[0]
        sensor_id = "sensor_1"
        
        # Setup disconnected sensor
        sensor.connected = False
        sensor.connect = AsyncMock(return_value=True)
        manager.sensors[sensor_id] = sensor
        manager.state.add_sensor(sensor_id, "Test Sensor", 25.0)
        manager.state.set_connection_state(sensor_id, "disconnected")
        
        # Attempt reconnection
        success = await manager.reconnect_sensor(sensor_id)
        
        assert success is True
        assert manager.state.is_sensor_connected(sensor_id)
        sensor.connect.assert_called_once()

    async def test_disconnect_all_sensors(self, mock_sensors):
        """Test disconnecting all sensors cleanly."""
        manager = SensorManager()
        
        # Setup multiple connected sensors
        for sensor_id, sensor in mock_sensors.items():
            sensor.connected = True
            sensor.disconnect = AsyncMock()
            manager.sensors[sensor_id] = sensor
            manager.state.add_sensor(sensor_id, f"Sensor {sensor_id[-1]}", 25.0)
            manager.state.set_connection_state(sensor_id, "connected")
        
        # Disconnect all
        await manager.disconnect_all_sensors()
        
        # Verify all sensors are disconnected
        for sensor_id in mock_sensors.keys():
            assert not manager.state.is_sensor_connected(sensor_id)
        
        # Verify disconnect was called on each sensor
        for sensor in mock_sensors.values():
            sensor.disconnect.assert_called_once()


class TestAlertManager:
    """Test cases for multi-sensor alert management."""

    def test_alert_manager_initialization(self):
        """Test AlertManager initialization."""
        manager = AlertManager()
        
        assert manager.active_alerts == {}
        assert manager.differential_alert_active is False

    def test_single_sensor_temperature_alert(self):
        """Test temperature alerts for individual sensors."""
        manager = AlertManager()
        sensor_id = "sensor_1"
        
        # Test temperature above target
        alert = manager.check_sensor_alert(
            sensor_id=sensor_id,
            current_temp=28.0,
            target_temp=25.0,
            threshold=2.0,
            direction="heating"
        )
        
        assert alert is not None
        assert alert['type'] == 'temperature_reached'
        assert alert['sensor_id'] == sensor_id
        assert alert['current_temp'] == 28.0

    def test_differential_alert_between_sensors(self):
        """Test alerts when sensors have large temperature differences."""
        manager = AlertManager()
        
        temps = {
            "sensor_1": 25.0,
            "sensor_2": 35.0  # 10 degree difference
        }
        
        alert = manager.check_differential_alert(
            temperatures=temps,
            max_difference=5.0
        )
        
        assert alert is not None
        assert alert['type'] == 'differential_alert'
        assert alert['difference'] == 10.0
        assert alert['max_allowed'] == 5.0

    def test_alert_cooldown_period(self):
        """Test alert cooldown to prevent spam."""
        manager = AlertManager()
        sensor_id = "sensor_1"
        
        # First alert should trigger
        alert1 = manager.check_sensor_alert(
            sensor_id, 28.0, 25.0, 2.0, "heating"
        )
        assert alert1 is not None
        
        # Second alert within cooldown should not trigger
        alert2 = manager.check_sensor_alert(
            sensor_id, 29.0, 25.0, 2.0, "heating"
        )
        assert alert2 is None  # Should be suppressed

    def test_clear_sensor_alerts(self):
        """Test clearing alerts for specific sensors."""
        manager = AlertManager()
        sensor_id = "sensor_1"
        
        # Trigger alert
        manager.check_sensor_alert(sensor_id, 28.0, 25.0, 2.0, "heating")
        assert sensor_id in manager.active_alerts
        
        # Clear alerts
        manager.clear_sensor_alerts(sensor_id)
        assert sensor_id not in manager.active_alerts

    def test_alert_priority_levels(self):
        """Test different alert priority levels."""
        manager = AlertManager()
        
        # High priority alert (large temperature difference - 5x threshold)
        high_alert = manager.check_sensor_alert(
            "sensor_1", 35.0, 25.0, 2.0, "heating"  # 10°C diff, 5x threshold
        )
        
        # Medium priority alert (2x threshold)
        medium_alert = manager.check_sensor_alert(
            "sensor_2", 29.0, 25.0, 2.0, "heating"  # 4°C diff, 2x threshold
        )
        
        # Low alert at threshold
        low_alert = manager.check_sensor_alert(
            "sensor_3", 27.0, 25.0, 2.0, "heating"  # 2°C diff, exactly at threshold
        )
        
        assert high_alert['priority'] == 'high'
        assert medium_alert['priority'] == 'medium'
        assert low_alert['priority'] == 'medium'  # Default for threshold breaches