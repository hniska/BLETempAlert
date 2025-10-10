import asyncio
from asyncio import Lock
from dataclasses import dataclass
from typing import Optional, List, Dict, Any
from collections import deque
from datetime import datetime
import logging

from config_manager import ConfigManager
from notification_manager import NotificationManager
from database_manager import DatabaseManager
from device_utils import DeviceClass, safe_connect

logger = logging.getLogger(__name__)


@dataclass
class AppState:
    """Thread-safe application application state"""
    def __init__(self):
        # Core monitoring state
        self.monitoring: bool = False
        self.found_devices: List[Any] = []
        self.error_message: Optional[str] = None
        self.lock: Lock = Lock()
        self.active_tasks: set = set()
        self._shutdown_event = asyncio.Event()

        # Use MultiSensorState for all sensor management (unified approach)
        self.sensor_state = MultiSensorState()

        # Backward compatibility: store device info for single sensor mode
        self.connected_device_name: Optional[str] = None
        self.connected_device_index: Optional[int] = None

        # Rolling buffer for main sensor (backward compatibility)
        self.temperature_data: deque = deque(maxlen=3600)
        self.timestamp_data: deque = deque(maxlen=3600)

        # Initialize managers in correct order with logging
        logger.info("Initializing config manager")
        self.config_manager = ConfigManager()
        logger.info(f"Ntfy config: {self.config_manager.ntfy_config}")

        logger.info("Initializing notification manager")
        self.notification_manager = NotificationManager(self.config_manager.ntfy_config)

        logger.info("Initializing database manager")
        self.db_manager = DatabaseManager(self.config_manager.data_recording_config)
        self.current_run_id: Optional[int] = None

        # Add notifications state, initialized from config
        self.notifications_enabled: bool = self.config_manager.ntfy_config.enabled
        logger.info(f"Initial notification state: {self.notifications_enabled}")
        self.maximized: bool = False

        # Multi-sensor UI state
        self.focused_sensor_id: Optional[str] = None  # Which sensor is large display
        self.alerts_enabled: Dict[str, bool] = {}  # sensor_id -> alerts on/off (in-memory)
        self.alerts_muted: bool = False  # Global mute override

        self.ui_alert: Optional[Dict[str, str]] = None

        # Initialize AlertManager for all modes (not just dual sensor)
        logger.info("Initializing alert manager")
        self.alert_manager: AlertManager = AlertManager()

        # Initialize default sensor_1 for multi-sensor system
        logger.info("Initializing sensor_1")
        self.sensor_state.add_sensor(
            sensor_id="sensor_1",
            name="Sensor 1",
            target_temp=25.0  # Default target
        )
        
        # Backward compatibility: also expose as "main" sensor
        self._main_sensor_id = "sensor_1"

    # Backward-compatible properties for single sensor access
    @property
    def current_temp(self) -> Optional[float]:
        """Get main sensor temperature (backward compatible)"""
        return self.sensor_state.current_temps.get(self._main_sensor_id)

    @current_temp.setter
    def current_temp(self, value: Optional[float]) -> None:
        """Set main sensor temperature (backward compatible)"""
        if value is not None:
            self.sensor_state.update_temperature(self._main_sensor_id, value, datetime.now())

    @property
    def target_temp(self) -> Optional[float]:
        """Get main sensor target (backward compatible)"""
        return self.sensor_state.target_temps.get(self._main_sensor_id)

    @target_temp.setter
    def target_temp(self, value: Optional[float]) -> None:
        """Set main sensor target (backward compatible)"""
        if value is not None:
            self.sensor_state.target_temps[self._main_sensor_id] = value

    @property
    def last_update(self) -> Optional[datetime]:
        """Get main sensor last update (backward compatible)"""
        return self.sensor_state.last_updates.get(self._main_sensor_id)

    @last_update.setter
    def last_update(self, value: Optional[datetime]) -> None:
        """Set main sensor last update (backward compatible)"""
        if value is not None:
            self.sensor_state.last_updates[self._main_sensor_id] = value

    @property
    def temp_sensor(self) -> Optional[Any]:
        """Get main sensor device (backward compatible)"""
        return self.sensor_state.sensors.get(self._main_sensor_id)

    @temp_sensor.setter
    def temp_sensor(self, value: Optional[Any]) -> None:
        """Set main sensor device reference without changing connection state.
        Connection state must be updated explicitly by connect/disconnect flows.
        """
        if value is not None:
            self.sensor_state.sensors[self._main_sensor_id] = value
        else:
            self.sensor_state.sensors.pop(self._main_sensor_id, None)

    def add_task(self, task: asyncio.Task) -> None:
        """Track a new async task"""
        self.active_tasks.add(task)
        task.add_done_callback(self.active_tasks.discard)

    async def disconnect_current_device(self) -> None:
        """Safely disconnect current device if connected.
        
        This method ensures thread-safe disconnection of the current temperature sensor
        by storing the reference before attempting to disconnect.
        """
        
        async with self.lock:
            current_sensor = self.temp_sensor
            if current_sensor is not None:
                try:
                    await current_sensor.disconnect()
                    logger.info("Disconnected from current device")
                except Exception as e:
                    logger.error(f"Error disconnecting device: {e}", exc_info=True)
            # Clear connected device information
            await self.clear_connected_device()

    async def reconnect_device(self) -> bool:
        """Attempt to reconnect to the last known device"""
        if (self.connected_device_name and 
            self.connected_device_index is not None and 
            self.found_devices):
            try:
                device = self.found_devices[self.connected_device_index]
                if device.name == self.connected_device_name:
                    connected_device = await safe_connect(device)
                    if connected_device:
                        # Explicitly set device and connection metadata
                        await self.set_connected_device(connected_device, self.connected_device_index)
                        return True
            except Exception as e:
                logger.error(f"Error reconnecting to device: {e}")
        return False

    async def set_connected_device(self, device: Any, index: int) -> None:
        """Store connected device information"""
        # Set device object reference
        self.temp_sensor = device
        self.connected_device_name = device.name
        self.connected_device_index = index
        # Explicitly mark connection state
        self.sensor_state.set_connection_state(self._main_sensor_id, "connected")

    async def clear_connected_device(self) -> None:
        """Clear connected device information"""
        self.temp_sensor = None
        self.connected_device_name = None
        self.connected_device_index = None
        # Explicitly mark as disconnected
        self.sensor_state.set_connection_state(self._main_sensor_id, "disconnected")


