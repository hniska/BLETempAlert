"""Unified UI components for temperature monitoring application."""
from fasthtml.common import *
from datetime import datetime
from typing import Dict, List, Optional
from unified_state import UnifiedSensorState, SensorData, Alert


# Consistent styling constants
BUTTON_STYLE = "background: #007bff; color: white; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer;"
CARD_STYLE = "border: 1px solid #ddd; border-radius: 8px; padding: 16px; margin: 8px 0; background: white;"
GRID_STYLE = "display: grid; gap: 16px; padding: 16px;"
ALERT_STYLE = "background: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; border-radius: 4px; padding: 12px; margin: 8px 0;"
SUCCESS_STYLE = "background: #d4edda; color: #155724; border: 1px solid #c3e6cb; border-radius: 4px; padding: 12px; margin: 8px 0;"


def format_temperature(temp: Optional[float]) -> str:
    """Format temperature for display."""
    if temp is None:
        return "N/A"
    return f"{temp:.1f}°C"




def format_timestamp(timestamp: Optional[datetime]) -> str:
    """Format timestamp for display."""
    if timestamp is None:
        return "Never"
    return timestamp.strftime("%H:%M:%S")


def get_status_class(connected: bool) -> str:
    """Get CSS class for connection status."""
    return "connected" if connected else "disconnected"


def get_alert_class(alert_type: str) -> str:
    """Get CSS class for alert type."""
    return f"alert-{alert_type.replace('_', '-')}"


def sensor_grid(state: UnifiedSensorState) -> Div:
    """Create responsive grid for sensors."""
    sensor_count = state.get_sensor_count()
    
    if sensor_count == 0:
        return Div(
            H3("No Sensors Configured"),
            P("Add sensors using the configuration panel below."),
            style="text-align: center; padding: 32px;"
        )
    
    # Responsive grid layout
    grid_columns = "1fr" if sensor_count == 1 else "1fr 1fr"
    grid_style = f"{GRID_STYLE} grid-template-columns: {grid_columns};"
    
    # Add responsive breakpoint for mobile
    grid_style += """
    @media (max-width: 768px) {
        grid-template-columns: 1fr !important;
    }
    """
    
    sensor_cards = []
    for sensor_id, sensor in state.get_all_sensors().items():
        sensor_cards.append(sensor_card(sensor, state.get_alert_for_sensor(sensor_id)))
    
    return Div(
        *sensor_cards,
        id="sensor-grid",
        style=grid_style
    )


def sensor_card(sensor: SensorData, alerts: List[Alert] = None) -> Article:
    """Create individual sensor card."""
    if alerts is None:
        alerts = []
    
    # Determine card styling based on status
    card_classes = ["sensor-card"]
    card_style = CARD_STYLE
    
    if not sensor.connected:
        card_style += " opacity: 0.6; border-color: #dc3545;"
        card_classes.append("disconnected")
    elif alerts:
        card_style += " border-color: #ffc107;"
        card_classes.append("has-alerts")
    else:
        card_style += " border-color: #28a745;"
        card_classes.append("connected")
    
    status_indicator = Div(
        Span("●", style=f"color: {'#28a745' if sensor.connected else '#dc3545'}; font-size: 16px;"),
        Span("Connected" if sensor.connected else "Disconnected", 
             style="margin-left: 8px; font-weight: bold;"),
        style="margin-bottom: 12px;"
    )
    
    temperature_display = Div(
        H2(format_temperature(sensor.temperature), 
           style="margin: 0; color: #333; font-size: 2.5em;"),
        P("Temperature", style="margin: 4px 0; color: #666; font-size: 0.9em;"),
        style="text-align: center; margin-bottom: 16px;"
    )
    
    
    last_update_display = Div(
        P(f"Last update: {format_timestamp(sensor.last_update)}",
          style="margin: 0; color: #999; font-size: 0.8em; text-align: center;")
    )
    
    # Alert display
    alert_display = ""
    if alerts:
        alert_items = []
        for alert in alerts:
            alert_items.append(
                Div(alert.message, 
                    class_=get_alert_class(alert.alert_type.value),
                    style="font-size: 0.9em; margin: 4px 0; padding: 8px; background: #fff3cd; border-radius: 4px;")
            )
        alert_display = Div(*alert_items, style="margin-top: 12px;")
    
    # Error display
    error_display = ""
    if sensor.error:
        error_message = sensor.error.get('message', 'Unknown error')
        error_code = sensor.error.get('error_code', '')
        error_time = sensor.error.get('timestamp')
        
        time_str = ""
        if error_time:
            time_str = f" at {error_time.strftime('%H:%M:%S')}"
        
        error_display = Div(
            Div(
                Strong("⚠️ Connection Error"),
                style="color: #dc3545; font-size: 0.9em; margin-bottom: 4px;"
            ),
            P(error_message,
              style="color: #dc3545; font-size: 0.85em; margin: 2px 0;"),
            P(f"Code: {error_code}{time_str}" if error_code else f"Time: {time_str}",
              style="color: #6c757d; font-size: 0.75em; margin: 2px 0;") if error_code or time_str else "",
            style="background: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; border-radius: 4px; padding: 8px; margin: 8px 0;"
        )
    
    return Article(
        H3(sensor.name, style="margin: 0 0 12px 0; color: #333;"),
        status_indicator,
        temperature_display,
        last_update_display,
        alert_display,
        error_display,
        id=f"sensor-{sensor.id}-card",
        style=card_style,
        **{"class": " ".join(card_classes)}
    )


