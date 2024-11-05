# main.py
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Optional
import asyncio
from datetime import datetime
import logging
from pasco.pasco_ble_device import PASCOBLEDevice
from pathlib import Path

# Import existing components
from config_manager import ConfigManager
from database_manager import DatabaseManager
from notification_manager import NotificationManager
from sound_manager import AsyncSoundPlayer

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DeviceInfo(BaseModel):
    """Device information model"""
    id: str
    name: str
    address: str

class TemperatureData(BaseModel):
    """Temperature reading model"""
    temperature: float
    timestamp: str
    target_temperature: Optional[float] = None

class MonitoringSettings(BaseModel):
    """Monitoring settings model"""
    target_temperature: float
    direction: str = "increases"
    notifications_enabled: bool = True
    voice_enabled: bool = True

class BLEDeviceManager:
    """Manages BLE device connections and operations"""
    
    def __init__(self):
        self.device = None
        self.connected_device = None
        self._lock = asyncio.Lock()
        
    async def scan_devices(self) -> List[DeviceInfo]:
        """Scan for available PASCO BLE devices"""
        async with self._lock:
            try:
                temp_sensor = PASCOBLEDevice()
                found_devices = temp_sensor.scan()
                
                return [
                    DeviceInfo(
                        id=str(i),
                        name=getattr(device, 'name', f'Device {i}'),
                        address=getattr(device, 'address', 'Unknown')
                    )
                    for i, device in enumerate(found_devices)
                ]
            except Exception as e:
                logger.error(f"Error scanning for devices: {e}")
                raise HTTPException(status_code=500, detail=str(e))
                
    async def connect_device(self, device_id: str) -> bool:
        """Connect to a specific device"""
        async with self._lock:
            try:
                logger.info(f"Attempting to connect to device with ID: {device_id}")
                
                if self.connected_device:
                    logger.info("Existing device connected, disconnecting first")
                    await self.disconnect_device()
                
                logger.info("Initializing PASCO BLE device")
                temp_sensor = PASCOBLEDevice()
                
                logger.info("Scanning for devices")
                found_devices = temp_sensor.scan()
                logger.info(f"Found {len(found_devices)} devices")
                
                try:
                    device_index = int(device_id)
                    logger.info(f"Parsed device index: {device_index}")
                    
                    if not found_devices or device_index >= len(found_devices):
                        logger.error(f"Invalid device index: {device_id}")
                        raise HTTPException(
                            status_code=400, 
                            detail=f"Invalid device ID: {device_id}. Available devices: {len(found_devices)}"
                        )
                except ValueError:
                    logger.error(f"Invalid device ID format: {device_id}")
                    raise HTTPException(
                        status_code=400, 
                        detail=f"Invalid device ID format: {device_id}"
                    )
                
                selected_device = found_devices[device_index]
                logger.info(f"Selected device: {getattr(selected_device, 'name', 'Unknown')} at index {device_index}")
                
                logger.info("Attempting to connect to selected device")
                if temp_sensor is None:
                    logger.error("temp_sensor is None before connect attempt")
                    raise HTTPException(status_code=500, detail="Failed to initialize device")
                    
                temp_sensor.connect(selected_device)
                logger.info("Connect call completed")
                
                if temp_sensor.is_connected():
                    logger.info("Successfully connected to device")
                    self.connected_device = temp_sensor
                    return True
                else:
                    logger.error("Device connection check failed")
                    raise HTTPException(
                        status_code=500,
                        detail="Failed to connect to device"
                    )
                    
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error connecting to device: {e}")
                logger.error(f"Error type: {type(e)}")
                raise HTTPException(status_code=500, detail=str(e))

    async def disconnect_device(self) -> bool:
        """Disconnect the current device"""
        async with self._lock:
            try:
                if self.connected_device:
                    self.connected_device.disconnect()
                    self.connected_device = None
                return True
            except Exception as e:
                logger.error(f"Error disconnecting device: {e}")
                raise HTTPException(status_code=500, detail=str(e))

    async def read_temperature(self) -> float:
        """Read current temperature from connected device"""
        if not self.connected_device:
            logger.warning("Attempted to read temperature with no device connected")
            raise HTTPException(
                status_code=400, 
                detail="No device connected"
            )
            
        try:
            return self.connected_device.read_data('Temperature')
        except Exception as e:
            logger.error(f"Error reading temperature: {e}")
            raise HTTPException(
                status_code=500, 
                detail=f"Failed to read temperature: {str(e)}"
            )