@dataclass 
class MultiSensorState:
    """Multi-sensor application state management"""
    
    def __init__(self):
        self.sensors: Dict[str, Any] = {}
        self.current_temps: Dict[str, float] = {}
        self.target_temps: Dict[str, float] = {}
        self.sensor_names: Dict[str, str] = {}
        self.last_updates: Dict[str, datetime] = {}
        self.connection_states: Dict[str, str] = {}
        self.active_runs: Dict[str, int] = {}
        self.lock: Lock = Lock()
    
    def add_sensor(self, sensor_id: str, name: str, target_temp: float) -> None:
        """Add a sensor to the application state"""
        self.sensors[sensor_id] = None  # Will hold device object when connected
        self.sensor_names[sensor_id] = name
        self.target_temps[sensor_id] = target_temp
        self.connection_states[sensor_id] = "disconnected"
    
    def update_temperature(self, sensor_id: str, temperature: float, timestamp: datetime) -> None:
        """Update temperature for a specific sensor"""
        self.current_temps[sensor_id] = temperature
        self.last_updates[sensor_id] = timestamp
    
    def set_connection_state(self, sensor_id: str, state: str) -> None:
        """Update connection state for a sensor"""
        self.connection_states[sensor_id] = state
    
    def is_sensor_connected(self, sensor_id: str) -> bool:
        """Check if a sensor is connected"""
        result = self.connection_states.get(sensor_id) == "connected"
        logger.debug(f"is_sensor_connected({sensor_id}): connection_states={self.connection_states.get(sensor_id)}, returning {result}")
        return result
    
    def get_connected_sensors(self) -> List[str]:
        """Get list of connected sensor IDs"""
        return [sid for sid, state in self.connection_states.items() if state == "connected"]
    
    def start_sensor_run(self, sensor_id: str, run_id: int) -> None:
        """Start a monitoring run for a sensor"""
        self.active_runs[sensor_id] = run_id
    
    def stop_sensor_run(self, sensor_id: str) -> None:
        """Stop a monitoring run for a sensor"""
        if sensor_id in self.active_runs:
            del self.active_runs[sensor_id]
    
    def is_sensor_running(self, sensor_id: str) -> bool:
        """Check if a sensor has an active monitoring run"""
        return sensor_id in self.active_runs
    
    def get_all_current_temperatures(self) -> Dict[str, float]:
        """Get current temperatures for all sensors"""
        return self.current_temps.copy()
    
    def serialize_sensor_state(self, sensor_id: str) -> Dict[str, Any]:
        """Serialize sensor state for API responses"""
        return {
            'sensor_id': sensor_id,
            'name': self.sensor_names.get(sensor_id, 'Unknown'),
            'current_temp': self.current_temps.get(sensor_id),
            'target_temp': self.target_temps.get(sensor_id),
            'connection_state': self.connection_states.get(sensor_id, 'disconnected'),
            'is_running': self.is_sensor_running(sensor_id),
            'last_update': self.last_updates.get(sensor_id),
            'run_id': self.active_runs.get(sensor_id)
        }
    
    def remove_sensor(self, sensor_id: str) -> None:
        """Remove a sensor from application state"""
        for state_dict in [self.sensors, self.sensor_names, self.current_temps, 
                          self.target_temps, self.last_updates, self.connection_states, 
                          self.active_runs]:
            state_dict.pop(sensor_id, None)