def configuration_panel(state: UnifiedSensorState) -> Div:
    """Create configuration panel that adapts to sensor count."""
    sensors = state.get_all_sensors()
    
    if not sensors:
        return Div(
            H3("Sensor Configuration"),
            P("No sensors configured. Add sensors to begin monitoring."),
            # Add sensor form would go here
            style="padding: 16px;"
        )
    
    sensor_configs = []
    for sensor_id, sensor in sensors.items():
        sensor_configs.append(sensor_configuration_form(sensor))
    
    return Div(
        H3("Sensor Configuration"),
        *sensor_configs,
        id="configuration-panel",
        style="padding: 16px; background: #f8f9fa; border-radius: 8px; margin: 16px 0;"
    )


def sensor_configuration_form(sensor: SensorData) -> Form:
    """Create configuration form for individual sensor."""
    config = sensor.config
    
    return Form(
        H4(f"Configure {sensor.name}"),
        
        Div(
            Label("Minimum Temperature (°C):", for_=f"min_temp_{sensor.id}"),
            Input(
                type="number",
                name="min_temp",
                id=f"min_temp_{sensor.id}",
                value=config.min_temp,
                step=0.1,
                style="width: 100px; margin-left: 8px;"
            ),
            style="margin: 8px 0; display: flex; align-items: center;"
        ),
        
        Div(
            Label("Maximum Temperature (°C):", for_=f"max_temp_{sensor.id}"),
            Input(
                type="number",
                name="max_temp",
                id=f"max_temp_{sensor.id}",
                value=config.max_temp,
                step=0.1,
                style="width: 100px; margin-left: 8px;"
            ),
            style="margin: 8px 0; display: flex; align-items: center;"
        ),
        
        
        Div(
            Label(
                Input(
                    type="checkbox",
                    name="alert_enabled",
                    checked=config.alert_enabled,
                    style="margin-right: 8px;"
                ),
                "Enable Alerts"
            ),
            style="margin: 8px 0;"
        ),
        
        Div(
            Label("Alert Cooldown (minutes):", for_=f"alert_cooldown_{sensor.id}"),
            Input(
                type="number",
                name="alert_cooldown_minutes",
                id=f"alert_cooldown_{sensor.id}",
                value=config.alert_cooldown_minutes,
                min=1,
                max=60,
                style="width: 80px; margin-left: 8px;"
            ),
            style="margin: 8px 0; display: flex; align-items: center;"
        ),
        
        Input(type="hidden", name="sensor_id", value=sensor.id),
        
        Button(
            "Update Configuration",
            type="submit",
            style=BUTTON_STYLE
        ),
        
        hx_post="/update-sensor-config",
        hx_target=f"#sensor-{sensor.id}-card",
        hx_swap="outerHTML",
        style="border: 1px solid #ddd; border-radius: 4px; padding: 16px; margin: 8px 0; background: white;"
    )


