import asyncio
from asyncio import Lock
from typing import Optional, List, Dict, Any, Set, AsyncGenerator, Union, Type
from datetime import datetime
import json
import signal
import sys
import logging
from collections import deque
from dataclasses import dataclass
import argparse

from fasthtml.common import *
from asyncpascodevice import AsyncPASCODevice
from starlette.responses import StreamingResponse
from starlette.staticfiles import StaticFiles
from database_manager import DatabaseManager
from config_manager import DataRecordingConfig, ConfigManager, NtfyConfig  # Assuming this exists
from notification_manager import NotificationManager

# Add at the start of the file after imports
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(funcName)s - %(message)s'
)
# Set bleak backend logging to WARNING level
logging.getLogger('bleak.backends.bluezdbus.manager').setLevel(logging.WARNING)
# Set watchfiles logging to DEBUG level
logging.getLogger('watchfiles.main').setLevel(logging.WARNING) 
logger = logging.getLogger(__name__)

# Add near the top of the file after other imports
TEST_MODE: bool = False
DeviceClass = None

# Parse arguments before anything else
parser = argparse.ArgumentParser(description="Temperature Monitor")
parser.add_argument(
    "--test-mode", 
    action="store_true",
    help="Run in test mode with simulated device"
)
args, _ = parser.parse_known_args()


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


# Initialize before creating the app
initialize_device_class(args.test_mode)

if DeviceClass is None:
    logger.error("Device class not initialized properly")
    sys.exit(1)


def format_sse_event(event: str, data: str) -> str:
    """Format a server-sent event according to the SSE spec with proper chunked encoding"""
    message = [
        f"event: {event}",
        f"data: {data}",
        f"id: {datetime.now().timestamp()}",
        "retry: 15000",  # Optional retry interval
        ""  # Blank line to indicate the end of the message
    ]
    return "\n".join(message) + "\n\n"


def temp_monitor_ui(
    current_temp: Optional[float], 
    target_temp: Optional[float], 
    last_update: Optional[datetime],
    error_message: Optional[str] = None,
    notifications_enabled: bool = True
) -> Div:
    """Generate temperature monitor UI with data attributes for temperature values"""
    logger.debug(
        f"Creating UI with temps - Current: {current_temp}, Target: {target_temp}, "
        f"Last Update: {last_update}"
    )
    
    data_attrs = {
        "data-current-temp": f"{current_temp:.1f}" if current_temp is not None else "",
        "data-target-temp": f"{target_temp:.1f}" if target_temp is not None else "",
        "data-temp-alerted": "false"
    }
    
    logger.debug(f"Setting data attributes: {data_attrs}")
    
    return Article(  # Wrap in Article for consistent parsing
        Div(  # This div will have the data attributes
            Div(
                P(error_message, cls="text-red-500 font-bold"),
                cls="mb-4"
            ) if error_message else None,
            Div(
                H3("Current Temperature", cls="text-xl font-bold"),
                P(f"{current_temp:.1f}°C" if current_temp is not None else "N/A"),
                P(f"Last Update: {last_update.strftime('%Y-%m-%d %H:%M:%S')}" if last_update else "N/A"),
                cls="mb-4"
            ),
            Div(
                H3("Target Temperature", cls="text-xl font-bold"),
                P(f"{target_temp:.1f}°C" if target_temp is not None else "Not set"),
                cls="mb-4"
            ),
            Div(
                H3("Notifications", cls="text-xl font-bold"),
                Form(
                    Label(
                        Input(
                            type="checkbox",
                            name="notifications_enabled",
                            checked=notifications_enabled,
                            cls="mr-2"
                        ),
                        "Enable Notifications",
                        cls="flex items-center"
                    ),
                    hx_post="/toggle-notifications",
                    hx_trigger="change",
                    hx_swap="none",
                    cls="mb-4"
                ),
                cls="mt-4"
            ),
            cls="p-4 bg-gray-100 rounded-lg",
            **data_attrs  # Apply data attributes to this div
        )
    )

# Create FastHTML app
app, rt = fast_app()

# Add static file handling
app.mount("/static", StaticFiles(directory="static"), name="static")