class SensorManager:
    """Manages multiple PASCO sensor connections and monitoring"""
    
    def __init__(self):
        self.sensors: Dict[str, Any] = {}
        self.state = MultiSensorState()
    
    async def discover_sensors(self) -> List[Any]:
        """Discover available PASCO sensors"""
        try:
            current_device_class = DeviceClass
            if current_device_class is None:
                raise RuntimeError("Device class not initialized")
            
            devices = await current_device_class.scan()
            logger.info(f"Discovered {len(devices)} PASCO sensors")
            return devices
        except Exception as e:
            logger.error(f"Error discovering sensors: {e}")
            raise
    
    async def connect_sensors(self, sensor_ids: List[str]) -> List[Dict[str, Any]]:
        """Connect to specific sensors by ID"""
        results = []
        discovered_devices = await self.discover_sensors()
        
        for i, sensor_id in enumerate(sensor_ids):
            try:
                if i < len(discovered_devices):
                    device = discovered_devices[i]
                    connected = await device.connect()
                    
                    if connected:
                        self.sensors[sensor_id] = device
                        self.state.sensors[sensor_id] = device
                        self.state.set_connection_state(sensor_id, "connected")
                        
                        results.append({
                            'sensor_id': sensor_id,
                            'success': True,
                            'device_name': getattr(device, 'name', 'Unknown'),
                            'device_address': getattr(device, 'address', 'Unknown')
                        })
                    else:
                        results.append({
                            'sensor_id': sensor_id,
                            'success': False,
                            'error': 'Failed to connect to device'
                        })
                else:
                    results.append({
                        'sensor_id': sensor_id,
                        'success': False,
                        'error': 'No device available for sensor ID'
                    })
                    
            except Exception as e:
                logger.error(f"Error connecting to sensor {sensor_id}: {e}")
                results.append({
                    'sensor_id': sensor_id,
                    'success': False,
                    'error': str(e)
                })
        
        return results
    
    async def read_sensor_temperature(self, sensor_id: str) -> Optional[float]:
        """Read temperature from a specific sensor"""
        if sensor_id not in self.sensors:
            return None
            
        try:
            device = self.sensors[sensor_id]
            if not device.connected:
                self.state.set_connection_state(sensor_id, "disconnected")
                return None
                
            temperature = await device.async_read_data('Temperature')
            timestamp = datetime.now()
            self.state.update_temperature(sensor_id, temperature, timestamp)
            return temperature
            
        except Exception as e:
            logger.error(f"Error reading temperature from sensor {sensor_id}: {e}")
            self.state.set_connection_state(sensor_id, "disconnected")
            return None
    
    async def read_all_temperatures(self) -> Dict[str, Optional[float]]:
        """Read temperatures from all connected sensors concurrently"""
        connected_sensors = self.state.get_connected_sensors()
        
        if not connected_sensors:
            return {}
        
        # Create tasks for concurrent reading
        tasks = []
        for sensor_id in connected_sensors:
            task = asyncio.create_task(self.read_sensor_temperature(sensor_id))
            tasks.append((sensor_id, task))
        
        # Wait for all tasks to complete
        results = {}
        for sensor_id, task in tasks:
            try:
                temperature = await task
                results[sensor_id] = temperature
            except Exception as e:
                logger.error(f"Error reading from sensor {sensor_id}: {e}")
                results[sensor_id] = None
        
        return results
    
    async def reconnect_sensor(self, sensor_id: str) -> bool:
        """Attempt to reconnect a disconnected sensor"""
        if sensor_id not in self.sensors:
            return False
            
        try:
            device = self.sensors[sensor_id]
            connected = await device.connect()
            
            if connected:
                self.state.set_connection_state(sensor_id, "connected")
                logger.info(f"Successfully reconnected sensor {sensor_id}")
                return True
            else:
                logger.warning(f"Failed to reconnect sensor {sensor_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error reconnecting sensor {sensor_id}: {e}")
            return False
    
    async def disconnect_all_sensors(self) -> None:
        """Disconnect all sensors cleanly"""
        disconnect_tasks = []
        
        for sensor_id, device in self.sensors.items():
            if device and hasattr(device, 'disconnect'):
                task = asyncio.create_task(device.disconnect())
                disconnect_tasks.append((sensor_id, task))
        
        # Wait for all disconnections to complete
        for sensor_id, task in disconnect_tasks:
            try:
                await task
                self.state.set_connection_state(sensor_id, "disconnected")
                logger.info(f"Disconnected sensor {sensor_id}")
            except Exception as e:
                logger.error(f"Error disconnecting sensor {sensor_id}: {e}")