def alert_display(state: UnifiedSensorState) -> Div:
    """Display active alerts."""
    alerts = state.get_active_alerts()
    
    if not alerts:
        return Div(
            P("No active alerts", style="color: #28a745; font-weight: bold;"),
            id="alert-display",
            style=SUCCESS_STYLE
        )
    
    alert_items = []
    for alert in alerts:
        sensor = state.get_sensor(alert.sensor_id)
        sensor_name = sensor.name if sensor else alert.sensor_id
        
        alert_items.append(
            Div(
                Div(
                    Span(f"{sensor_name}: {alert.message}",
                         style="display: block; flex: 1; min-width: 0; word-wrap: break-word; line-height: 1.4; padding-right: 16px; font-size: 14px;"),
                    Button(
                        "×",
                        hx_post=f"/dismiss-alert",
                        hx_vals=f'{{"sensor_id": "{alert.sensor_id}", "alert_type": "{alert.alert_type.value}"}}',
                        hx_target="#alert-display",
                        hx_swap="outerHTML",
                        style="background: none; border: none; font-size: 18px; font-weight: bold; color: #721c24; cursor: pointer; padding: 2px 6px; line-height: 1; opacity: 0.8; border-radius: 4px; transition: all 0.2s; flex-shrink: 0; width: 24px; height: 24px; display: flex; align-items: center; justify-content: center;",
                        title="Dismiss alert",
                        onmouseover="this.style.opacity='1'; this.style.backgroundColor='rgba(114,28,36,0.1)';",
                        onmouseout="this.style.opacity='0.8'; this.style.backgroundColor='transparent';"
                    ),
                    style="display: flex; align-items: flex-start; width: 100%; gap: 8px;"
                ),
                Div(
                    Small(f"Since: {format_timestamp(alert.timestamp)}"),
                    style="color: #666; margin-top: 8px; font-size: 12px;"
                ),
                style="margin: 8px 0; padding: 16px; background: rgba(255,255,255,0.8); border-radius: 6px; border-left: 4px solid #dc3545; box-shadow: 0 2px 4px rgba(0,0,0,0.1);"
            )
        )
    
    return Div(
        H4("Active Alerts", style="margin: 0 0 8px 0; color: #721c24;"),
        *alert_items,
        id="alert-display",
        style=ALERT_STYLE
    )


def connection_status(state: UnifiedSensorState) -> Div:
    """Display overall connection status."""
    sensor_count = state.get_sensor_count()
    connected_count = sum(1 for s in state.get_all_sensors().values() if s.connected)
    
    if sensor_count == 0:
        status_text = "No sensors configured"
        status_color = "#6c757d"
    elif connected_count == sensor_count:
        status_text = f"All {sensor_count} sensors connected"
        status_color = "#28a745"
    elif connected_count == 0:
        status_text = f"All {sensor_count} sensors disconnected"
        status_color = "#dc3545"
    else:
        status_text = f"{connected_count} of {sensor_count} sensors connected"
        status_color = "#ffc107"
    
    return Div(
        Span("●", style=f"color: {status_color}; font-size: 16px; margin-right: 8px;"),
        Span(status_text, style=f"color: {status_color}; font-weight: bold;"),
        id="connection-status",
        style="padding: 8px; margin: 8px 0; text-align: center;"
    )


def dashboard_tab(state: UnifiedSensorState) -> Div:
    """Create dashboard tab content with sensor status cards."""
    return Div(
        # Alert display at top when alerts exist
        alert_display(state),
        
        # Main dashboard content
        Div(
            H2("Sensor Status", style="margin: 0 0 16px 0; color: #333;"),
            dashboard_sensor_grid(state),
            style="padding: 16px;"
        ),
        
        id="dashboard-tab",
        style="display: block;",
        **{"data-tab": "dashboard"}
    )


def settings_tab(state: UnifiedSensorState) -> Div:
    """Create settings tab content with sensor configuration."""
    return Div(
        H2("Sensor Configuration", style="margin: 0 0 16px 0; color: #333;"),
        settings_sensor_list(state),
        add_sensor_form(),
        id="settings-tab",
        style="display: none; padding: 16px;",
        **{"data-tab": "settings"}
    )


