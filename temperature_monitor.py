import asyncio
from asyncio import Lock
from typing import Optional, List, Dict, Any, Set, AsyncGenerator
from datetime import datetime
import json
import signal
import sys
import logging
from collections import deque
from dataclasses import dataclass

from fasthtml.common import *
from asyncpascodevice import AsyncPASCODevice
from starlette.responses import StreamingResponse

# Add at the start of the file after imports
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(funcName)s - %(message)s'
)
# Set bleak backend logging to WARNING level
logging.getLogger('bleak.backends.bluezdbus.manager').setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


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
    current_temp: Optional[float] = None, 
    target_temp: Optional[float] = None, 
    last_update: Optional[datetime] = None,
    error_message: Optional[str] = None
) -> Article:
    """Create temperature monitor UI component"""
    return Article(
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
        cls="p-4 bg-gray-100 rounded-lg"
    )

# Create FastHTML app
app, rt = fast_app()

@dataclass
class AppState:
    """Thread-safe application state"""
    def __init__(self):
        self.current_temp: Optional[float] = None
        self.target_temp: Optional[float] = None
        self.last_update: Optional[datetime] = None
        self.monitoring: bool = False
        self.temp_sensor: Optional[AsyncPASCODevice] = None
        self.temperature_data: deque = deque(maxlen=3600)
        self.timestamp_data: deque = deque(maxlen=3600)
        self.found_devices: List[Any] = []
        self.error_message: Optional[str] = None
        self.lock: Lock = Lock()
        self.active_tasks: set = set()
        self._shutdown_event = asyncio.Event()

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
            # Store reference to avoid race condition
            current_sensor = self.temp_sensor
            self.temp_sensor = None  # Clear reference immediately
            
            if current_sensor is not None:
                try:
                    await current_sensor.disconnect()
                    logger.info("Disconnected from current device")
                except Exception as e:
                    logger.error(f"Error disconnecting device: {e}", exc_info=True)


# Create app state
state = AppState()

async def create_ble_device() -> AsyncPASCODevice:
    """
    Creates and initializes an AsyncPASCODevice instance.
    
    Returns:
        AsyncPASCODevice: Initialized PASCO BLE device instance
    """
    return AsyncPASCODevice()

async def safe_scan(device: AsyncPASCODevice) -> list:
    """
    Performs a BLE scan safely in an async context.
    
    Args:
        device: AsyncPASCODevice instance to use for scanning
    
    Returns:
        list: List of found BLE devices
    """
    try:
        return await AsyncPASCODevice.scan()
    except Exception as e:
        logger.error(f"Error during async scan: {str(e)}", exc_info=True)
        raise


@rt("/")
def get():
    """Main page route"""
    return Titled(
        "Temperature Monitor",
        Script(src="https://unpkg.com/htmx.org@1.9.6"),
        Script(src="https://unpkg.com/htmx-ext-sse@2.2.1/sse.js"),
        Main(
            Section(
                # H1("Temperature Monitor", cls="text-3xl font-bold mb-6"),
                # Device scanning section
                Div(
                    Button(
                        "Scan for Devices",
                        cls="bg-blue-500 text-white px-4 py-2 rounded",
                        hx_post="/scan",
                        hx_target="#device-list"
                    ),
                    Div(id="device-list", cls="mt-4"),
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
                cls="container"
            )
        )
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
            return Div("No devices found", cls="error")
        
        # Store found devices in state
        state.found_devices = found_devices
        
        logger.debug(f"Found {len(found_devices)} devices: {[device.name for device in found_devices]}")
        return Div(
            H3("Found Devices:", cls="font-bold mb-2"),
            Ul(
                *[Li(
                    Button(
                        f"Connect to {device.name}",
                        hx_post=f"/connect/{i}",
                        hx_target="#device-list",
                        cls="bg-blue-500 text-white px-3 py-1 rounded text-sm"
                    ),
                    cls="mb-2"
                ) for i, device in enumerate(found_devices)],
                cls="list-none"
            )
        )
    except Exception as e:
        logger.error(f"Error during device scan: {str(e)}", exc_info=True)
        return Div(f"Error scanning: {str(e)}", cls="error")

async def safe_connect(device_to_connect: Any) -> Optional[AsyncPASCODevice]:
    """
    Safely connects to a BLE device in an async context.
    
    Args:
        device_to_connect: The BLEDevice to connect to
    
    Returns:
        Optional[AsyncPASCODevice]: Connected device instance or None if connection fails
    """
    try:
        logger.info(f"Attempting to connect to device: {device_to_connect.name}")
        connected_device = await AsyncPASCODevice.connect(device_to_connect)
        
        if connected_device:
            logger.info(f"Successfully connected to device {device_to_connect.name}")
            return connected_device
        else:
            logger.warning(f"Connection failed to device {device_to_connect.name}")
            return None
            
    except Exception as e:
        logger.error(f"Error during connect: {str(e)}", exc_info=True)
        return None


@rt("/connect/{device_index}")
async def post(device_index: int):
    """Handle device connection with proper cleanup"""
    logger.info(f"Attempting to connect to device at index {device_index}")
    try:
        if not state.found_devices:
            return Div("Please scan for devices first", cls="error")
            
        # Disconnect existing device first
        await state.disconnect_current_device()
            
        device = state.found_devices[device_index]
        connected_device = await safe_connect(device)
        
        if connected_device:
            async with state.lock:
                state.temp_sensor = connected_device
                state.error_message = None
            return Div(
                f"Connected to {device.name}",
                cls="success",
                id="connection-status"
            )
        else:
            return Div("Failed to connect", cls="error")
    except Exception as e:
        logger.error(f"Error connecting to device: {str(e)}", exc_info=True)
        return Div(f"Error connecting: {str(e)}", cls="error")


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
            
            logger.debug(f"Updated state with temperature: {state.current_temp}°C")
            
            if state.target_temp and temperature > state.target_temp:
                logger.warning(
                    f"Temperature alert: {temperature}°C exceeds target of {state.target_temp}°C"
                )
            
            await asyncio.sleep(1)
            
        except Exception as e:
            error_count += 1
            error_msg = f"Error reading temperature: {str(e)}"
            logger.error(error_msg, exc_info=True)
            
            async with state.lock:
                state.error_message = error_msg
            
            if error_count >= MAX_ERRORS:
                logger.error("Max errors reached, stopping monitoring")
                state.monitoring = False
                break
            
            await asyncio.sleep(1)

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
        state.error_message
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

if __name__ == "__main__":
    serve()