@dataclass
class AppState:
    """Thread-safe application state"""
    def __init__(self):
        self.current_temp: Optional[float] = None
        self.target_temp: Optional[float] = None
        self.last_update: Optional[datetime] = None
        self.monitoring: bool = False
        self.temp_sensor: Optional[Any] = None
        self.temperature_data: deque = deque(maxlen=3600)
        self.timestamp_data: deque = deque(maxlen=3600)
        self.found_devices: List[Any] = []
        self.error_message: Optional[str] = None
        self.lock: Lock = Lock()
        self.active_tasks: set = set()
        self._shutdown_event = asyncio.Event()
        # Add new fields to track connected device info
        self.connected_device_name: Optional[str] = None
        self.connected_device_index: Optional[int] = None
        
        # Initialize managers in correct order with logging
        logger.info("Initializing config manager")
        self.config_manager = ConfigManager()
        logger.info(f"Ntfy config: {self.config_manager.ntfy_config}")
        
        logger.info("Initializing notification manager")
        self.notification_manager = NotificationManager(self.config_manager.ntfy_config)
        
        logger.info("Initializing database manager")
        self.db_manager = DatabaseManager(self.config_manager.data_recording_config)
        self.current_run_id: Optional[int] = None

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
                        self.temp_sensor = connected_device
                        return True
            except Exception as e:
                logger.error(f"Error reconnecting to device: {e}")
        return False

    async def set_connected_device(self, device: Any, index: int) -> None:
        """Store connected device information"""
        async with self.lock:
            self.temp_sensor = device
            self.connected_device_name = device.name
            self.connected_device_index = index

    async def clear_connected_device(self) -> None:
        """Clear connected device information"""
        async with self.lock:
            self.temp_sensor = None
            self.connected_device_name = None
            self.connected_device_index = None


# Create app state
state = AppState()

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
        if DeviceClass is None:
            raise RuntimeError("Device class not initialized. Did you call set_test_mode()?")
        
        devices = await DeviceClass.scan()
        logger.info(f"Scan found {len(devices)} devices")
        return devices
    except Exception as e:
        logger.error(f"Error during scan: {str(e)}", exc_info=True)
        raise