def dashboard_sensor_grid(state: UnifiedSensorState) -> Div:
    """Create sensor grid for dashboard view (status focused)."""
    sensor_count = state.get_sensor_count()
    
    if sensor_count == 0:
        return Div(
            H3("No Sensors Configured"),
            P("Use the Settings tab to add sensors and start monitoring."),
            style="text-align: center; padding: 32px; background: #f8f9fa; border-radius: 8px;"
        )
    
    # Responsive grid layout
    grid_columns = "1fr" if sensor_count == 1 else "repeat(auto-fit, minmax(300px, 1fr))"
    grid_style = f"display: grid; gap: 16px; grid-template-columns: {grid_columns};"
    
    sensor_cards = []
    for sensor_id, sensor in state.get_all_sensors().items():
        sensor_cards.append(dashboard_sensor_card(sensor, state.get_alert_for_sensor(sensor_id)))
    
    return Div(
        *sensor_cards,
        id="dashboard-sensor-grid",
        style=grid_style,
        **{"data-testid": "sensor-grid"}
    )


def dashboard_sensor_card(sensor: SensorData, alerts: List[Alert] = None) -> Article:
    """Create sensor card optimized for dashboard view."""
    if alerts is None:
        alerts = []
    
    # Determine status and styling
    if not sensor.connected:
        status_color = "#dc3545"
        status_text = "Disconnected"
        card_border = "border-left: 4px solid #dc3545;"
    elif alerts:
        status_color = "#ffc107"
        status_text = "Alert Active"
        card_border = "border-left: 4px solid #ffc107;"
    else:
        status_color = "#28a745"
        status_text = "Normal"
        card_border = "border-left: 4px solid #28a745;"
    
    # Temperature range display
    range_text = f"{sensor.config.min_temp}°C - {sensor.config.max_temp}°C"
    
    return Article(
        # Header with sensor name and status
        Div(
            H3(sensor.name, style="margin: 0; color: #333; font-size: 1.2em;"),
            Div(
                Span("●", style=f"color: {status_color}; font-size: 14px; margin-right: 6px;"),
                Span(status_text, style=f"color: {status_color}; font-weight: bold; font-size: 0.9em;"),
                style="margin-top: 4px;"
            ),
            style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 16px;"
        ),
        
        # Current temperature (large display)
        Div(
            Div(
                Span(format_temperature(sensor.temperature), 
                     style="font-size: 3em; font-weight: bold; color: #333; line-height: 1;"),
                P("Current Temperature", style="margin: 4px 0 0 0; color: #666; font-size: 0.9em;"),
                style="text-align: center;"
            ),
            style="margin-bottom: 16px;"
        ),
        
        # Range and last update info
        Div(
            Div(
                Span("Range:", style="font-weight: bold; color: #666; font-size: 0.9em;"),
                Span(range_text, style="margin-left: 8px; color: #333; font-size: 0.9em;")
            ),
            Div(
                Span("Last Update:", style="font-weight: bold; color: #666; font-size: 0.9em;"),
                Span(format_timestamp(sensor.last_update), 
                     style="margin-left: 8px; color: #666; font-size: 0.9em;")
            ),
            style="display: flex; flex-direction: column; gap: 4px;"
        ),
        
        # Alert messages if any
        Div(
            *[Div(
                alert.message,
                style="background: #fff3cd; color: #856404; padding: 8px; border-radius: 4px; font-size: 0.9em; margin: 4px 0;"
            ) for alert in alerts],
            style="margin-top: 12px;" if alerts else "display: none;"
        ),
        
        # Error display
        Div(
            Div(
                Strong("⚠️ Connection Error"),
                style="color: #dc3545; font-size: 0.9em; margin-bottom: 4px;"
            ),
            P(sensor.error.get('message', 'Unknown error') if sensor.error else "",
              style="color: #dc3545; font-size: 0.85em; margin: 2px 0;"),
            style="background: #f8d7da; border: 1px solid #f5c6cb; border-radius: 4px; padding: 8px; margin-top: 12px;" if sensor.error else "display: none;"
        ),
        
        id=f"dashboard-sensor-{sensor.id}",
        style=f"background: white; border: 1px solid #ddd; border-radius: 8px; padding: 20px; {card_border}"
    )


def settings_sensor_list(state: UnifiedSensorState) -> Div:
    """Create sensor configuration list for settings tab."""
    sensors = state.get_all_sensors()
    
    if not sensors:
        return Div(
            P("No sensors configured. Add sensors below to start monitoring."),
            style="padding: 16px; background: #f8f9fa; border-radius: 8px; margin-bottom: 16px;"
        )
    
    sensor_configs = []
    for sensor_id, sensor in sensors.items():
        sensor_configs.append(settings_sensor_card(sensor))
    
    return Div(
        *sensor_configs,
        id="settings-sensor-list",
        style="display: flex; flex-direction: column; gap: 16px; margin-bottom: 24px;"
    )


