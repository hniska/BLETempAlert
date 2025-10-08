"""
ABOUTME: Unified FastHTML routes for the temperature monitoring application.
ABOUTME: Serves UI, SSE stream, and HTMX endpoints for sensors and alerts.
"""
from fasthtml.common import *
from starlette.responses import StreamingResponse
import asyncio
import json
from typing import Dict, Any
from datetime import datetime

from unified_state import UnifiedSensorState, SensorConfig, AlertType
from unified_components import main_layout, loading_state, error_state, sensor_card, configuration_panel

# Import BLE scanning functionality
try:
    from device_utils import initialize_device_class, DeviceClass, safe_scan
    from asyncpascodevice import AsyncPASCODevice
    from test_utils import MockPASCODevice, MockBLEDevice
    BLE_AVAILABLE = True
except ImportError as e:
    print(f"Warning: BLE functionality not available in routes: {e}")
    BLE_AVAILABLE = False


def sse_message(content) -> str:
    """Convert FastHTML content to SSE message format"""
    if hasattr(content, '__html__'):
        # FastHTML component with __html__ method
        html_str = str(content.__html__())
    elif hasattr(content, '__str__'):
        # String or object with string representation
        html_str = str(content)
    else:
        # Fallback to string conversion
        html_str = str(content)
    
    return format_sse_event("message", html_str)


def format_sse_event(event: str, data: str) -> str:
    """Format a server-sent event according to the SSE spec with proper multi-line handling"""
    # Handle multi-line data by prefixing each line with "data: "
    data_lines = data.split('\n')
    message_parts = [f"event: {event}"]
    
    # Add each line of data as a separate "data:" field
    for line in data_lines:
        message_parts.append(f"data: {line}")
    
    message_parts.extend([
        f"id: {datetime.now().timestamp()}",
        "retry: 15000",  # Optional retry interval
        ""  # Blank line to indicate the end of the message
    ])
    
    return "\n".join(message_parts) + "\n\n"


# Global state instance (will be injected by main app)
app_state: UnifiedSensorState = None


def set_app_state(state: UnifiedSensorState):
    """Set the global app state."""
    global app_state
    app_state = state


