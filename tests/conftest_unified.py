"""Pytest configuration for unified system tests."""
import pytest
import asyncio
from datetime import datetime
from unified_state import UnifiedSensorState, SensorConfig, SensorData


@pytest.fixture
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def unified_state():
    """Create a fresh unified state for testing."""
    return UnifiedSensorState()


@pytest.fixture
def sample_sensor_config():
    """Create sample sensor configuration."""
    return SensorConfig(
        min_temp=20.0,
        max_temp=25.0,
        alert_enabled=True,
        alert_cooldown_minutes=5
    )


@pytest.fixture
def sample_sensor_data():
    """Create sample sensor data."""
    config = SensorConfig(
        min_temp=20.0,
        max_temp=25.0,
        alert_enabled=True
    )
    
    return SensorData(
        id="test_sensor",
        name="Test Sensor",
        temperature=23.5,
        last_update=datetime.now(),
        connected=True,
        config=config
    )


@pytest.fixture
def dual_sensor_state():
    """Create state with dual sensors for testing."""
    state = UnifiedSensorState()
    
    config1 = SensorConfig(min_temp=20.0, max_temp=25.0)
    config2 = SensorConfig(min_temp=22.0, max_temp=24.0)
    
    state.add_sensor("sensor_1", "Primary Sensor", config1)
    state.add_sensor("sensor_2", "Secondary Sensor", config2)
    
    return state