def settings_sensor_card(sensor: SensorData) -> Div:
    """Create sensor configuration card for settings tab."""
    config = sensor.config
    
    return Div(
        # Header with sensor info
        Div(
            H4(f"Sensor: {sensor.name}", style="margin: 0; color: #333;"),
            Div(
                Span("●", style=f"color: {'#28a745' if sensor.connected else '#dc3545'}; margin-right: 6px;"),
                Span("Enabled" if sensor.connected else "Disabled", 
                     style="font-size: 0.9em; font-weight: bold;"),
                style="margin-top: 4px;"
            ),
            style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 16px;"
        ),
        
        # Configuration form
        Form(
            # Device selection (placeholder for now)
            Div(
                Label("Device:", style="font-weight: bold; display: block; margin-bottom: 4px;"),
                Select(
                    Option("PASCO PS-3225", value="ps3225", selected=True),
                    Option("PASCO PS-3226", value="ps3226"),
                    Option("Other BLE Device", value="other"),
                    name="device_type",
                    style="width: 100%; padding: 6px; border: 1px solid #ddd; border-radius: 4px;"
                ),
                style="margin-bottom: 12px;"
            ),
            
            # Sensor name
            Div(
                Label("Name:", style="font-weight: bold; display: block; margin-bottom: 4px;"),
                Input(
                    type="text",
                    name="sensor_name",
                    value=sensor.name,
                    placeholder="e.g. Kitchen Freezer",
                    style="width: 100%; padding: 6px; border: 1px solid #ddd; border-radius: 4px;"
                ),
                style="margin-bottom: 12px;"
            ),
            
            # Temperature range
            Div(
                Label("Temperature Range:", style="font-weight: bold; display: block; margin-bottom: 8px;"),
                Div(
                    Div(
                        Label("Min:", style="font-size: 0.9em; margin-bottom: 2px; display: block;"),
                        Input(
                            type="number",
                            name="min_temp",
                            value=config.min_temp,
                            step=0.1,
                            style="width: 80px; padding: 4px; border: 1px solid #ddd; border-radius: 4px;"
                        ),
                        Span("°C", style="margin-left: 4px; color: #666;")
                    ),
                    Div(
                        Label("Max:", style="font-size: 0.9em; margin-bottom: 2px; display: block;"),
                        Input(
                            type="number",
                            name="max_temp",
                            value=config.max_temp,
                            step=0.1,
                            style="width: 80px; padding: 4px; border: 1px solid #ddd; border-radius: 4px;"
                        ),
                        Span("°C", style="margin-left: 4px; color: #666;")
                    ),
                    style="display: flex; gap: 20px;"
                ),
                style="margin-bottom: 12px;"
            ),
            
            # Alert settings
            Div(
                Label(
                    Input(
                        type="checkbox",
                        name="alert_enabled",
                        checked=config.alert_enabled,
                        style="margin-right: 6px;"
                    ),
                    "Enable push notifications"
                ),
                style="margin-bottom: 12px;"
            ),
            
            Input(type="hidden", name="sensor_id", value=sensor.id),
            
            # Action buttons
            Div(
                Button(
                    "Update Settings",
                    type="submit",
                    style="background: #007bff; color: white; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer; margin-right: 8px;"
                ),
                Button(
                    "Remove Sensor",
                    type="button",
                    onclick=f"removeSensor('{sensor.id}')",
                    style="background: #dc3545; color: white; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer;"
                ),
                style="display: flex; gap: 8px;"
            ),
            
            hx_post="/update-sensor-config",
            hx_target=f"#settings-sensor-{sensor.id}",
            hx_swap="outerHTML"
        ),
        
        id=f"settings-sensor-{sensor.id}",
        style="background: white; border: 1px solid #ddd; border-radius: 8px; padding: 20px;"
    )