def create_unified_routes(app: FastHTML):
    """Create unified routes for the application."""
    
    @app.get("/")
    def main_page(test: bool = False, no_dialogs: bool = False):
        """Single unified page that adapts to sensor configuration."""
        if app_state is None:
            return error_state("Application not initialized")
        
        try:
            test_mode_active = bool(test)
            no_blocking_dialogs = bool(no_dialogs) and test_mode_active
            return Html(
                Head(
                    Title("Temperature Monitor"),
                    Meta(charset="utf-8"),
                    Meta(name="viewport", content="width=device-width, initial-scale=1"),
                    # PicoCSS for base styling
                    Link(rel="stylesheet", href="https://cdn.jsdelivr.net/npm/@picocss/pico@1/css/pico.min.css"),
                    # HTMX for dynamic updates
                    Script(src="https://unpkg.com/htmx.org@1.9.12/dist/htmx.min.js"),
                    # Enhanced SSE implementation with comprehensive logging
                    Script(f"""
                        function setupSSE() {
                            console.log('🔧 [SSE] Starting setup...');
                            console.log('🔧 [SSE] Document ready state:', document.readyState);
                            
                            const sensorGrid = document.getElementById('dashboard-sensor-grid');
                            if (!sensorGrid) {
                                console.error('❌ [SSE] dashboard-sensor-grid element not found in DOM');
                                console.log('🔍 [SSE] Available elements with IDs:', 
                                    Array.from(document.querySelectorAll('[id]')).map(el => el.id));
                                return;
                            }
                            
                            console.log('✅ [SSE] Found sensor-grid element:', sensorGrid);
                            console.log('🔧 [SSE] Current grid content length:', sensorGrid.innerHTML.length);
                            
                            console.log('🌐 [SSE] Creating EventSource for /temperature-stream...');
                            const eventSource = new EventSource('/temperature-stream');
                            
                            eventSource.onopen = function(event) {
                                console.log('✅ [SSE] Connection opened successfully');
                                console.log('🔍 [SSE] Connection readyState:', eventSource.readyState);
                            };
                            
                            eventSource.onmessage = function(event) {
                                console.log('📨 [SSE] Message received!');
                                console.log('📋 [SSE] Event data type:', typeof event.data);
                                console.log('📏 [SSE] Data length:', event.data.length);
                                console.log('📄 [SSE] First 200 chars:', event.data.substring(0, 200));
                                
                                try {
                                    const oldContent = sensorGrid.innerHTML;
                                    sensorGrid.innerHTML = event.data;
                                    const newContent = sensorGrid.innerHTML;
                                    
                                    console.log('✅ [SSE] Grid updated successfully');
                                    console.log('📊 [SSE] Content changed:', oldContent.length, '->', newContent.length);
                                    
                                    // Verify the update worked
                                    const sensorCards = sensorGrid.querySelectorAll('[id*="sensor-"]');
                                    console.log('🎯 [SSE] Sensor cards found:', sensorCards.length);
                                    
                                } catch (error) {
                                    console.error('❌ [SSE] Error updating sensor grid:', error);
                                    console.error('❌ [SSE] Error stack:', error.stack);
                                }
                            };
                            
                            eventSource.onerror = function(error) {
                                console.error('❌ [SSE] Connection error occurred');
                                console.error('🔍 [SSE] ReadyState:', eventSource.readyState);
                                console.error('📝 [SSE] Error object:', error);
                                
                                // Log connection state meanings
                                const states = {0: 'CONNECTING', 1: 'OPEN', 2: 'CLOSED'};
                                console.log('🔍 [SSE] Connection state:', states[eventSource.readyState] || 'UNKNOWN');
                            };
                            
                            // Additional debugging
                            window._sseDebug = {
                                eventSource: eventSource,
                                sensorGrid: sensorGrid,
                                testMode: {str(test_mode_active).lower()},
                                testUpdate: function(htmlContent) {
                                    console.log('🧪 [SSE] Testing manual update...');
                                    sensorGrid.innerHTML = htmlContent || '<div>Test content</div>';
                                }
                            };
                            
                            console.log('🔧 [SSE] Setup complete. Debug object available as window._sseDebug');
                            
                            // Clean up on page unload
                            window.addEventListener('beforeunload', function() {
                                console.log('🚪 [SSE] Page unloading, closing connection...');
                                eventSource.close();
                            });
                        }
                        
                        // Setup HTMX trigger listener for sensor list refresh
                        function setupHTMXTriggers() {
                            console.log('🔧 [HTMX] Setting up trigger listeners...');
                            
                            // Listen for refreshSensorList trigger
                            document.body.addEventListener('refreshSensorList', function(event) {
                                console.log('🔄 [HTMX] Received refreshSensorList trigger');
                                
                                const sensorListElement = document.getElementById('settings-sensor-list');
                                if (sensorListElement) {
                                    console.log('✅ [HTMX] Found sensor list element, refreshing...');
                                    // Use HTMX to refresh the sensor list
                                    htmx.ajax('GET', '/refresh-sensor-list', {
                                        target: '#settings-sensor-list',
                                        swap: 'outerHTML'
                                    });
                                } else {
                                    console.log('⚠️ [HTMX] Sensor list element not found in DOM');
                                }
                            });
                            
                            // Listen for refreshSensorGrid trigger
                            document.body.addEventListener('refreshSensorGrid', function(event) {
                                console.log('🔄 [HTMX] Received refreshSensorGrid trigger');
                                
                                const sensorGridElement = document.getElementById('dashboard-sensor-grid');
                                if (sensorGridElement) {
                                    console.log('✅ [HTMX] Found sensor grid element, refreshing...');
                                    // Use HTMX to refresh the sensor grid
                                    htmx.ajax('GET', '/refresh-sensor-grid', {
                                        target: '#dashboard-sensor-grid',
                                        swap: 'outerHTML'
                                    });
                                } else {
                                    console.log('⚠️ [HTMX] Sensor grid element not found in DOM');
                                }
                            });
                        }
                        
                        // Try to setup immediately or on DOMContentLoaded
                        console.log('🏁 [SSE] Script loaded, document state:', document.readyState);
                        if (document.readyState === 'loading') {
                            console.log('⏳ [SSE] Waiting for DOMContentLoaded...');
                            document.addEventListener('DOMContentLoaded', function() {
                                setupSSE();
                                setupHTMXTriggers();
                            });
                        } else {
                            console.log('🚀 [SSE] DOM already ready, setting up immediately...');
                            setupSSE();
                            setupHTMXTriggers();
                        }
                        {("window.TEST = { enabled: true, noBlockingDialogs: " + ("true" if no_blocking_dialogs else "false") + " };" ) if test_mode_active else ""}
                    """),
                    # Custom CSS for responsive design
                    Style("""
                        :root {
                            --primary-color: #007bff;
                            --success-color: #28a745;
                            --warning-color: #ffc107;
                            --danger-color: #dc3545;
                            --info-color: #17a2b8;
                        }
                        
                        body {
                            margin: 0;
                            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                            background-color: #f8f9fa;
                        }
                        
                        .container {
                            max-width: 1200px;
                            margin: 0 auto;
                            padding: 0 16px;
                        }
                        
                        .loading-spinner {
                            display: inline-block;
                            width: 20px;
                            height: 20px;
                            border: 3px solid #f3f3f3;
                            border-top: 3px solid #007bff;
                            border-radius: 50%;
                            animation: spin 1s linear infinite;
                        }
                        
                        @keyframes spin {
                            0% { transform: rotate(0deg); }
                            100% { transform: rotate(360deg); }
                        }
                        
                        .htmx-request .loading-spinner {
                            display: inline-block;
                        }
                        
                        .htmx-request button {
                            opacity: 0.7;
                            cursor: not-allowed;
                        }
                    """)
                ),
                Body(
                    main_layout(app_state)
                )
            )
        except Exception as e:
            return error_state(f"Error rendering page: {str(e)}")
    
    @app.get("/temperature-stream")
    async def temperature_stream():
        """Server-Sent Events stream for real-time temperature updates."""
        if app_state is None:
            return Response("Application not initialized", status_code=500)
        
        async def generate_stream():
            """Generate SSE stream."""
            from unified_components import sensor_grid
            
            while True:
                try:
                    # Debug: Check app state
                    sensor_count = app_state.get_sensor_count() if app_state else 0
                    print(f"[SSE DEBUG] App state: {app_state is not None}, Sensor count: {sensor_count}")
                    
                    if app_state:
                        sensors = app_state.get_all_sensors()
                        print(f"[SSE DEBUG] Sensors: {list(sensors.keys())}")
                        for sensor_id, sensor in sensors.items():
                            print(f"[SSE DEBUG] Sensor {sensor_id}: {sensor.name}, temp: {sensor.temperature}, connected: {sensor.connected}")
                    
                    # Generate updated dashboard sensor grid HTML
                    from unified_components import dashboard_sensor_grid
                    updated_grid = dashboard_sensor_grid(app_state)
                    
                    # Debug the generated HTML
                    grid_html = str(updated_grid.__html__()) if hasattr(updated_grid, '__html__') else str(updated_grid)
                    print(f"[SSE DEBUG] Generated HTML length: {len(grid_html)}")
                    print(f"[SSE DEBUG] First 200 chars: {grid_html[:200]}")
                    
                    # Send using the proper SSE message format
                    yield sse_message(updated_grid)
                    
                    # Wait before next update
                    await asyncio.sleep(2)  # Update every 2 seconds
                    
                except Exception as e:
                    print(f"[SSE ERROR] {str(e)}")
                    # Send error message
                    error_html = f'<div style="color: red;">Error: {str(e)}</div>'
                    yield format_sse_event("error", error_html)
                    await asyncio.sleep(5)  # Wait longer after error
        
        return StreamingResponse(
            generate_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET",
                "Access-Control-Allow-Headers": "Cache-Control",
                "X-Accel-Buffering": "no"  # Disable nginx buffering
            }
        )
    
    @app.post("/update-sensor-config")
    async def update_sensor_config(request):
        """Update sensor configuration via HTMX."""
        if app_state is None:
            return Response("Application not initialized", status_code=500)
        
        try:
            # Parse form data
            form_data = await request.form()
            sensor_id = form_data.get("sensor_id")
            
            if not sensor_id or sensor_id not in app_state.sensors:
                return Response("Sensor not found", status_code=404)
            
            # Validate and convert form data
            config_data = {}
            
            # Temperature thresholds
            try:
                min_temp = float(form_data.get("min_temp", 20.0))
                max_temp = float(form_data.get("max_temp", 25.0))
                
                if min_temp >= max_temp:
                    raise ValueError("Minimum temperature must be less than maximum temperature")
                
                config_data["min_temp"] = min_temp
                config_data["max_temp"] = max_temp
            except (ValueError, TypeError) as e:
                return Response(f"Invalid temperature values: {e}", status_code=400)
            
            
            # Alert settings
            config_data["alert_enabled"] = form_data.get("alert_enabled") == "on"
            
            try:
                cooldown = int(form_data.get("alert_cooldown_minutes", 5))
                if cooldown < 1 or cooldown > 60:
                    raise ValueError("Cooldown must be between 1 and 60 minutes")
                config_data["alert_cooldown_minutes"] = cooldown
            except (ValueError, TypeError) as e:
                return Response(f"Invalid cooldown value: {e}", status_code=400)
            
            # Handle sensor name update
            sensor_name = form_data.get("sensor_name", "").strip()
            if sensor_name:
                # Update sensor name (this might need to be added to the state manager)
                current_sensor = app_state.get_sensor(sensor_id)
                if current_sensor:
                    current_sensor.name = sensor_name
            
            # Update sensor configuration
            app_state.update_sensor_config(sensor_id, config_data)
            
            # Return updated settings sensor card with trigger to refresh dashboard
            from unified_components import settings_sensor_card
            from fasthtml.common import Response as FHResponse
            sensor = app_state.get_sensor(sensor_id)
            
            settings_html = settings_sensor_card(sensor)
            html_content = settings_html.__html__() if hasattr(settings_html, '__html__') else str(settings_html)
            
            response = FHResponse(html_content, media_type="text/html")
            # Trigger dashboard sensor grid update to reflect new range values
            response.headers["HX-Trigger"] = "refreshSensorGrid"
            return response
            
        except Exception as e:
            return Response(f"Configuration update failed: {str(e)}", status_code=500)
    
    @app.post("/add-sensor")
    async def add_sensor(request):
        """Add new sensor via HTMX."""
        if app_state is None:
            return Response("Application not initialized", status_code=500)
        
        try:
            form_data = await request.form()
            sensor_name = form_data.get("sensor_name", "").strip()
            device_type = form_data.get("device_type", "ps3225")
            
            if not sensor_name:
                return Response("Sensor name is required", status_code=400)
            
            # Generate unique sensor ID
            import time
            sensor_id = f"sensor_{int(time.time())}"
            
            if sensor_id in app_state.sensors:
                return Response("Sensor already exists", status_code=400)
            
            # Create default configuration
            config = SensorConfig()
            
            # Add sensor to state
            app_state.add_sensor(sensor_id, sensor_name, config)
            
            # Return updated settings sensor card with trigger for dashboard update
            from unified_components import settings_sensor_card
            from fasthtml.common import Response as FHResponse
            
            sensor = app_state.get_sensor(sensor_id)
            settings_html = settings_sensor_card(sensor)
            html_content = settings_html.__html__() if hasattr(settings_html, '__html__') else str(settings_html)
            
            response = FHResponse(html_content, media_type="text/html")
            # Trigger dashboard update to show new sensor card
            response.headers["HX-Trigger"] = "refreshSensorGrid"
            return response
            
        except Exception as e:
            return Response(f"Failed to add sensor: {str(e)}", status_code=500)
    
    @app.delete("/remove-sensor/{sensor_id}")
    async def remove_sensor(sensor_id: str):
        """Remove sensor via HTMX."""
        if app_state is None:
            return Response("Application not initialized", status_code=500)
        
        try:
            if sensor_id not in app_state.sensors:
                return Response("Sensor not found", status_code=404)
            
            app_state.remove_sensor(sensor_id)
            
            # Return updated settings sensor list with triggers for both updates
            from unified_components import settings_sensor_list
            from fasthtml.common import Response as FHResponse
            
            settings_html = settings_sensor_list(app_state)
            html_content = settings_html.__html__() if hasattr(settings_html, '__html__') else str(settings_html)
            
            response = FHResponse(html_content, media_type="text/html")
            # Trigger both sensor list refresh (already handled by return) and dashboard update
            response.headers["HX-Trigger"] = "refreshSensorGrid"
            return response
            
        except Exception as e:
            return Response(f"Failed to remove sensor: {str(e)}", status_code=500)
    
    @app.get("/health")
    def health_check():
        """Health check endpoint."""
        if app_state is None:
            return {"status": "error", "message": "Application not initialized"}
        
        summary = app_state.get_summary()
        return {
            "status": "ok",
            "timestamp": datetime.now().isoformat(),
            "sensors": summary
        }
    
    @app.get("/api/sensors")
    def get_sensors_api():
        """API endpoint to get all sensor data."""
        if app_state is None:
            return Response("Application not initialized", status_code=500)
        
        return app_state.to_dict()
    
    @app.get("/api/alerts")
    def get_alerts_api():
        """API endpoint to get active alerts."""
        if app_state is None:
            return Response("Application not initialized", status_code=500)
        
        alerts = app_state.get_active_alerts()
        return {"alerts": [alert.to_dict() for alert in alerts]}
    
    @app.post("/scan-sensors")
    async def scan_sensors(request):
        """Scan for available PASCO sensors via BLE."""
        if app_state is None:
            return Response("Application not initialized", status_code=500)
        
        try:
            # Check if we have BLE functionality
            if not BLE_AVAILABLE:
                return Div(
                    H4("BLE Scanner"),
                    P("BLE functionality not available. Running in test mode."),
                    *create_mock_sensor_list(),
                    id="scan-results",
                    cls="sensor-scan-results"
                )
            
            # Get form data to determine test mode
            form_data = await request.form()
            test_mode = form_data.get("test_mode", "false").lower() == "true"
            
            print(f"Starting sensor scan (test_mode: {test_mode})...")
            
            # Initialize device class based on test mode
            initialize_device_class(test_mode=test_mode)
            
            # Perform scan using initialized device class
            print(f"Web scan: {'Test' if test_mode else 'Real'} mode - using initialized device class")
            # Import DeviceClass from the module directly to get the updated value
            from device_utils import DeviceClass
            current_device_class = DeviceClass
            if current_device_class is None:
                raise RuntimeError("Device class not initialized. Did you call initialize_device_class()?")
            
            found_devices = await current_device_class.scan()
            
            print(f"Scan complete. Found {len(found_devices)} devices")
            
            # Create scan results UI
            scan_results = create_scan_results_ui(found_devices)
            
            return scan_results
            
        except Exception as e:
            print(f"Error during sensor scan: {e}")
            return Div(
                H4("Scan Error"),
                P(f"Error during sensor scan: {str(e)}", style="color: red;"),
                P("Please try again or check your system configuration."),
                id="scan-results",
                cls="sensor-scan-error"
            )
    
    @app.get("/refresh-sensor-grid")
    async def refresh_sensor_grid():
        """Refresh the sensor grid on the dashboard."""
        if app_state is None:
            return Response("Application not initialized", status_code=500)
        
        try:
            from unified_components import dashboard_sensor_grid
            return dashboard_sensor_grid(app_state)
        except Exception as e:
            print(f"Error refreshing sensor grid: {e}")
            return Response(f"Error refreshing sensor grid: {str(e)}", status_code=500)
    
    @app.get("/refresh-sensor-list")
    async def refresh_sensor_list():
        """Refresh the sensor configuration list in settings."""
        if app_state is None:
            return Response("Application not initialized", status_code=500)
        
        try:
            from unified_components import settings_sensor_list
            return settings_sensor_list(app_state)
        except Exception as e:
            print(f"Error refreshing sensor list: {e}")
            return Response(f"Error refreshing sensor list: {str(e)}", status_code=500)
    
    @app.post("/dismiss-alert")
    async def dismiss_alert(request):
        """Dismiss a specific alert via HTMX."""
        if app_state is None:
            return Response("Application not initialized", status_code=500)
        
        try:
            form_data = await request.form()
            sensor_id = form_data.get("sensor_id")
            alert_type_str = form_data.get("alert_type")
            
            if not sensor_id or not alert_type_str:
                return Response("Sensor ID and alert type are required", status_code=400)
            
            # Convert alert type string back to enum
            from unified_state import AlertType
            alert_type = AlertType(alert_type_str)
            
            # Clear the specific alert
            app_state.clear_alert(sensor_id, alert_type)
            
            print(f"Dismissed alert: {sensor_id} - {alert_type_str}")
            
            # Return updated alert display with trigger to update sensor grid
            from unified_components import alert_display
            from fasthtml.common import Response as FHResponse
            
            alert_html = alert_display(app_state)
            html_content = alert_html.__html__() if hasattr(alert_html, '__html__') else str(alert_html)
            
            response = FHResponse(html_content, media_type="text/html")
            # Trigger sensor grid update to reflect alert status changes
            response.headers["HX-Trigger"] = "refreshSensorGrid"
            return response
            
        except Exception as e:
            print(f"Error dismissing alert: {e}")
            return Response(f"Failed to dismiss alert: {str(e)}", status_code=500)
    
    @app.post("/connect-sensor")
    async def connect_sensor(request):
        """Connect to a specific sensor from scan results."""
        if app_state is None:
            return Response("Application not initialized", status_code=500)
        
        try:
            form_data = await request.form()
            device_name = form_data.get("device_name")
            device_address = form_data.get("device_address")
            sensor_name = form_data.get("sensor_name", device_name)
            
            if not device_name or not device_address:
                return Response("Device name and address are required", status_code=400)
            
            print(f"Connecting to sensor: {device_name} ({device_address})")
            
            # Generate unique sensor ID
            import time
            sensor_id = f"sensor_{int(time.time())}"
            
            # Create default configuration
            config = SensorConfig()
            
            # Add sensor to state
            app_state.add_sensor(sensor_id, sensor_name, config)
            
            # Establish device connection (real or mock)
            if BLE_AVAILABLE:
                # Create mock BLE device for connection
                from test_utils import MockBLEDevice
                mock_ble_device = MockBLEDevice(device_name, device_address)
                
                # Import DeviceClass from the module directly to get the updated value
                from device_utils import DeviceClass, TEST_MODE
                
                if DeviceClass and TEST_MODE:
                    # Connect to mock device
                    connected_device = await DeviceClass.connect(mock_ble_device)
                    print(f"Connected to mock device: {connected_device.name}")
                    # Store the connected device for temperature reading
                    app_state.set_sensor_device(sensor_id, connected_device)
                elif DeviceClass and not TEST_MODE:
                    # Real device connection would go here
                    # For now, we'll simulate successful connection
                    print(f"Would connect to real device: {device_name}")
                    pass
            
            # Mark sensor as connected in state
            app_state.set_sensor_connection(sensor_id, True)
            
            print(f"Successfully added sensor: {sensor_name} with ID: {sensor_id}")
            
            # Return success message with HX-Trigger to refresh sensor list
            success_message = Div(
                H4("Connection Successful"),
                P(f"Successfully connected to {sensor_name}"),
                P("You can now configure this sensor in the Settings tab."),
                Button("Scan Again", 
                       hx_post="/scan-sensors",
                       hx_target="#scan-results",
                       hx_vals='{"test_mode": "true"}'),
                id="connection-result",
                cls="connection-success"
            )
            
            # Create response with HX-Trigger header to update sensor list
            from fasthtml.common import Response as FHResponse
            # Use __html__() method to properly convert FastHTML component to HTML string
            html_content = success_message.__html__() if hasattr(success_message, '__html__') else str(success_message)
            response = FHResponse(html_content, media_type="text/html")
            response.headers["HX-Trigger"] = "refreshSensorList"
            return response
            
        except Exception as e:
            print(f"Error connecting to sensor: {e}")
            return Div(
                H4("Connection Failed"),
                P(f"Failed to connect to sensor: {str(e)}", style="color: red;"),
                P("Please try again or check your device configuration."),
                id="connection-result",
                cls="connection-error"
            )


