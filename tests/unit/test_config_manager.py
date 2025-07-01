import pytest
import tempfile
import os
from pathlib import Path
import tomli_w

from config_manager import ConfigManager, NtfyConfig, VoiceConfig, DataRecordingConfig, DisplayConfig


class TestConfigManager:
    """Test cases for ConfigManager functionality."""

    def test_load_config_from_file(self, config_manager):
        """Test loading configuration from a TOML file."""
        assert config_manager.data_recording_config.path == 'test.db'
        assert config_manager.ntfy_config.server == 'https://ntfy.sh'
        assert config_manager.ntfy_config.topic == 'test-topic'
        assert config_manager.ntfy_config.enabled is True
        assert config_manager.ntfy_config.tags == ['thermometer']

    def test_missing_config_file_raises_exception(self, temp_config_dir):
        """Test that missing configuration file raises appropriate exception."""
        non_existent_path = temp_config_dir / "non_existent.toml"
        
        with pytest.raises(FileNotFoundError):
            ConfigManager(str(non_existent_path))

    def test_invalid_toml_syntax_raises_exception(self, temp_config_dir):
        """Test that invalid TOML syntax raises appropriate exception."""
        invalid_config_file = temp_config_dir / "invalid.toml"
        
        # Write invalid TOML content
        with open(invalid_config_file, 'w') as f:
            f.write("invalid toml content ][")
        
        with pytest.raises(Exception):  # TOML parsing error
            ConfigManager(str(invalid_config_file))

    def test_empty_config_file_with_defaults(self, temp_config_dir):
        """Test handling of empty configuration file uses defaults."""
        empty_config_file = temp_config_dir / "empty.toml"
        
        # Create empty file
        empty_config_file.touch()
        
        manager = ConfigManager(str(empty_config_file))
        
        # Should use default values
        assert manager.ntfy_config.enabled is False
        assert manager.ntfy_config.server == 'https://ntfy.sh'
        assert manager.voice_config.enabled is True
        assert manager.data_recording_config.enabled is True
        assert manager.data_recording_config.path == 'data/temperature_logs.db'

    def test_partial_config_with_defaults(self, temp_config_dir):
        """Test configuration with missing sections uses defaults gracefully."""
        partial_config = {
            'data_recording': {
                'path': 'partial.db'
            }
            # Missing ntfy and voice sections
        }
        
        config_file = temp_config_dir / "partial.toml"
        with open(config_file, 'wb') as f:
            tomli_w.dump(partial_config, f)
        
        manager = ConfigManager(str(config_file))
        
        assert manager.data_recording_config.path == 'partial.db'
        # Missing sections should use defaults
        assert manager.ntfy_config.enabled is False
        assert manager.voice_config.enabled is True

    def test_ntfy_config_from_dict(self):
        """Test NtfyConfig creation from dictionary."""
        ntfy_data = {
            'enabled': True,
            'server': 'https://custom.ntfy.sh',
            'topic': 'my-topic',
            'username': 'user',
            'password': 'pass',
            'priority': 'high',
            'tags': ['tag1', 'tag2']
        }
        
        config = NtfyConfig.from_dict(ntfy_data)
        
        assert config.enabled is True
        assert config.server == 'https://custom.ntfy.sh'
        assert config.topic == 'my-topic'
        assert config.username == 'user'
        assert config.password == 'pass'
        assert config.priority == 'high'
        assert config.tags == ['tag1', 'tag2']

    def test_ntfy_config_defaults(self):
        """Test NtfyConfig default values."""
        config = NtfyConfig.from_dict({})
        
        assert config.enabled is False
        assert config.server == 'https://ntfy.sh'
        assert config.topic == ''
        assert config.username is None
        assert config.password is None
        assert config.priority == 'default'
        assert config.tags == []

    def test_ntfy_config_tags_initialization(self):
        """Test that NtfyConfig properly initializes tags."""
        # Test with None tags
        config = NtfyConfig(
            enabled=True,
            server='https://ntfy.sh',
            topic='test',
            tags=None
        )
        assert config.tags == []
        
        # Test with provided tags
        config2 = NtfyConfig(
            enabled=True,
            server='https://ntfy.sh',
            topic='test',
            tags=['tag1', 'tag2']
        )
        assert config2.tags == ['tag1', 'tag2']

    def test_voice_config_from_dict(self):
        """Test VoiceConfig creation from dictionary."""
        voice_data = {'enabled': False}
        config = VoiceConfig.from_dict(voice_data)
        assert config.enabled is False
        
        # Test defaults
        config_default = VoiceConfig.from_dict({})
        assert config_default.enabled is True

    def test_data_recording_config_from_dict(self):
        """Test DataRecordingConfig creation from dictionary."""
        data = {
            'enabled': False,
            'path': 'custom/path.db'
        }
        
        config = DataRecordingConfig.from_dict(data)
        
        assert config.enabled is False
        assert config.path == 'custom/path.db'

    def test_data_recording_config_defaults(self):
        """Test DataRecordingConfig default values."""
        config = DataRecordingConfig.from_dict({})
        
        assert config.enabled is True
        assert config.path == 'data/temperature_logs.db'

    def test_display_config_defaults(self):
        """Test DisplayConfig default values."""
        config = DisplayConfig()
        assert config.maximized_font_size == "40vh"

    def test_display_config_from_file(self, temp_config_dir):
        """Test loading display configuration from file."""
        config_data = {
            'display': {
                'maximized_font_size': '50vh'
            }
        }
        
        config_file = temp_config_dir / "display_test.toml"
        with open(config_file, 'wb') as f:
            tomli_w.dump(config_data, f)
        
        manager = ConfigManager(str(config_file))
        
        assert manager.display_config.maximized_font_size == '50vh'

    def test_config_with_different_data_types(self, temp_config_dir):
        """Test configuration with various data types."""
        typed_config = {
            'ntfy': {
                'enabled': True,
                'server': 'https://example.com',
                'topic': 'test-topic',
                'priority': 'urgent',
                'tags': ['alert', 'temperature']
            },
            'data_recording': {
                'enabled': False,
                'path': '/custom/path/data.db'
            },
            'voice': {
                'enabled': False
            }
        }
        
        config_file = temp_config_dir / "typed.toml"
        with open(config_file, 'wb') as f:
            tomli_w.dump(typed_config, f)
        
        manager = ConfigManager(str(config_file))
        
        assert manager.ntfy_config.enabled is True
        assert manager.ntfy_config.server == 'https://example.com'
        assert manager.ntfy_config.tags == ['alert', 'temperature']
        assert manager.data_recording_config.enabled is False
        assert manager.data_recording_config.path == '/custom/path/data.db'
        assert manager.voice_config.enabled is False

    def test_config_path_handling(self, temp_config_dir):
        """Test that configuration file path is handled correctly."""
        config_file = temp_config_dir / "path_test.toml"
        config_file.touch()
        
        manager = ConfigManager(str(config_file))
        
        assert manager.config_path == config_file
        assert manager.config_path.exists()

    def test_raw_config_storage(self, config_manager):
        """Test that raw configuration is stored correctly."""
        assert isinstance(config_manager._raw_config, dict)
        assert 'data_recording' in config_manager._raw_config
        assert 'ntfy' in config_manager._raw_config

    def test_config_with_special_characters_in_values(self, temp_config_dir):
        """Test configuration values with special characters."""
        special_config = {
            'ntfy': {
                'enabled': True,
                'server': 'https://example.com/api?param=value&other=test',
                'topic': 'topic-with-unicode-°C',
                'username': 'user with spaces',
                'password': 'pass"with\'quotes'
            },
            'data_recording': {
                'path': '/path/with spaces/file.db'
            }
        }
        
        config_file = temp_config_dir / "special.toml"
        with open(config_file, 'wb') as f:
            tomli_w.dump(special_config, f)
        
        manager = ConfigManager(str(config_file))
        
        assert manager.ntfy_config.server == 'https://example.com/api?param=value&other=test'
        assert manager.ntfy_config.topic == 'topic-with-unicode-°C'
        assert manager.ntfy_config.username == 'user with spaces'
        assert manager.ntfy_config.password == 'pass"with\'quotes'
        assert manager.data_recording_config.path == '/path/with spaces/file.db'

    def test_config_reload_functionality(self, temp_config_dir):
        """Test that configuration can be reloaded by creating new manager."""
        config_file = temp_config_dir / "reload_test.toml"
        
        # Initial config
        initial_config = {
            'data_recording': {'path': 'initial.db'}
        }
        with open(config_file, 'wb') as f:
            tomli_w.dump(initial_config, f)
        
        manager = ConfigManager(str(config_file))
        assert manager.data_recording_config.path == 'initial.db'
        
        # Modify config file
        updated_config = {
            'data_recording': {'path': 'updated.db'}
        }
        with open(config_file, 'wb') as f:
            tomli_w.dump(updated_config, f)
        
        # Create new manager instance (simulating reload)
        new_manager = ConfigManager(str(config_file))
        assert new_manager.data_recording_config.path == 'updated.db'

    def test_config_manager_initialization_order(self, temp_config_dir):
        """Test that all configuration objects are properly initialized."""
        config_data = {
            'ntfy': {'enabled': True, 'topic': 'test'},
            'voice': {'enabled': False},
            'data_recording': {'enabled': True, 'path': 'test.db'},
            'display': {'maximized_font_size': '35vh'}
        }
        
        config_file = temp_config_dir / "init_test.toml"
        with open(config_file, 'wb') as f:
            tomli_w.dump(config_data, f)
        
        manager = ConfigManager(str(config_file))
        
        # All config objects should be initialized
        assert manager.ntfy_config is not None
        assert manager.voice_config is not None
        assert manager.data_recording_config is not None
        assert manager.display_config is not None
        
        # Verify values
        assert manager.ntfy_config.enabled is True
        assert manager.voice_config.enabled is False
        assert manager.data_recording_config.enabled is True
        assert manager.display_config.maximized_font_size == '35vh'