class AlertManager:
    """Manages temperature alerts for multiple sensors"""
    
    def __init__(self):
        self.active_alerts: Dict[str, Dict[str, Any]] = {}
        self.differential_alert_active: bool = False
        self.last_alert_times: Dict[str, datetime] = {}
        self.alert_cooldown_seconds: int = 60
    
    def check_sensor_alert(self, sensor_id: str, current_temp: float, target_temp: float, 
                          threshold: float, direction: str) -> Optional[Dict[str, Any]]:
        """Check if a sensor temperature warrants an alert"""
        
        # Check cooldown period
        now = datetime.now()
        if sensor_id in self.last_alert_times:
            time_since_last = (now - self.last_alert_times[sensor_id]).total_seconds()
            if time_since_last < self.alert_cooldown_seconds:
                return None  # Still in cooldown
        
        temp_diff = abs(current_temp - target_temp)
        
        # Check if temperature reached target threshold
        if temp_diff >= threshold:
            # Determine priority based on temperature difference
            if temp_diff >= threshold * 5:  # 5x threshold = high priority
                priority = 'high'
            elif temp_diff >= threshold * 2:  # 2x threshold = medium priority
                priority = 'medium'
            else:
                priority = 'medium'  # Default to medium for threshold breaches
            
            alert = {
                'type': 'temperature_reached',
                'sensor_id': sensor_id,
                'current_temp': current_temp,
                'target_temp': target_temp,
                'difference': temp_diff,
                'threshold': threshold,
                'direction': direction,
                'priority': priority,
                'timestamp': now
            }
            
            self.active_alerts[sensor_id] = alert
            self.last_alert_times[sensor_id] = now
            return alert
        
        return None
    
    def check_differential_alert(self, temperatures: Dict[str, float], 
                               max_difference: float) -> Optional[Dict[str, Any]]:
        """Check for large temperature differences between sensors"""
        
        if len(temperatures) < 2:
            return None
        
        temps = list(temperatures.values())
        min_temp = min(temps)
        max_temp = max(temps)
        difference = max_temp - min_temp
        
        if difference > max_difference:
            alert = {
                'type': 'differential_alert',
                'difference': difference,
                'max_allowed': max_difference,
                'temperatures': temperatures,
                'timestamp': datetime.now()
            }
            
            self.differential_alert_active = True
            return alert
        
        self.differential_alert_active = False
        return None
    
    def clear_sensor_alerts(self, sensor_id: str) -> None:
        """Clear alerts for a specific sensor"""
        if sensor_id in self.active_alerts:
            del self.active_alerts[sensor_id]
        if sensor_id in self.last_alert_times:
            del self.last_alert_times[sensor_id]


# Create app state  
state = AppState()