class TemperatureMonitor:
    """Manages temperature monitoring operations"""
    
    def __init__(self, device_manager: BLEDeviceManager, config_manager: ConfigManager,
                 db_manager: DatabaseManager, notification_manager: NotificationManager):
        self.device_manager = device_manager
        self.config_manager = config_manager
        self.db_manager = db_manager
        self.notification_manager = notification_manager
        self.monitoring = False
        self.target_temperature = None
        self.current_run_id = None
        self._monitor_task = None
        self.voice_player = AsyncSoundPlayer(None)

    async def start_monitoring(self, settings: MonitoringSettings) -> bool:
        """Start temperature monitoring"""
        if self.monitoring:
            raise HTTPException(status_code=400, detail="Already monitoring")
            
        # Check if device is connected before starting
        if not self.device_manager.connected_device:
            raise HTTPException(status_code=400, detail="No device connected")
            
        try:
            self.monitoring = True
            self.target_temperature = settings.target_temperature
            
            # Create new run in database
            self.current_run_id = await self.db_manager.create_run(
                self.target_temperature, 
                settings.direction
            )
            
            # Start monitoring task
            self._monitor_task = asyncio.create_task(self._monitor_loop(settings))
            return True
            
        except Exception as e:
            logger.error(f"Error starting monitoring: {e}")
            self.monitoring = False
            raise HTTPException(status_code=500, detail=str(e))

    async def stop_monitoring(self) -> bool:
        """Stop temperature monitoring"""
        try:
            self.monitoring = False
            if self._monitor_task:
                self._monitor_task.cancel()
                try:
                    await self._monitor_task
                except asyncio.CancelledError:
                    pass
                self._monitor_task = None
            return True
        except Exception as e:
            logger.error(f"Error stopping monitoring: {e}")
            raise HTTPException(status_code=500, detail=str(e))

    async def _monitor_loop(self, settings: MonitoringSettings):
        """Main monitoring loop"""
        try:
            while self.monitoring:
                try:
                    temperature = await self.device_manager.read_temperature()
                    timestamp = datetime.now()
                    
                    # Record temperature
                    if self.current_run_id:
                        await self.db_manager.record_temperature(
                            self.current_run_id, 
                            temperature
                        )
                    
                    # Check target temperature
                    if self._check_target_reached(temperature, settings.direction):
                        # Send notification
                        if settings.notifications_enabled:
                            await self.notification_manager.send_notification(
                                message=f"Target temperature {self.target_temperature}°C reached! Current: {temperature}°C",
                                title="Temperature Target Reached",
                                priority="high"
                            )
                        
                        # Play voice notification
                        if settings.voice_enabled:
                            await self._play_voice_notification(
                                f"Target temperature of {self.target_temperature:.1f} degrees has been reached"
                            )
                    
                    await asyncio.sleep(2) 
                    
                except Exception as e:
                    logger.error(f"Error in monitor loop: {e}")
                    await asyncio.sleep(2) 
                    
        except asyncio.CancelledError:
            logger.info("Monitoring cancelled")
            raise
        finally:
            self.monitoring = False

    def _check_target_reached(self, temperature: float, direction: str) -> bool:
        """Check if target temperature has been reached"""
        if direction == "increases":
            return temperature >= self.target_temperature
        return temperature <= self.target_temperature

    async def _play_voice_notification(self, message: str):
        """Play voice notification"""
        try:
            from gtts import gTTS
            from io import BytesIO
            
            # Convert message to speech
            tts = await asyncio.to_thread(lambda: gTTS(text=message, lang='en'))
            fp = BytesIO()
            await asyncio.to_thread(tts.write_to_fp, fp)
            fp.seek(0)
            
            # Update sound source and play
            self.voice_player.sound_source = fp
            await self.voice_player.start()
            
        except Exception as e:
            logger.error(f"Error playing voice notification: {e}")

# Initialize FastAPI app
app = FastAPI(title="Temperature Monitor")

# Initialize managers
device_manager = BLEDeviceManager()
config_manager = ConfigManager()
db_manager = DatabaseManager(config_manager.data_recording_config)
notification_manager = NotificationManager(config_manager.ntfy_config)
temperature_monitor = TemperatureMonitor(
    device_manager, config_manager, db_manager, notification_manager
)

# Device endpoints
@app.get("/api/devices", response_model=List[DeviceInfo])
async def get_devices():
    """Scan for available devices"""
    return await device_manager.scan_devices()

@app.post("/api/devices/{device_id}/connect")
async def connect_device(device_id: str):
    """Connect to a specific device"""
    success = await device_manager.connect_device(device_id)
    return {"success": success}

@app.post("/api/devices/disconnect")
async def disconnect_device():
    """Disconnect current device"""
    success = await device_manager.disconnect_device()
    return {"success": success}

# Monitoring endpoints
@app.post("/api/monitoring/start")
async def start_monitoring(settings: MonitoringSettings):
    """Start temperature monitoring"""
    success = await temperature_monitor.start_monitoring(settings)
    return {"success": success}

@app.post("/api/monitoring/stop")
async def stop_monitoring():
    """Stop temperature monitoring"""
    success = await temperature_monitor.stop_monitoring()
    return {"success": success}

@app.get("/api/temperature/current", response_model=TemperatureData)
async def get_current_temperature():
    """Get current temperature reading"""
    try:
        temperature = await device_manager.read_temperature()
        return TemperatureData(
            temperature=temperature,
            timestamp=datetime.now().isoformat(),
            target_temperature=temperature_monitor.target_temperature
        )
    except HTTPException as he:
        # Re-raise HTTP exceptions with their original status code
        raise he
    except Exception as e:
        # Convert other exceptions to 500 errors
        logger.error(f"Unexpected error reading temperature: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Configuration endpoints
@app.get("/api/config/notifications")
async def get_notification_settings():
    """Get notification settings"""
    return {
        "ntfy_enabled": config_manager.ntfy_config.enabled,
        "voice_enabled": config_manager.voice_config.enabled,
        "ntfy_topic": config_manager.ntfy_config.topic
    }

@app.post("/api/config/notifications")
async def update_notification_settings(
    ntfy_enabled: Optional[bool] = None,
    voice_enabled: Optional[bool] = None,
    ntfy_topic: Optional[str] = None
):
    """Update notification settings"""
    if ntfy_enabled is not None:
        config_manager.update_ntfy_config(enabled=ntfy_enabled)
    if voice_enabled is not None:
        config_manager.update_voice_config(voice_enabled)
    if ntfy_topic is not None:
        config_manager.update_ntfy_config(topic=ntfy_topic)
    return {"success": True}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)