def add_sensor_form() -> Div:
    """Create form to add new sensors with BLE scanning capability."""
    return Div(
        H4("Add New Sensor", style="margin: 0 0 16px 0; color: #333;"),
        
        # BLE Scanner Section
        Div(
            H5("🔍 Scan for PASCO Sensors", style="margin: 0 0 12px 0; color: #007bff;"),
            P("Scan for nearby PASCO BLE temperature sensors:", 
              style="margin: 0 0 12px 0; color: #666; font-size: 14px;"),
            
            Button(
                "🔄 Scan for Sensors",
                hx_post="/scan-sensors",
                hx_target="#scan-results",
                hx_vals='{"test_mode": "true"}',
                style="background: #007bff; color: white; border: none; padding: 10px 20px; border-radius: 4px; cursor: pointer; margin-bottom: 16px;"
            ),
            
            Div(
                P("Click 'Scan for Sensors' to discover nearby PASCO devices.", 
                  style="color: #666; font-style: italic; text-align: center; padding: 20px;"),
                id="scan-results",
                style="border: 1px solid #ddd; border-radius: 4px; background: #f9f9f9; min-height: 60px;"
            ),
            
            style="margin-bottom: 24px; padding: 16px; background: #e7f3ff; border: 1px solid #b3d9ff; border-radius: 8px;"
        ),
        
        # Manual Add Section
        Div(
            H5("➕ Add Sensor Manually", style="margin: 0 0 12px 0; color: #28a745;"),
            Form(
                Div(
                    Label("Sensor Name:", style="font-weight: bold; display: block; margin-bottom: 4px;"),
                    Input(
                        type="text",
                        name="sensor_name",
                        placeholder="e.g. Kitchen Freezer, Lab Storage",
                        required=True,
                        style="width: 100%; padding: 8px; border: 1px solid #ddd; border-radius: 4px;"
                    ),
                    style="margin-bottom: 12px;"
                ),
                
                Div(
                    Label("Device Type:", style="font-weight: bold; display: block; margin-bottom: 4px;"),
                    Select(
                        Option("PASCO PS-3225", value="ps3225"),
                        Option("PASCO PS-3226", value="ps3226"),
                        Option("Other BLE Device", value="other"),
                        name="device_type",
                        style="width: 100%; padding: 8px; border: 1px solid #ddd; border-radius: 4px;"
                    ),
                    style="margin-bottom: 16px;"
                ),
                
                Button(
                    "+ Add Sensor",
                    type="submit",
                    style="background: #28a745; color: white; border: none; padding: 10px 20px; border-radius: 4px; cursor: pointer; font-weight: bold;"
                ),
                
                hx_post="/add-sensor",
                hx_target="#settings-sensor-list",
                hx_swap="beforeend"
            ),
            style="padding: 16px; background: #e8f5e8; border: 1px solid #b3d9b3; border-radius: 8px;"
        ),
        
        style="background: #f8f9fa; border: 2px dashed #ddd; border-radius: 8px; padding: 20px;"
    )