@rt("/")
async def get():
    """Main page route"""
    # Create the device list section based on current state
    device_list_content = None
    if state.found_devices:
        device_list_content = Div(
            H3("Found Devices:", cls="font-bold mb-2"),
            Form(
                Select(
                    *[Option(
                        f"{dev.name}",
                        value=str(i),
                        selected=(state.temp_sensor and dev.name == state.temp_sensor.name),
                        cls="p-2"
                    ) for i, dev in enumerate(state.found_devices)],
                    name="device_index",
                    cls="w-full p-2 border rounded mb-2"
                ),
                Button(
                    "Disconnect" if state.temp_sensor else "Connect",
                    type="submit",
                    cls=f"{'bg-red-500' if state.temp_sensor else 'bg-blue-500'} text-white px-4 py-2 rounded w-full"
                ),
                hx_post="/disconnect" if state.temp_sensor else "/connect",
                hx_target="#device-list"
            ),
            Div(
                f"Connected to {state.temp_sensor.name}" if state.temp_sensor else "",
                cls="text-green-500 font-bold mt-2",
                id="connection-status"
            ),
            id="device-list"
        )

    return Titled(
        "Temperature Monitor",
        Script(src="https://unpkg.com/htmx.org@1.9.6"),
        Script(src="https://unpkg.com/htmx-ext-sse@2.2.1/sse.js"),
        # Add audio elements with different alert types
        Audio(
            id="temp-alert",
            src="/static/alarm.mp3",
            style="display: none",
            preload="auto"
        ),
        Audio(
            id="temp-warning",
            src="/static/rooster.mp3", 
            style="display: none",
            preload="auto"
        ),
        # Add alert dialog
        Div(
            Div(
                Div(
                    H3("Temperature Alert!", cls="text-xl font-bold mb-4"),
                    P(id="alert-message", cls="mb-4"),
                    Div(
                        Button(
                            "Dismiss",
                            id="dismiss-alert",
                            cls="bg-blue-500 text-white px-4 py-2 rounded hover:bg-blue-600"
                        ),
                        Button(
                            "Mute Alerts",
                            id="mute-alerts",
                            cls="bg-gray-500 text-white px-4 py-2 rounded hover:bg-gray-600 ml-2"
                        ),
                        cls="flex justify-end"
                    ),
                    cls="bg-white p-6 rounded-lg shadow-lg"
                ),
                cls="fixed inset-0 flex items-center justify-center bg-black bg-opacity-50",
                id="alert-dialog",
                style="display: none"
            ),
        ),
        Main(
            Section(
                Div(
                    Button(
                        "Scan for Devices",
                        cls="bg-blue-500 text-white px-4 py-2 rounded",
                        hx_post="/scan",
                        hx_target="#device-list"
                    ),
                    # Insert the device list content if it exists
                    device_list_content if device_list_content else Div(id="device-list", cls="mt-4"),
                    cls="mb-6"
                ),
                # Temperature monitor UI with SSE
                Div(
                    Div(
                        temp_monitor_ui(state.current_temp, state.target_temp, state.last_update),
                        id="temperature-display",
                        cls="mb-6",
                        sse_swap="message"  # Use "message" to process incoming data correctly
                    ),
                    Button(
                        "Start Monitoring",
                        id="toggle-monitoring",
                        cls="bg-green-500 text-white px-4 py-2 rounded",
                        hx_post="/toggle-monitoring",
                        hx_target="#monitoring-container",
                        hx_swap="outerHTML"
                    ),
                    id="monitoring-container",
                    hx_ext="sse",  # Load the SSE extension for HTMX
                    sse_connect="/temperature-stream",  # Connect to the SSE endpoint
                ),
                # Controls section
                Div(
                    Form(
                        Label("Target Temperature:"),
                        Input(
                            type="number",
                            step="0.1",
                            name="target_temp",
                            placeholder="Enter target temperature",
                            cls="border p-2 rounded"
                        ),
                        Button(
                            "Set",
                            type="submit",
                            cls="bg-green-500 text-white px-4 py-2 rounded ml-2"
                        ),
                        hx_post="/set-target",
                        hx_target="#temperature-display"
                    ),
                    cls="mb-6"
                ),
                cls="container mx-auto px-4 py-8"
            )
        ),
        # Your existing Script and Style sections here...
        Script("""
            document.addEventListener('DOMContentLoaded', function() {
                let alertsMuted = false;
                console.log('Alert system initialized');
                
                // Add the missing playAlert function
                function playAlert(audioId, message) {
                    console.log('Attempting to play alert:', { audioId, message });
                    
                    if (alertsMuted) {
                        console.log('Alerts are muted, skipping playback');
                        return;
                    }
                    
                    const audio = document.getElementById(audioId);
                    const alertDialog = document.getElementById('alert-dialog');
                    const alertMessage = document.getElementById('alert-message');
                    
                    console.log('Alert elements:', {
                        audioFound: !!audio,
                        dialogFound: !!alertDialog,
                        messageFound: !!alertMessage
                    });
                    
                    if (audio && alertDialog && alertMessage) {
                        audio.play().catch(error => {
                            console.warn('Audio playback failed:', error);
                            // Visual fallback
                            document.body.classList.add('alert-flash');
                            setTimeout(() => document.body.classList.remove('alert-flash'), 1000);
                        });
                        
                        alertMessage.textContent = message;
                        alertDialog.style.display = 'flex';
                        console.log('Alert displayed successfully');
                    } else {
                        console.error('Missing alert elements');
                    }
                }

                // Add the missing stopAllAlerts function
                function stopAllAlerts() {
                    console.log('Stopping all alerts');
                    const alertDialog = document.getElementById('alert-dialog');
                    document.querySelectorAll('audio').forEach(audio => {
                        audio.pause();
                        audio.currentTime = 0;
                    });
                    if (alertDialog) {
                        alertDialog.style.display = 'none';
                    }
                }

                // Main temperature check logic
                function checkTemperature(display) {
                    if (!display) {
                        console.error('No display element provided');
                        return;
                    }
                    
                    // Find the div with the data attributes inside the display
                    const tempDiv = display.querySelector('div[data-current-temp]');
                    if (!tempDiv) {
                        console.error('Temperature div not found in:', display.innerHTML);
                        return;
                    }
                    
                    console.log('Found temperature div:', tempDiv);
                    
                    const currentTemp = parseFloat(tempDiv.getAttribute('data-current-temp'));
                    const targetTemp = parseFloat(tempDiv.getAttribute('data-target-temp'));
                    const hasAlerted = tempDiv.getAttribute('data-temp-alerted') === 'true';
                    
                    console.log('Temperature check:', {
                        currentTemp,
                        targetTemp,
                        hasAlerted,
                        rawCurrentTemp: tempDiv.getAttribute('data-current-temp'),
                        rawTargetTemp: tempDiv.getAttribute('data-target-temp'),
                    });
                    
                    if (isNaN(currentTemp) || isNaN(targetTemp) || alertsMuted) {
                        console.log('Alert check skipped:', {
                            noCurrentTemp: isNaN(currentTemp),
                            noTarget: isNaN(targetTemp),
                            alertsMuted
                        });
                        return;
                    }
                    
                    const tempDiff = Math.abs(currentTemp - targetTemp);
                    console.log('Temperature difference:', tempDiff);
                    
                    if (!hasAlerted) {
                        if (tempDiff <= 0.5) {
                            console.log('Target temperature reached! Playing alert');
                            playAlert('temp-alert', `Target temperature reached! Current: ${currentTemp.toFixed(1)}°C`);
                            tempDiv.setAttribute('data-temp-alerted', 'true');
                        } else if (tempDiff <= 2.0) {
                            console.log('Approaching target! Playing warning');
                            playAlert('temp-warning', `Approaching target temperature! Current: ${currentTemp.toFixed(1)}°C`);
                            tempDiv.setAttribute('data-temp-alerted', 'true');
                        }
                    } else if (tempDiff > 2.0) {
                        console.log('Resetting alert flag - temperature moved away from target');
                        tempDiv.setAttribute('data-temp-alerted', 'false');
                    }
                }
                
                // Handle SSE messages
                document.body.addEventListener('htmx:sseMessage', function(event) {
                    console.log('SSE Message received:', event.detail);
                    
                    // Parse the HTML string into a DOM element
                    const parser = new DOMParser();
                    const doc = parser.parseFromString(event.detail.data, 'text/html');
                    const newDisplay = doc.querySelector('div[data-current-temp]');
                    
                    if (newDisplay) {
                        console.log('Parsed new display:', newDisplay);
                        checkTemperature(doc);
                    } else {
                        console.error('Could not find temperature data in SSE message');
                    }
                });
                
                // Also check after HTMX swaps
                document.body.addEventListener('htmx:afterSwap', function(evt) {
                    console.log('htmx:afterSwap event fired', evt.detail);
                    checkTemperature(document);
                });
                
                // Get element references
                const dismissButton = document.getElementById('dismiss-alert');
                const muteButton = document.getElementById('mute-alerts');
                
                if (dismissButton) {
                    dismissButton.addEventListener('click', function() {
                        console.log('Alert dismissed by user');
                        stopAllAlerts();
                    });
                }
                
                if (muteButton) {
                    muteButton.addEventListener('click', function() {
                        alertsMuted = !alertsMuted;
                        console.log('Alerts muted:', alertsMuted);
                        this.textContent = alertsMuted ? 'Unmute Alerts' : 'Mute Alerts';
                        stopAllAlerts();
                    });
                }
                
                // Add keyboard shortcut to dismiss alert
                document.addEventListener('keydown', function(e) {
                    if (e.key === 'Escape') {
                        console.log('Alert dismissed with Escape key');
                        stopAllAlerts();
                    }
                });
            });
        """)
    )


