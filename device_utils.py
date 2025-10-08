import asyncio
import logging
from typing import Any, Optional

"""
ABOUTME: Device utilities for initializing and interacting with PASCO devices.
ABOUTME: Provides test-mode switches and safe scan/connect wrappers.
"""

from asyncpascodevice import AsyncPASCODevice

logger = logging.getLogger(__name__)

TEST_MODE: bool = False
DeviceClass = None
TEST_SSE_INTERVAL: float = 2.0  # default production cadence; tests may override
TEST_SSE_COUNT: int = 0  # 0 means unlimited; tests may set small finite count


def initialize_device_class(test_mode: bool = False) -> None:
    """Initialize the device class based on mode"""
    global TEST_MODE, DeviceClass
    
    TEST_MODE = test_mode
    logger.info(f"Initializing in {'test' if test_mode else 'normal'} mode")
    
    if test_mode:
        try:
            from test_utils import MockPASCODevice
            DeviceClass = MockPASCODevice
            logger.info(f"Initialized mock device class: {DeviceClass.__name__}")
        except ImportError as e:
            logger.error(f"Failed to import MockPASCODevice: {e}")
            raise
    else:
        DeviceClass = AsyncPASCODevice
        logger.info(f"Initialized real device class: {DeviceClass.__name__}")

def configure_test_mode(test_mode: bool) -> None:
    """Configure test mode and retain deterministic SSE hints for E2E.
    Production logic should ignore TEST_SSE_* unless explicitly consulted.
    """
    global TEST_MODE
    TEST_MODE = test_mode
    if TEST_MODE:
        logger.info("Test mode enabled; deterministic SSE hints available")
    else:
        logger.info("Production mode active")


async def create_ble_device() -> Any:
    """Creates and initializes a PASCO device instance (real or mock)"""
    if DeviceClass is None:
        raise RuntimeError("Device class not initialized. Did you call initialize_device_class()?")
        
    logger.info(f"Creating {'mock' if TEST_MODE else 'real'} BLE device using {DeviceClass.__name__}")
    return DeviceClass()


async def safe_scan(device: Any) -> list:
    """Performs a device scan (real or mock)"""
    try:
        logger.info(f"Starting {'mock' if TEST_MODE else 'real'} device scan")
        
        # Thread-safe access to DeviceClass
        current_device_class = DeviceClass
        if current_device_class is None:
            raise RuntimeError("Device class not initialized. Did you call initialize_device_class()?")
        
        devices = await current_device_class.scan()
        logger.info(f"Scan found {len(devices)} devices")
        return devices
    except Exception as e:
        logger.error(f"Error during scan: {str(e)}", exc_info=True)
        raise


async def safe_connect(device_to_connect: Any) -> Optional[Any]:
    """
    Safely connects to a BLE device in an async context.
    
    Args:
        device_to_connect: The BLEDevice to connect to
    
    Returns:
        Optional[Any]: Connected device instance or None if connection fails
    """
    try:
        logger.info(f"Starting connection attempt to device: {device_to_connect.name}")
        
        # Thread-safe access to DeviceClass
        current_device_class = DeviceClass
        if current_device_class is None:
            logger.error("DeviceClass is not initialized")
            return None
            
        logger.info(f"Using device class: {current_device_class.__name__}")
        connected_device = await current_device_class.connect(device_to_connect)
        
        if connected_device:
            logger.info(f"Successfully connected to device {device_to_connect.name}")
            return connected_device
        else:
            logger.warning(f"Connection failed to device {device_to_connect.name} - returned None")
            return None
            
    except Exception as e:
        logger.error(f"Error during connect: {str(e)}", exc_info=True)
        return None