def create_scan_results_ui(found_devices) -> Any:
    """Create UI for displaying scan results with improved design."""
    if not found_devices:
        return Div(
            Div(
                Div("🔍", style="font-size: 3rem; margin-bottom: 1rem; opacity: 0.6;"),
                H4("No Sensors Found", style="color: #666; margin-bottom: 1rem;"),
                P("No compatible PASCO sensors were found nearby.", style="color: #888; margin-bottom: 0.5rem;"),
                P("Please ensure your sensors are turned on and in pairing mode.", style="color: #888; margin-bottom: 1.5rem;"),
                Button("🔄 Scan Again", 
                       hx_post="/scan-sensors",
                       hx_target="#scan-results",
                       hx_vals='{"test_mode": "true"}',
                       style="background: #007bff; color: white; padding: 0.75rem 1.5rem; border: none; border-radius: 6px; font-weight: 500; cursor: pointer;"),
                style="text-align: center; padding: 2rem; background: #f8f9fa; border-radius: 8px; border: 1px solid #e9ecef;"
            ),
            id="scan-results",
            cls="sensor-scan-empty"
        )
    
    device_cards = []
    for i, device in enumerate(found_devices):
        device_name = getattr(device, 'name', f'Unknown Device {i+1}')
        device_address = getattr(device, 'address', f'00:00:00:00:00:{i:02d}')
        
        # Determine device type icon and signal strength (mock for now)
        device_icon = "📡" if "PASCO" in device_name else "🔗"
        signal_strength = ["●●●○○", "●●●●○", "●●●●●"][i % 3]  # Mock signal strength
        signal_color = ["#ffc107", "#28a745", "#28a745"][i % 3]  # Amber, green, green
        
        device_card = Div(
            # Header with icon and device info
            Div(
                Div(
                    Span(device_icon, style="font-size: 1.5rem; margin-right: 0.75rem;"),
                    H5(device_name, style="margin: 0; color: #212529; font-weight: 600;"),
                    style="display: flex; align-items: center; margin-bottom: 0.5rem;"
                ),
                Div(
                    Span("Signal: ", style="color: #6c757d; font-size: 0.875rem;"),
                    Span(signal_strength, style=f"color: {signal_color}; font-family: monospace; font-size: 0.875rem;"),
                    style="text-align: right;"
                ),
                style="display: flex; justify-content: space-between; align-items: flex-start;"
            ),
            
            # Device details
            Div(
                Div(
                    Span("📍 ", style="margin-right: 0.25rem;"),
                    Span(f"Address: {device_address}", style="color: #6c757d; font-size: 0.875rem; font-family: monospace;")
                ),
                Div(
                    Span("🔧 ", style="margin-right: 0.25rem;"),
                    Span("PASCO Temperature Sensor", style="color: #6c757d; font-size: 0.875rem;")
                ),
                style="margin: 0.75rem 0; display: flex; flex-direction: column; gap: 0.25rem;"
            ),
            
            # Connection form
            Form(
                Input(type="hidden", name="device_name", value=device_name),
                Input(type="hidden", name="device_address", value=device_address),
                Div(
                    Input(
                        type="text", 
                        name="sensor_name", 
                        placeholder="Enter custom name (optional)", 
                        value=device_name,
                        style="flex: 1; padding: 0.75rem; border: 1px solid #ced4da; border-radius: 4px; margin-right: 0.75rem; font-size: 1rem; height: 2.5rem; box-sizing: border-box; min-width: 200px;"
                    ),
                    Button(
                        "Connect", 
                        type="submit",
                        style="background: #28a745; color: white; padding: 0.5rem 1rem; border: none; border-radius: 4px; font-weight: 500; cursor: pointer; white-space: nowrap; transition: background-color 0.2s; height: 2.5rem; display: flex; align-items: center; justify-content: center; flex-shrink: 0; width: 100px;"
                    ),
                    style="display: flex; align-items: center; margin-top: 0.75rem;"
                ),
                hx_post="/connect-sensor",
                hx_target="#connection-result"
            ),
            cls="device-card",
            style="""
                background: white; 
                border: 1px solid #e9ecef; 
                border-radius: 8px; 
                padding: 1.25rem; 
                margin-bottom: 1rem; 
                box-shadow: 0 2px 4px rgba(0,0,0,0.05);
                transition: all 0.2s ease;
            """,
            # Add hover effect
            onmouseover="this.style.boxShadow='0 4px 8px rgba(0,0,0,0.1)'; this.style.borderColor='#007bff';",
            onmouseout="this.style.boxShadow='0 2px 4px rgba(0,0,0,0.05)'; this.style.borderColor='#e9ecef';"
        )
        device_cards.append(device_card)
    
    return Div(
        # Results header with count and icon
        Div(
            Div(
                Span("✅", style="font-size: 1.5rem; margin-right: 0.75rem; color: #28a745;"),
                H4(f"Found {len(found_devices)} Compatible Sensor{'s' if len(found_devices) != 1 else ''}", 
                   style="margin: 0; color: #212529; font-weight: 600;"),
                style="display: flex; align-items: center;"
            ),
            P("Select a sensor below to add it to your monitoring system:", 
              style="color: #6c757d; margin: 0.5rem 0 0 0; font-size: 0.875rem;"),
            style="margin-bottom: 1.5rem; padding: 1rem; background: #d4edda; border: 1px solid #c3e6cb; border-radius: 6px;"
        ),
        
        # Device cards container
        Div(
            *device_cards,
            style="margin-bottom: 1.5rem;"
        ),
        
        # Connection result placeholder
        Div(id="connection-result", style="margin-bottom: 1rem;"),
        
        # Action buttons
        Div(
            Button(
                "🔄 Scan Again", 
                hx_post="/scan-sensors",
                hx_target="#scan-results",
                hx_vals='{"test_mode": "true"}',
                style="background: #6c757d; color: white; padding: 0.75rem 1.5rem; border: none; border-radius: 6px; font-weight: 500; cursor: pointer; margin-right: 0.75rem; transition: background-color 0.2s;",
                onmouseover="this.style.background='#5a6268';",
                onmouseout="this.style.background='#6c757d';"
            ),
            Button(
                "❌ Cancel",
                onclick="document.getElementById('scan-results').innerHTML = '<p style=\"color: #6c757d; text-align: center; padding: 1rem;\">Click \"Scan for Sensors\" to discover nearby PASCO devices.</p>';",
                style="background: transparent; color: #6c757d; padding: 0.75rem 1.5rem; border: 1px solid #ced4da; border-radius: 6px; font-weight: 500; cursor: pointer; transition: all 0.2s;",
                onmouseover="this.style.background='#f8f9fa'; this.style.borderColor='#adb5bd';",
                onmouseout="this.style.background='transparent'; this.style.borderColor='#ced4da';"
            ),
            style="text-align: center;"
        ),
        
        id="scan-results",
        cls="sensor-scan-results",
        style="padding: 1rem; background: #f8f9fa; border-radius: 8px; border: 1px solid #e9ecef;"
    )


def create_mock_sensor_list() -> list:
    """Create a list of mock sensors for testing."""
    return [
        Div(
            H5("Mock PASCO Temperature Sensor"),
            P("Address: 00:11:22:33:44:55"),
            P("This is a simulated sensor for testing purposes."),
            Button("Connect (Mock)", disabled=True),
            cls="device-card",
            style="border: 1px solid #ddd; padding: 10px; margin: 5px; border-radius: 5px; opacity: 0.7;"
        )
    ]


def create_unified_app() -> FastHTML:
    """Create the unified FastHTML application."""
    app = FastHTML(
        title="Temperature Monitor",
        pico=False,  # We'll use our own CSS
        htmx=False   # We'll include HTMX manually
    )
    
    # Add routes
    create_unified_routes(app)
    
    return app