@rt("/scan")
async def post():
    """Handle device scanning"""
    logger.info("Starting device scan")
    try:
        # Store the device instance in state to maintain found devices
        state.temp_sensor = await create_ble_device()
        found_devices = await safe_scan(state.temp_sensor)
        
        if not found_devices:
            logger.warning("No devices found during scan")
            return Div("No devices found", cls="text-red-500")
        
        # Store found devices in state
        state.found_devices = found_devices
        
        logger.info(f"Found {len(found_devices)} devices: {[device.name for device in found_devices]}")
        
        # Create form with explicit form wrapper and proper HTMX attributes
        return Div(
            H3("Found Devices:", cls="font-bold mb-2"),
            Form(
                Select(
                    *[Option(
                        f"{device.name}",
                        value=str(i),
                        cls="p-2"
                    ) for i, device in enumerate(found_devices)],
                    name="device_index",
                    cls="w-full p-2 border rounded mb-2",
                    id="device-select"
                ),
                Button(
                    "Connect",
                    type="submit",
                    cls="bg-blue-500 text-white px-4 py-2 rounded w-full"
                ),
                hx_post="/connect",
                hx_target="#device-list",
                id="connect-form"
            ),
            id="device-list",
            cls="mt-4"
        )
        
    except Exception as e:
        logger.error(f"Error during device scan: {str(e)}", exc_info=True)
        return Div(f"Error scanning: {str(e)}", cls="text-red-500")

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
        
        if DeviceClass is None:
            logger.error("DeviceClass is not initialized")
            return None
            
        logger.info(f"Using device class: {DeviceClass.__name__}")
        connected_device = await DeviceClass.connect(device_to_connect)
        
        if connected_device:
            logger.info(f"Successfully connected to device {device_to_connect.name}")
            return connected_device
        else:
            logger.warning(f"Connection failed to device {device_to_connect.name} - returned None")
            return None
            
    except Exception as e:
        logger.error(f"Error during connect: {str(e)}", exc_info=True)
        return None


