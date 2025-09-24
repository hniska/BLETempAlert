"""Unified state management for temperature monitoring application."""
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from enum import Enum
import json


class AlertType(Enum):
    """Types of alerts that can be triggered."""
    TEMPERATURE_HIGH = "temperature_high"
    TEMPERATURE_LOW = "temperature_low"
    CONNECTION_LOST = "connection_lost"
    SENSOR_ERROR = "sensor_error"


@dataclass
class SensorConfig:
    """Configuration for a single sensor."""
    min_temp: float = 20.0
    max_temp: float = 25.0
    alert_enabled: bool = True
    alert_cooldown_minutes: int = 5
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SensorConfig':
        """Create SensorConfig from dictionary."""
        return cls(
            min_temp=float(data.get('min_temp', 20.0)),
            max_temp=float(data.get('max_temp', 25.0)),
            alert_enabled=bool(data.get('alert_enabled', True)),
            alert_cooldown_minutes=int(data.get('alert_cooldown_minutes', 5))
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


@dataclass
class SensorData:
    """Data for a single sensor."""
    id: str
    name: str
    temperature: Optional[float] = None
    last_update: Optional[datetime] = None
    connected: bool = False
    config: SensorConfig = None
    error: Optional[Dict[str, Any]] = None
    device: Optional[Any] = None  # Store actual device instance (real or mock)
    
    def __post_init__(self):
        """Initialize default config if not provided."""
        if self.config is None:
            self.config = SensorConfig()
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SensorData':
        """Create SensorData from dictionary."""
        config_data = data.get('config', {})
        config = SensorConfig.from_dict(config_data)
        
        last_update = data.get('last_update')
        if isinstance(last_update, str):
            last_update = datetime.fromisoformat(last_update)
        
        return cls(
            id=data['id'],
            name=data['name'],
            temperature=data.get('temperature'),
            last_update=last_update,
            connected=data.get('connected', False),
            config=config,
            error=data.get('error')
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        result = asdict(self)
        if self.last_update:
            result['last_update'] = self.last_update.isoformat()
        return result
    
    def is_temperature_in_range(self) -> bool:
        """Check if current temperature is within configured range."""
        if self.temperature is None or not self.config.alert_enabled:
            return True
        return self.config.min_temp <= self.temperature <= self.config.max_temp


@dataclass
class Alert:
    """Represents an active alert."""
    sensor_id: str
    alert_type: AlertType
    message: str
    value: Optional[float] = None
    threshold: Optional[float] = None
    timestamp: datetime = None
    is_active: bool = True
    
    def __post_init__(self):
        """Set timestamp if not provided."""
        if self.timestamp is None:
            self.timestamp = datetime.now()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        result = asdict(self)
        result['alert_type'] = self.alert_type.value
        result['timestamp'] = self.timestamp.isoformat()
        return result


class AlertState:
    """Manages alert state and cooldowns."""
    
    def __init__(self):
        self.active_alerts: Dict[str, Alert] = {}  # alert_key -> Alert
        self.cooldowns: Dict[str, datetime] = {}  # alert_key -> expire_time
    
    def _get_alert_key(self, sensor_id: str, alert_type: AlertType) -> str:
        """Generate unique key for alert."""
        return f"{sensor_id}_{alert_type.value}"
    
    def can_create_alert(self, sensor_id: str, alert_type: AlertType) -> bool:
        """Check if alert can be created (not in cooldown)."""
        alert_key = self._get_alert_key(sensor_id, alert_type)
        
        if alert_key in self.cooldowns:
            return datetime.now() > self.cooldowns[alert_key]
        
        return True
    
    def create_alert(self, sensor_id: str, alert_type: AlertType, 
                    message: str, value: Optional[float] = None,
                    threshold: Optional[float] = None,
                    cooldown_minutes: int = 5) -> Alert:
        """Create new alert if not in cooldown."""
        if not self.can_create_alert(sensor_id, alert_type):
            return None
        
        alert_key = self._get_alert_key(sensor_id, alert_type)
        
        alert = Alert(
            sensor_id=sensor_id,
            alert_type=alert_type,
            message=message,
            value=value,
            threshold=threshold
        )
        
        self.active_alerts[alert_key] = alert
        self.cooldowns[alert_key] = datetime.now() + timedelta(minutes=cooldown_minutes)
        
        return alert
    
    def clear_alert(self, sensor_id: str, alert_type: AlertType):
        """Clear specific alert."""
        alert_key = self._get_alert_key(sensor_id, alert_type)
        self.active_alerts.pop(alert_key, None)
    
    def clear_sensor_alerts(self, sensor_id: str):
        """Clear all alerts for a sensor."""
        to_remove = [key for key in self.active_alerts.keys() 
                    if key.startswith(f"{sensor_id}_")]
        for key in to_remove:
            del self.active_alerts[key]
    
    def get_active_alerts(self) -> List[Alert]:
        """Get all active alerts."""
        return list(self.active_alerts.values())
    
    def get_sensor_alerts(self, sensor_id: str) -> List[Alert]:
        """Get active alerts for specific sensor."""
        return [alert for alert in self.active_alerts.values() 
                if alert.sensor_id == sensor_id]
    
    def has_active_alerts(self) -> bool:
        """Check if any alerts are active."""
        return len(self.active_alerts) > 0
    
    def clear_cooldown(self, sensor_id: str, alert_type: AlertType):
        """Clear cooldown for testing purposes."""
        alert_key = self._get_alert_key(sensor_id, alert_type)
        self.cooldowns.pop(alert_key, None)


class UnifiedSensorState:
    """Unified state management for single or multiple sensors."""
    
    def __init__(self):
        self.sensors: Dict[str, SensorData] = {}
        self.alerts = AlertState()
        self.lock = asyncio.Lock()
        self._observers: List[callable] = []
    
    def add_observer(self, callback: callable):
        """Add observer for state changes."""
        self._observers.append(callback)
    
    def remove_observer(self, callback: callable):
        """Remove observer."""
        if callback in self._observers:
            self._observers.remove(callback)
    
    def _notify_observers(self, event_type: str, sensor_id: str = None, data: Any = None):
        """Notify all observers of state change."""
        for observer in self._observers:
            try:
                if asyncio.iscoroutinefunction(observer):
                    # If we're in an async context, schedule the coroutine
                    try:
                        loop = asyncio.get_running_loop()
                        loop.create_task(observer(event_type, sensor_id, data))
                    except RuntimeError:
                        # No running loop, skip async observers
                        pass
                else:
                    observer(event_type, sensor_id, data)
            except Exception as e:
                # Log error but don't break other observers
                print(f"Observer error: {e}")
    
    def add_sensor(self, sensor_id: str, name: str, config: Optional[SensorConfig] = None) -> SensorData:
        """Add new sensor."""
        if config is None:
            config = SensorConfig()
        
        sensor_data = SensorData(
            id=sensor_id,
            name=name,
            config=config
        )
        
        self.sensors[sensor_id] = sensor_data
        self._notify_observers('sensor_added', sensor_id, sensor_data)
        
        return sensor_data
    
    def remove_sensor(self, sensor_id: str):
        """Remove sensor and clear its alerts."""
        if sensor_id in self.sensors:
            del self.sensors[sensor_id]
            self.alerts.clear_sensor_alerts(sensor_id)
            self._notify_observers('sensor_removed', sensor_id)
    
    def get_sensor(self, sensor_id: str) -> Optional[SensorData]:
        """Get sensor data."""
        return self.sensors.get(sensor_id)
    
    def get_sensor_count(self) -> int:
        """Get number of configured sensors."""
        return len(self.sensors)
    
    def get_all_sensors(self) -> Dict[str, SensorData]:
        """Get all sensor data."""
        return self.sensors.copy()
    
    async def update_temperature(self, sensor_id: str, temperature: float):
        """Update sensor temperature."""
        async with self.lock:
            if sensor_id not in self.sensors:
                raise KeyError(f"Sensor {sensor_id} not found")
            
            sensor = self.sensors[sensor_id]
            sensor.temperature = temperature
            sensor.last_update = datetime.now()
            sensor.connected = True
            sensor.error = None
            
            # Check for alerts
            await self._check_alerts(sensor)
            
            self._notify_observers('temperature_updated', sensor_id, {
                'temperature': temperature
            })
    
    async def _check_alerts(self, sensor: SensorData):
        """Check and create alerts for sensor."""
        if not sensor.config.alert_enabled:
            return
        
        # Temperature alerts
        if sensor.temperature is not None:
            if sensor.temperature > sensor.config.max_temp:
                self.alerts.create_alert(
                    sensor.id,
                    AlertType.TEMPERATURE_HIGH,
                    f"Temperature too high: {sensor.temperature:.1f}°C (max: {sensor.config.max_temp:.1f}°C)",
                    value=sensor.temperature,
                    threshold=sensor.config.max_temp,
                    cooldown_minutes=sensor.config.alert_cooldown_minutes
                )
            elif sensor.temperature < sensor.config.min_temp:
                self.alerts.create_alert(
                    sensor.id,
                    AlertType.TEMPERATURE_LOW,
                    f"Temperature too low: {sensor.temperature:.1f}°C (min: {sensor.config.min_temp:.1f}°C)",
                    value=sensor.temperature,
                    threshold=sensor.config.min_temp,
                    cooldown_minutes=sensor.config.alert_cooldown_minutes
                )
    
    def set_sensor_connection(self, sensor_id: str, connected: bool, error: Optional[Dict] = None):
        """Update sensor connection state."""
        if sensor_id not in self.sensors:
            raise KeyError(f"Sensor {sensor_id} not found")
        
        sensor = self.sensors[sensor_id]
        was_connected = sensor.connected
        sensor.connected = connected
        sensor.error = error
        
        if not connected and was_connected:
            # Connection lost
            self.alerts.create_alert(
                sensor_id,
                AlertType.CONNECTION_LOST,
                f"Connection lost to {sensor.name}",
                cooldown_minutes=sensor.config.alert_cooldown_minutes
            )
        elif connected and not was_connected:
            # Connection restored
            self.alerts.clear_alert(sensor_id, AlertType.CONNECTION_LOST)
        
        self._notify_observers('connection_changed', sensor_id, {
            'connected': connected,
            'error': error
        })
    
    def set_sensor_device(self, sensor_id: str, device: Any):
        """Store device instance for sensor (real or mock)."""
        if sensor_id not in self.sensors:
            raise KeyError(f"Sensor {sensor_id} not found")
        
        sensor = self.sensors[sensor_id]
        sensor.device = device
        
        self._notify_observers('device_connected', sensor_id, {
            'device_type': type(device).__name__
        })
    
    def update_sensor_config(self, sensor_id: str, config_data: Dict[str, Any]):
        """Update sensor configuration."""
        if sensor_id not in self.sensors:
            raise KeyError(f"Sensor {sensor_id} not found")
        
        sensor = self.sensors[sensor_id]
        # Update existing config with new values
        for key, value in config_data.items():
            if hasattr(sensor.config, key):
                setattr(sensor.config, key, value)
        
        self._notify_observers('config_updated', sensor_id, config_data)
    
    def has_active_alerts(self) -> bool:
        """Check if any alerts are active."""
        return self.alerts.has_active_alerts()
    
    def get_active_alerts(self) -> List[Alert]:
        """Get all active alerts."""
        return self.alerts.get_active_alerts()
    
    def get_alert_for_sensor(self, sensor_id: str) -> List[Alert]:
        """Get alerts for specific sensor."""
        return self.alerts.get_sensor_alerts(sensor_id)
    
    def clear_alert(self, sensor_id: str, alert_type: AlertType):
        """Clear specific alert for sensor."""
        self.alerts.clear_alert(sensor_id, alert_type)
        self._notify_observers('alert_cleared', sensor_id, {'alert_type': alert_type.value})
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize state to dictionary."""
        return {
            'sensors': {sid: sensor.to_dict() for sid, sensor in self.sensors.items()},
            'alerts': [alert.to_dict() for alert in self.alerts.get_active_alerts()],
            'timestamp': datetime.now().isoformat()
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'UnifiedSensorState':
        """Deserialize state from dictionary."""
        state = cls()
        
        # Restore sensors
        for sensor_id, sensor_data in data.get('sensors', {}).items():
            sensor = SensorData.from_dict(sensor_data)
            state.sensors[sensor_id] = sensor
        
        return state
    
    def get_summary(self) -> Dict[str, Any]:
        """Get summary of current state."""
        connected_count = sum(1 for s in self.sensors.values() if s.connected)
        alert_count = len(self.alerts.get_active_alerts())
        
        return {
            'sensor_count': len(self.sensors),
            'connected_count': connected_count,
            'alert_count': alert_count,
            'last_update': max((s.last_update for s in self.sensors.values() if s.last_update), 
                              default=None)
        }