import pytest
import asyncio
import tempfile
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
import aiosqlite

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from database_manager import DatabaseManager
from config_manager import ConfigManager
from test_utils import MockPASCODevice


@pytest.fixture
def temp_db_path():
    """Create a temporary database file for testing."""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = f.name
    yield db_path
    # Cleanup
    if os.path.exists(db_path):
        os.unlink(db_path)


@pytest.fixture
async def db_manager(temp_db_path):
    """Create a DatabaseManager instance with temporary database."""
    from config_manager import DataRecordingConfig
    config = DataRecordingConfig(enabled=True, path=temp_db_path)
    manager = DatabaseManager(config)
    await manager.initialize()
    yield manager
    if manager.connection:
        await manager.connection.close()


@pytest.fixture
def temp_config_dir():
    """Create a temporary config directory for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def sample_config_dict():
    """Sample configuration dictionary for testing."""
    return {
        'data_recording': {
            'enabled': True,
            'path': 'test.db'
        },
        'ntfy': {
            'enabled': True,
            'server': 'https://ntfy.sh',
            'topic': 'test-topic',
            'tags': ['thermometer']
        },
        'voice': {
            'enabled': True
        },
        'display': {
            'maximized_font_size': '40vh'
        }
    }


@pytest.fixture
def config_manager(temp_config_dir, sample_config_dict):
    """Create a ConfigManager instance with temporary config."""
    config_file = temp_config_dir / "config.toml"
    
    # Write sample config to file
    import tomli_w
    with open(config_file, 'wb') as f:
        tomli_w.dump(sample_config_dict, f)
    
    return ConfigManager(str(config_file))


@pytest.fixture
def mock_pasco_device():
    """Create a MockPASCODevice instance for testing."""
    return MockPASCODevice("Test Device", "00:11:22:33:44:55")


@pytest.fixture
def mock_device_list():
    """Create a list of mock devices for multi-device testing."""
    return [
        MockPASCODevice("Sensor 1", "00:11:22:33:44:55"),
        MockPASCODevice("Sensor 2", "00:11:22:33:44:66")
    ]




@pytest.fixture
async def mock_http_client():
    """Mock HTTP client for notification testing."""
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.text = "OK"
    mock_client.post.return_value = mock_response
    return mock_client