@rt("/connect")
async def post(device_index: Optional[str] = None):
    """Handle device connection with proper cleanup"""
    logger.info(f"Connect endpoint called with device_index: {device_index}")
    logger.debug(f"Current form data: device_index={device_index}")
    
    try:
        if device_index is None:
            logger.warning("No device_index provided")
            return Div("No device selected", cls="text-red-500")
            
        device_idx = int(device_index)
        if device_idx >= len(state.found_devices):
            logger.error(f"Invalid device index: {device_idx}")
            return Div("Invalid device selected", cls="text-red-500")
            
        device = state.found_devices[device_idx]
        logger.info(f"Attempting to connect to device: {device.name}")
        
        # Disconnect existing device first
        #await state.disconnect_current_device()
        #logger.debug("Disconnected existing device")
        # Create new device instance for connection
        temp_sensor = await create_ble_device()
        logger.debug(f"Created new device instance: {temp_sensor}")
        
        connected_device = await safe_connect(device)
        logger.debug(f"Connection attempt result: {connected_device}")
        
        if connected_device:
            logger.info(f"Successfully connected to device: {device.name}")
            await state.set_connected_device(connected_device, device_idx)
            
            return Div(
                H3("Found Devices:", cls="font-bold mb-2"),
                Select(
                    *[Option(
                        f"{dev.name}",
                        value=str(i),
                        selected=(i == device_idx),
                        cls="p-2"
                    ) for i, dev in enumerate(state.found_devices)],
                    name="device_index",
                    cls="w-full p-2 border rounded mb-2",
                    id="device-select"
                ),
                Button(
                    "Disconnect",
                    cls="bg-red-500 text-white px-4 py-2 rounded w-full",
                    hx_post="/disconnect",
                    hx_target="#device-list"
                ),
                Div(
                    f"Connected to {device.name}",
                    cls="text-green-500 font-bold mt-2",
                    id="connection-status"
                ),
                id="device-list"
            )
        else:
            logger.error(f"Failed to connect to device: {device.name}")
            return Div(
                "Failed to connect to device", 
                cls="text-red-500"
            )
    except Exception as e:
        logger.error(f"Error in connect endpoint: {str(e)}", exc_info=True)
        return Div(f"Error connecting: {str(e)}", cls="text-red-500")

# Add new disconnect endpoint
@rt("/disconnect")
async def post():
    """Handle device disconnection"""
    logger.info("Disconnecting device")
    try:
        await state.disconnect_current_device()
        
        # Return the device selection form with Connect button
        return Div(
            H3("Found Devices:", cls="font-bold mb-2"),
            Form(
                Select(
                    *[Option(
                        f"{device.name}",
                        value=str(i),
                        cls="p-2"
                    ) for i, device in enumerate(state.found_devices)],
                    name="device_index",
                    cls="w-full p-2 border rounded mb-2"
                ),
                Button(
                    "Connect",  # Changed back to Connect button
                    type="submit",
                    cls="bg-blue-500 text-white px-4 py-2 rounded w-full"
                ),
                hx_post="/connect",
                hx_target="#device-list"
            ),
            Div(
                "Device disconnected",
                cls="text-yellow-500 font-bold mt-2",
                id="connection-status"
            ),
            id="device-list"
        )
    except Exception as e:
        logger.error(f"Error disconnecting device: {str(e)}", exc_info=True)
        return Div(f"Error disconnecting: {str(e)}", cls="text-red-500")