def main_layout(state: UnifiedSensorState) -> Div:
    """Create main page layout with tabs."""
    return Div(
        # Header
        Header(
            H1("Temperature Monitor", style="margin: 0; color: #333;"),
            connection_status(state),
            style="background: #f8f9fa; padding: 16px; border-bottom: 1px solid #ddd;"
        ),
        
        # Tab navigation
        Div(
            Button(
                "Dashboard",
                onclick="showTab('dashboard')",
                id="dashboard-tab-btn",
                **{"class": "tab-button tab-active"}
            ),
            Button(
                "Settings",
                onclick="showTab('settings')",
                id="settings-tab-btn",
                **{"class": "tab-button tab-inactive"}
            ),
            style="max-width: 1200px; margin: 0 auto; padding: 0 16px; margin-top: 16px; display: flex;"
        ),
        
        # Main content with tabs
        Main(
            dashboard_tab(state),
            settings_tab(state),
            **{"class": "tab-content"},
            style="max-width: 1200px; margin: 0 auto;"
        ),
        
        # Add CSS for responsive design and tabs
        Style("""
            @media (max-width: 768px) {
                #dashboard-sensor-grid {
                    grid-template-columns: 1fr !important;
                }
                .sensor-card {
                    margin: 8px 0 !important;
                }
            }
            
            .sensor-card.connected {
                box-shadow: 0 2px 4px rgba(40, 167, 69, 0.2);
            }
            
            .sensor-card.disconnected {
                box-shadow: 0 2px 4px rgba(220, 53, 69, 0.2);
            }
            
            .sensor-card.has-alerts {
                box-shadow: 0 2px 4px rgba(255, 193, 7, 0.3);
                animation: pulse-warning 2s infinite;
            }
            
            @keyframes pulse-warning {
                0% { transform: scale(1); }
                50% { transform: scale(1.02); }
                100% { transform: scale(1); }
            }
            
            form {
                transition: all 0.3s ease;
            }
            
            form:hover {
                box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            }
            
            button {
                transition: background-color 0.2s ease;
            }
            
            button:hover {
                opacity: 0.9;
            }
            
            /* Modern Rounded Tab styling */
            .tab-button {
                border-radius: 12px 12px 0 0;
                padding: 12px 24px;
                margin-right: 4px;
                border: none;
                cursor: pointer;
                font-weight: bold;
                transition: all 0.2s ease;
                position: relative;
            }
            
            .tab-active {
                background: white;
                color: #333;
                box-shadow: 0 -2px 8px rgba(0,0,0,0.1), 0 0 0 1px rgba(0,0,0,0.05);
                z-index: 10;
            }
            
            .tab-inactive {
                background: #e9ecef;
                color: #6c757d;
                box-shadow: 0 -1px 3px rgba(0,0,0,0.05);
            }
            
            .tab-inactive:hover {
                background: #dee2e6;
                color: #495057;
            }
            
            .tab-content {
                background: white;
                border-radius: 0 12px 12px 12px;
                box-shadow: 0 2px 12px rgba(0,0,0,0.1);
                margin-top: -1px;
                position: relative;
                z-index: 5;
            }
            
            /* Clean form styling */
            input, select, textarea {
                background: white !important;
                color: #333 !important;
                border: 1px solid #ddd !important;
                border-radius: 4px !important;
                padding: 6px 10px !important;
                font-size: 14px !important;
            }
            
            input:focus, select:focus, textarea:focus {
                outline: none !important;
                border-color: #007bff !important;
                box-shadow: 0 0 0 2px rgba(0, 123, 255, 0.1) !important;
            }
            
            input[type="checkbox"] {
                width: auto !important;
                height: auto !important;
                margin-right: 6px !important;
            }
        """),
        
        # JavaScript for tab functionality
        Script("""
            function showTab(tabName) {
                // Hide all tabs
                const dashboardTab = document.getElementById('dashboard-tab');
                const settingsTab = document.getElementById('settings-tab');
                const dashboardBtn = document.getElementById('dashboard-tab-btn');
                const settingsBtn = document.getElementById('settings-tab-btn');
                
                if (tabName === 'dashboard') {
                    dashboardTab.style.display = 'block';
                    settingsTab.style.display = 'none';
                    dashboardBtn.className = 'tab-button tab-active';
                    settingsBtn.className = 'tab-button tab-inactive';
                } else if (tabName === 'settings') {
                    dashboardTab.style.display = 'none';
                    settingsTab.style.display = 'block';
                    dashboardBtn.className = 'tab-button tab-inactive';
                    settingsBtn.className = 'tab-button tab-active';
                }
            }
            
            function removeSensor(sensorId) {
                if (confirm('Are you sure you want to remove this sensor?')) {
                    // Use HTMX to remove sensor
                    htmx.ajax('DELETE', '/remove-sensor/' + sensorId, {
                        target: '#settings-sensor-list',
                        swap: 'innerHTML'
                    });
                }
            }
            
            // Initialize dashboard tab as active
            document.addEventListener('DOMContentLoaded', function() {
                showTab('dashboard');
            });
        """),
        
        id="main-app"
    )


def loading_state() -> Div:
    """Loading state component."""
    return Div(
        Div(
            H3("Loading..."),
            P("Connecting to sensors..."),
            style="text-align: center; padding: 32px;"
        ),
        style="display: flex; justify-content: center; align-items: center; min-height: 400px;"
    )


def error_state(error_message: str) -> Div:
    """Error state component."""
    return Div(
        Div(
            H3("Error", style="color: #dc3545;"),
            P(error_message),
            Button(
                "Retry",
                onclick="window.location.reload()",
                style=BUTTON_STYLE
            ),
            style="text-align: center; padding: 32px;"
        ),
        style="display: flex; justify-content: center; align-items: center; min-height: 400px;"
    )