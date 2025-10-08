from dataclasses import dataclass
from typing import List, Optional
import sys
from pathlib import Path
import tomli_w

# Handle TOML import based on Python version
if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

@dataclass
class VoiceConfig:
    """Configuration for voice notifications"""
    enabled: bool = True

    @classmethod
    def from_dict(cls, data: dict) -> 'VoiceConfig':
        """Create VoiceConfig from dictionary
        
        Args:
            data: Dictionary containing voice configuration
            
        Returns:
            VoiceConfig: Initialized configuration object
        """
        return cls(
            enabled=data.get('enabled', True)
        )

@dataclass
class NtfyConfig:
    """Configuration for ntfy notifications"""
    enabled: bool
    server: str
    topic: str
    username: Optional[str] = None
    password: Optional[str] = None
    priority: str = "default"
    tags: List[str] = None
    
    def __post_init__(self):
        """Initialize tags as empty list if None"""
        if self.tags is None:
            self.tags = []

    @classmethod
    def from_dict(cls, data: dict) -> 'NtfyConfig':
        """Create NtfyConfig from dictionary"""
        return cls(
            enabled=data.get('enabled', False),
            server=data.get('server', 'https://ntfy.sh'),
            topic=data.get('topic', ''),
            username=data.get('username'),
            password=data.get('password'),
            priority=data.get('priority', 'default'),
            tags=data.get('tags', [])
        )

@dataclass
class DataRecordingConfig:  # Changed from DatabaseConfig
    """Configuration for temperature data recording"""
    enabled: bool
    path: str = "data/temperature_logs.db"

    @classmethod
    def from_dict(cls, data: dict) -> 'DataRecordingConfig':
        """Create DataRecordingConfig from dictionary"""
        return cls(
            enabled=data.get('enabled', True),
            path=data.get('path', 'data/temperature_logs.db')
        )

@dataclass
class DisplayConfig:
    """Display configuration settings"""
    maximized_font_size: str = "40vh"  # Default if not specified in config

@dataclass
class ThresholdConfig:
    """Configuration for notification thresholds"""
    target_reached: float = 0.5
    approaching: float = 2.0
    exceeded: float = 2.0
    alert_threshold: float = 2.0
    differential: float = 5.0

    @classmethod
    def from_dict(cls, data: dict) -> 'ThresholdConfig':
        """Create ThresholdConfig from dictionary"""
        return cls(
            target_reached=data.get('target_reached', 0.5),
            approaching=data.get('approaching', 2.0),
            exceeded=data.get('exceeded', 2.0),
            alert_threshold=data.get('alert_threshold', 2.0),
            differential=data.get('differential', 5.0)
        )

@dataclass
class AudioConfig:
    """Audio configuration"""
    approaching_sound: str = "rooster.mp3"
    target_sound: str = "alarm.mp3"

    @classmethod
    def from_dict(cls, data: dict) -> 'AudioConfig':
        """Create AudioConfig from dictionary"""
        return cls(
            approaching_sound=data.get('approaching_sound', 'rooster.mp3'),
            target_sound=data.get('target_sound', 'alarm.mp3')
        )

class ConfigManager:
    """Manages application configuration using TOML format"""
    
    def __init__(self, config_path: str = "config/config.toml"):
        """Initialize configuration manager

        Args:
            config_path: Path to TOML configuration file

        Raises:
            FileNotFoundError: If configuration file doesn't exist
        """
        self.config_path = Path(config_path)
        self.ntfy_config: Optional[NtfyConfig] = None
        self.voice_config: Optional[VoiceConfig] = None
        self.data_recording_config: Optional[DataRecordingConfig] = None  # Changed from database_config
        self._raw_config: dict = {}  # Store the raw config
        self._load_config()

        # Add display and threshold configs
        self.display_config = self._load_display_config()
        self.threshold_config = self._load_threshold_config()
        self.audio_config = self._load_audio_config()
        
    def _load_config(self) -> None:
        """Load configuration from TOML file
        
        Raises:
            FileNotFoundError: If configuration file doesn't exist
            tomllib.TOMLDecodeError: If TOML file is invalid
        """
        if not self.config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {self.config_path}")
            
        with open(self.config_path, "rb") as f:
            self._raw_config = tomllib.load(f)
            
        self.ntfy_config = NtfyConfig.from_dict(self._raw_config.get('ntfy', {}))
        self.voice_config = VoiceConfig.from_dict(self._raw_config.get('voice', {}))
        self.data_recording_config = DataRecordingConfig.from_dict(
            self._raw_config.get('data_recording', {})  # Changed from database
        )

    def _load_display_config(self) -> DisplayConfig:
        """Load display configuration from config file"""
        display_config = self._raw_config.get('display', {})
        return DisplayConfig(
            maximized_font_size=display_config.get('maximized_font_size', "40vh")
        )

    def _load_threshold_config(self) -> ThresholdConfig:
        """Load threshold configuration from config file"""
        threshold_config = self._raw_config.get('thresholds', {})
        return ThresholdConfig.from_dict(threshold_config)

    def _load_audio_config(self) -> AudioConfig:
        """Load audio configuration from config file"""
        audio_config = self._raw_config.get('audio', {})
        return AudioConfig.from_dict(audio_config)

    def update_ntfy_config(self, **kwargs) -> None:
        """Update ntfy configuration with provided values
        
        Args:
            **kwargs: Key-value pairs to update in ntfy config
            
        Example:
            update_ntfy_config(enabled=True, topic="new_topic")
        """
        # Update the NtfyConfig object
        for key, value in kwargs.items():
            if hasattr(self.ntfy_config, key):
                setattr(self.ntfy_config, key, value)
        
        # Update the raw config
        if 'ntfy' not in self._raw_config:
            self._raw_config['ntfy'] = {}
        self._raw_config['ntfy'].update(kwargs)
        
        # Save to file
        with open(self.config_path, "wb") as f:
            tomli_w.dump(self._raw_config, f)

    def update_voice_config(self, enabled: bool) -> None:
        """Update voice configuration
        
        Args:
            enabled: Whether voice notifications should be enabled
        """
        self.voice_config.enabled = enabled
        
        # Update the raw config
        if 'voice' not in self._raw_config:
            self._raw_config['voice'] = {}
        self._raw_config['voice']['enabled'] = enabled
        
        # Save to file
        with open(self.config_path, "wb") as f:
            tomli_w.dump(self._raw_config, f)

    def update_data_recording_config(self, enabled: bool) -> None:  # Changed from update_database_config
        """Update temperature data recording configuration
        
        Args:
            enabled: Whether temperature recording should be enabled
        """
        self.data_recording_config.enabled = enabled
        
        # Update the raw config
        if 'data_recording' not in self._raw_config:
            self._raw_config['data_recording'] = {}
        self._raw_config['data_recording']['enabled'] = enabled
        
        # Save to file
        with open(self.config_path, "wb") as f:
            tomli_w.dump(self._raw_config, f)