@rt("/set-target")
async def post(target_temp: float):
    """Handle setting target temperature"""
    logger.info(f"Setting target temperature to {target_temp}°C")
    state.target_temp = target_temp
    return temp_monitor_ui(state.current_temp, state.target_temp, state.last_update)


@rt("/toggle-monitoring")
async def post():
    """Handle toggling monitoring state"""
    async with state.lock:
        if not state.monitoring:
            state.monitoring = True
            # Start the monitoring task
            monitoring_task = asyncio.create_task(monitor_temperature())
            state.add_task(monitoring_task)  # Track the task
            display = await update_display()
            return Div(
                Div(
                    display,
                    id="temperature-display",
                    hx_ext="sse",
                    sse_connect="/temperature-stream",
                    sse_swap="message"
                ),
                Button(
                    "Stop Monitoring",
                    id="toggle-monitoring",
                    cls="bg-red-500 text-white px-4 py-2 rounded",
                    hx_post="/toggle-monitoring",
                    hx_target="#monitoring-container",
                    hx_swap="outerHTML"
                ),
                id="monitoring-container"
            )
        else:
            state.monitoring = False
            display = await update_display()
            return Div(
                Div(
                    display,
                    id="temperature-display"
                ),
                Button(
                    "Start Monitoring",
                    id="toggle-monitoring",
                    cls="bg-green-500 text-white px-4 py-2 rounded",
                    hx_post="/toggle-monitoring",
                    hx_target="#monitoring-container",
                    hx_swap="outerHTML"
                ),
                id="monitoring-container"
            )



async def monitor_temperature():
    """Background task for temperature monitoring"""
    logger.info("Starting temperature monitoring")
    error_count = 0
    MAX_ERRORS = 3
    last_notification_temp = None  # Track last temperature we sent notification for
    
    try:
        # Initialize database
        await state.db_manager.initialize()
        
        # Create new run
        direction = "heating" if state.target_temp and state.target_temp > state.current_temp else "cooling"
        state.current_run_id = await state.db_manager.create_run(
            target_temp=state.target_temp or 0.0,
            direction=direction
        )
        logger.info(f"Started new monitoring run with ID: {state.current_run_id}")
        
        while state.monitoring and state.temp_sensor and not state._shutdown_event.is_set():
            try:
                temperature = await state.temp_sensor.async_read_data('Temperature')
                timestamp = datetime.now()
                
                logger.debug(f"Read temperature: {temperature}°C at {timestamp}")
                
                async with state.lock:
                    state.current_temp = temperature
                    state.last_update = timestamp
                    state.temperature_data.append(temperature)
                    state.timestamp_data.append(timestamp.timestamp())
                    state.error_message = None
                    error_count = 0
                    
                    # Log temperature to database
                    await state.db_manager.record_temperature(
                        state.current_run_id,
                        temperature
                    )
                    
                    # Handle notifications if enabled
                    if state.config_manager.ntfy_config.enabled and state.target_temp is not None:
                        temp_diff = abs(temperature - state.target_temp)
                        logger.info(f"Checking notifications - enabled: {state.config_manager.ntfy_config.enabled}, "
                                    f"temp_diff: {temp_diff}, target: {state.target_temp}, "
                                    f"last_notification_temp: {last_notification_temp}")
                        
                        # Target temperature reached (within 0.5°C)
                        if temp_diff <= 0.5 and (last_notification_temp is None or abs(temperature - last_notification_temp) > 0.5):
                            logger.info("Sending target reached notification")
                            success = await state.notification_manager.send_notification(
                                message=f"Target temperature reached: {temperature:.1f}°C",
                                title="Temperature Alert",
                                tags=["thermometer", "target-reached"],
                                priority="default"
                            )
                            logger.info(f"Notification sent successfully: {success}")
                            if success:
                                last_notification_temp = temperature
                            
                        # Approaching target (within 2.0°C)
                        elif temp_diff <= 2.0 and temp_diff > 0.5 and (last_notification_temp is None or abs(temperature - last_notification_temp) > 1.0):
                            await state.notification_manager.send_notification(
                                message=f"Approaching target temperature! Current: {temperature:.1f}°C",
                                title="Temperature Warning",
                                tags=["thermometer", "approaching"],
                                priority="low"
                            )
                            last_notification_temp = temperature
                            
                        # Temperature exceeded target by more than 2.0°C
                        elif temperature > state.target_temp + 2.0 and (last_notification_temp is None or temperature - last_notification_temp > 2.0):
                            await state.notification_manager.send_notification(
                                message=f"Temperature exceeded target by {(temperature - state.target_temp):.1f}°C! Current: {temperature:.1f}°C",
                                title="Temperature Alert",
                                tags=["thermometer", "exceeded"],
                                priority="high"
                            )
                            last_notification_temp = temperature
                
                logger.debug(f"Updated state and logged temperature: {state.current_temp}°C")
                await asyncio.sleep(1)
                
            except Exception as e:
                error_count += 1
                error_msg = f"Error reading temperature: {str(e)}"
                logger.error(error_msg, exc_info=True)
                
                async with state.lock:
                    state.error_message = error_msg
                
                if error_count >= MAX_ERRORS:
                    logger.error("Max errors reached, stopping monitoring")
                    if state.config_manager.ntfy_config.enabled:
                        await state.notification_manager.send_notification(
                            message="Temperature monitoring stopped due to errors",
                            title="Monitoring Error",
                            tags=["thermometer", "error"],
                            priority="high"
                        )
                    state.monitoring = False
                    break
                
                await asyncio.sleep(1)
    except Exception as e:
        logger.error(f"Error in monitoring task: {str(e)}", exc_info=True)
        if state.config_manager.ntfy_config.enabled:
            await state.notification_manager.send_notification(
                message=f"Monitoring error: {str(e)}",
                title="System Error",
                tags=["thermometer", "error"],
                priority="high"
            )
        raise
    finally:
        logger.info("Temperature monitoring stopped")



async def update_display():
    """Update the temperature display"""
    logger.debug(
        f"Updating display - Current: {state.current_temp}°C, "
        f"Target: {state.target_temp}°C, "
        f"Last Update: {state.last_update}"
    )
    display_html = temp_monitor_ui(
        state.current_temp, 
        state.target_temp, 
        state.last_update,
        state.error_message,
        state.config_manager.ntfy_config.enabled
    )
    return display_html

async def update_chart():
    """Update the temperature chart"""
    logger.debug(f"Updating chart with {len(state.temperature_data)} data points")
    chart_data = {
        "data": [
            {
                "x": [datetime.fromtimestamp(t).strftime('%Y-%m-%d %H:%M:%S') 
                     for t in state.timestamp_data],
                "y": state.temperature_data,
                "type": "scatter",
                "name": "Temperature"
            },
            {
                "x": [datetime.fromtimestamp(t).strftime('%Y-%m-%d %H:%M:%S') 
                     for t in state.timestamp_data],
                "y": [state.target_temp] * len(state.timestamp_data),
                "type": "scatter",
                "name": "Target",
                "line": {"dash": "dash"}
            }
        ],
        "layout": {
            "title": "Temperature vs Time",
            "xaxis": {"title": "Time"},
            "yaxis": {"title": "Temperature (°C)"}
        }
    }
    return Script(f"Plotly.newPlot('temperature-chart', {json.dumps(chart_data)});")

@rt("/temperature-update")
async def get():
    """Handle temperature display updates"""
    return temp_monitor_ui(state.current_temp, state.target_temp, state.last_update)


@rt("/temperature-stream")
async def get():
    """Server-sent events endpoint for real temperature updates"""
    logger.info("Real temperature SSE endpoint called")
    
    async def real_event_generator():
        last_temp = None
        logger.info("Real event generator starting")
        
        while state.monitoring and not state._shutdown_event.is_set():
            try:
                async with state.lock:
                    current_temp = state.current_temp
                    target_temp = state.target_temp
                    last_update = state.last_update
                    error_msg = state.error_message
                logger.info(f"Current temp: {current_temp}°C {last_update} {error_msg}")
                
                # if current_temp != last_temp:
                last_temp = current_temp
                logger.debug(f"Temperature changed to: {current_temp}°C")
                
                # Generate the updated display HTML
                display = temp_monitor_ui(
                    current_temp=current_temp,
                    target_temp=target_temp,
                    last_update=last_update,
                    error_message=error_msg
                )
                
                # Convert the display to HTML FT component
                html_content = Article(display)

                # Log the HTML content for debugging
                logger.debug(f"Generated HTML content: {html_content}")
                
                # Send the HTML content as SSE message
                yield sse_message(html_content)
                # else:
                #     # Send heartbeat to keep connection alive
                #     yield ":\n\n"
                    
                await asyncio.sleep(2)
                
            except asyncio.CancelledError:
                logger.info("Real generator cancelled")
                break
            except Exception as e:
                logger.error(f"Error in real generator: {str(e)}", exc_info=True)
                yield sse_message(f"Error: {str(e)}")
                continue

    return EventStream(real_event_generator())

@rt("/test-temperature-stream")
async def get():
    """Test SSE endpoint that generates dummy temperature values"""
    logger.info("Test SSE endpoint called")
    
    async def test_event_generator():
        import math
        temp = 20.0
        counter = 0
        
        while True:
            try:
                # Generate a sine wave temperature pattern
                current_temp = temp + 2 * math.sin(counter / 10)
                current_time = datetime.now()
                
                async with state.lock:
                    # Update state
                    state.current_temp = current_temp
                    state.last_update = current_time
                    
                    # Generate the updated display HTML
                    display = temp_monitor_ui(
                        current_temp=current_temp,
                        target_temp=state.target_temp,
                        last_update=current_time,
                        error_message=None
                    )
                    
                    # Convert the display to HTML FT component
                    html_content = Article(display)

                    # Log the HTML content for debugging
                    logger.debug(f"Generated HTML content: {html_content}")
                    
                    # Send the HTML content as SSE message
                    yield sse_message(html_content)
                
                counter += 1
                await asyncio.sleep(1)
                
            except asyncio.CancelledError:
                logger.info("Test generator cancelled")
                break
            except Exception as e:
                logger.error(f"Error in test generator: {str(e)}", exc_info=True)
                yield sse_message(f"Error: {str(e)}")
                continue

    return EventStream(test_event_generator())



async def cleanup():
    """Cleanup function to disconnect device and stop monitoring"""
    logger.info("Starting cleanup...")
    
    # Signal shutdown to all tasks
    state._shutdown_event.set()
    
    # Stop monitoring
    state.monitoring = False
    
    # Cancel all active tasks
    tasks = list(state.active_tasks)
    if tasks:
        for task in tasks:
            if not task.done():
                task.cancel()
        
        await asyncio.gather(*tasks, return_exceptions=True)
    
    # Close database connection
    if state.db_manager:
        await state.db_manager.close()
    
    # Disconnect device
    await state.disconnect_current_device()
    
    logger.info("Cleanup completed")

def signal_handler(sig, frame):
    """Handle shutdown signals"""
    logger.info(f"Received signal {sig}")
    
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
    async def shutdown():
        await cleanup()
        loop.stop()
    
    try:
        if loop.is_running():
            loop.create_task(shutdown())
        else:
            loop.run_until_complete(cleanup())
    except Exception as e:
        logger.error(f"Error during cleanup: {str(e)}", exc_info=True)
    finally:
        logger.info("Shutting down...")
        sys.exit(0)

# Register signal handlers
signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

# Add new route to handle notification toggle
@rt("/toggle-notifications")
async def post(notifications_enabled: Optional[str] = None):
    """Handle toggling notifications"""
    # Convert string form value to boolean
    enabled = notifications_enabled == "on"
    logger.info(f"Toggling notifications: {enabled} (raw value: {notifications_enabled})")
    logger.info(f"Current ntfy config: {state.config_manager.ntfy_config}")
    
    try:
        state.config_manager.update_ntfy_config(enabled=enabled)
        logger.info(f"Updated ntfy config: {state.config_manager.ntfy_config}")
        return ""  # Empty response as we're using hx-swap="none"
    except Exception as e:
        logger.error(f"Error toggling notifications: {e}", exc_info=True)
        return "Error updating notification settings"

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Temperature Monitor")
    parser.add_argument(
        "--test-mode", 
        action="store_true",
        help="Run in test mode with simulated device"
    )
    args = parser.parse_args()
    
    try:
        # Initialize device class before starting server
        initialize_device_class(args.test_mode)
        
        if DeviceClass is None:
            raise RuntimeError("Device class not initialized properly")
            
        logger.info(f"Starting server in {'test' if TEST_MODE else 'normal'} mode")
        serve()
    except Exception as e:
        logger.error(f"Failed to start server: {e}")
        sys.exit(1)