from fasthtml.common import (
    Div, Button, Form, Label, Input, Select, Option, Link,
    H3, H4, P, Main, Section, Article, Script, Audio, Dialog, Titled
)
from typing import Optional, List, Any, Dict
from state_manager import state
from datetime import datetime

BUTTON_STYLE = "width: 250px; height: 40px; line-height: 1; padding: 0;"

def temp_monitor_ui(
    current_temp: Optional[float],
    target_temp: Optional[float],
    last_update: Optional[str],
    error_message: Optional[str] = None
) -> Div:
    """Generate temperature monitor UI with PicoCSS styling"""
    temp_font_size = (
        state.config_manager.display_config.maximized_font_size
        if state.maximized else "8rem"
    )
    
    return Div(
        # Error message section
        Div(
            P(error_message, role="alert"),
            cls="error"
        ) if error_message else None,
        
        Div(
            H4("Current Temperature"),
            P(
                f"{current_temp:.1f}°C" if current_temp is not None else "N/A",
                style=f"font-size: {temp_font_size}; font-weight: bold; margin: 0 0 0 0;"
            ),
            P(
                f"Last Update: {last_update}" if last_update else "",
                style="font-size: 0.875rem; color: var(--muted-color); margin: 0 0 0 0;"
            ),
            role="status",
            cls="card",
            data_current_temp=f"{current_temp:.1f}" if current_temp is not None else "",
            data_target_temp=f"{target_temp:.1f}" if target_temp is not None else "",
            data_temp_alerted="false",
            data_testid="single-sensor-display"
        ),
        
        # Target temperature section
        Div(
            H4("Target Temperature"),
            P(f"{target_temp:.1f}°C" if target_temp is not None else "Not set"),
            cls="card",
            data_testid="single-target-display"
        ),
        
        cls="container"
    )


def alert_audio_elements() -> List[Audio]:
    """Reusable hidden audio elements for alerts"""
    return [
        Audio(
            id="temp-alert",
            src=f"/static/{state.config_manager.audio_config.target_sound}",
            style="display: none",
            preload="auto"
        ),
        Audio(
            id="temp-warning",
            src=f"/static/{state.config_manager.audio_config.approaching_sound}",
            style="display: none",
            preload="auto"
        )
    ]


def alert_dialog() -> Dialog:
    """Reusable alert dialog for temperature notifications"""
    return Dialog(
        Article(
            H3("Temperature Alert!"),
            P(id="alert-message"),
            Div(
                Button(
                    "Dismiss",
                    id="dismiss-alert",
                    cls="primary",
                    style=BUTTON_STYLE
                ),
                Button(
                    "Mute Alerts",
                    id="mute-alerts",
                    cls="secondary",
                    style=BUTTON_STYLE
                ),
                cls="grid",
                style="gap: 0.5rem;"
            )
        ),
        id="alert-dialog",
        role="alertdialog"
    )

def maximize_controls() -> Form:
    """Generate maximize checkbox control"""
    return Form(
        Label(
            Input(
                type="checkbox",
                name="maximized",
                checked=state.maximized,
                role="switch",
                hx_post="/toggle-maximize",
                hx_target="#multi-sensor-display"
            ),
            "Maximize Temperature Display"
        ),
        cls="card"
    )

def sensor_management_card(sensor_id: str, sensor_name: str, devices: List[Any], 
                          manager: Optional[Any] = None) -> Article:
    """Generate individual sensor management card"""
    
    # Get current sensor state
    is_connected = False
    connection_status = "disconnected"
    current_temp = None
    target_temp = 25.0 if sensor_id == "sensor_1" else 30.0
    selected_device_index = None
    
    if manager and hasattr(manager, 'state'):
        is_connected = manager.state.is_sensor_connected(sensor_id)
        connection_status = "connected" if is_connected else "disconnected"
        current_temp = manager.state.current_temps.get(sensor_id)
        target_temp = manager.state.target_temps.get(sensor_id, target_temp)
        
    # Status indicator
    status_color = "var(--form-element-valid-border-color)" if is_connected else "var(--muted-color)"
    status_text = "● Connected" if is_connected else "● Disconnected"
    
    # Device dropdown - filter out devices used by other sensors
    used_devices = set()
    if manager and hasattr(manager, 'state'):
        for other_sensor_id, device in manager.state.sensors.items():
            if other_sensor_id != sensor_id and device is not None:
                # Find the device index in the devices list
                for i, d in enumerate(devices):
                    if hasattr(device, 'name') and hasattr(d, 'name') and device.name == d.name:
                        used_devices.add(i)
                        break
    
    available_devices = []
    for i, device in enumerate(devices):
        if i not in used_devices:
            available_devices.append((i, device))
    
    device_select = Select(
        *[Option(
            f"{device.name} ({device.address})",
            value=str(i),
            selected=(i == selected_device_index)
        ) for i, device in available_devices] if available_devices else [
            Option("No available devices", disabled=True)
        ],
        name="device_index",
        style=BUTTON_STYLE,
        id=f"{sensor_id}-device-select",
        data_testid=f"{sensor_id}-device-select"
    )
    
    # Connection controls
    if is_connected:
        connection_button = Button(
            "Disconnect",
            type="submit",
            cls="secondary",
            style=BUTTON_STYLE,
            hx_post=f"/sensor-disconnect/{sensor_id}",
            hx_target="#dual-sensor-container"
        )
    else:
        connection_button = Button(
            "Connect",
            type="submit",
            cls="primary",
            style=BUTTON_STYLE,
            hx_post=f"/sensor-connect/{sensor_id}",
            hx_target="#dual-sensor-container",
            hx_include=f"#{sensor_id}-device-select",
            data_testid=f"{sensor_id}-connect-button"
        )
    
    # Target temperature form
    target_form = Form(
        Div(
            Input(
                type="number",
                step="0.1",
                name="target_temp",
                value=str(target_temp),
                placeholder="25.0",
                style="width: 80px; display: inline-block; margin-right: 0.5rem;"
            ),
            Button(
                "Set",
                type="submit",
                cls="primary",
                style="padding: 0.25rem 0.5rem; font-size: 0.875rem;",
                data_testid=f"{sensor_id}-set-target"
            ),
            style="display: flex; align-items: center; gap: 0.5rem;"
        ),
        hx_post=f"/sensor-set-target/{sensor_id}",
        hx_target=f"#{sensor_id}-temp-display"
    )
    
    return Article(
        # Header with status
        Div(
            H4(sensor_name, style="margin: 0;"),
            P(status_text, style=f"margin: 0; color: {status_color}; font-size: 0.875rem;"),
            style="margin-bottom: 1rem;"
        ),
        
        # Connection controls
        Div(
            Label(f"Device:", style="font-size: 0.875rem; margin-bottom: 0.25rem;"),
            device_select,
            connection_button,
            style="margin-bottom: 1rem;"
        ),
        
        # Temperature display
        Div(
        P(
            f"{current_temp:.1f}°C" if current_temp is not None else "N/A",
            style="font-size: 3.5rem; font-weight: bold; margin: 0; text-align: center;"
        ),
            Div(
                Label("Target:", style="font-size: 0.875rem; margin-right: 0.5rem;"),
                target_form,
                style="display: flex; align-items: center; justify-content: center; margin-top: 0.5rem;"
            ),
            id=f"{sensor_id}-temp-display",
            style="text-align: center; margin-bottom: 1rem;"
        ),

        # Alert toggle
        Form(
            Label(
                Input(
                    type="checkbox",
                    name="enabled",
                    checked=state.alerts_enabled.get(sensor_id, True),
                    role="switch"
                ),
                "Enable Alerts"
            ),
            hx_post=f"/sensors/{sensor_id}/alerts",
            hx_swap="none",
            style="margin-bottom: 1rem;"
        ),
        
        cls="card",
        id=f"{sensor_id}-card",
        style="height: 100%;"
    )

def single_target_temp_form() -> Form:
    """Generate single sensor target temperature form"""
    return Form(
        H4("Set Target Temperature"),
        Input(
            type="number",
            step="0.1",
            name="target_temp",
            placeholder="25.0",
            value=str(state.target_temp) if state.target_temp else "25.0",
            style=BUTTON_STYLE
        ),
        Button(
            "Set Target",
            type="submit",
            cls="primary",
            style=BUTTON_STYLE
        ),
        hx_post="/set-target",
        hx_target="#temperature-display",
        cls="card"
    )

def get_focused_font_size(sensor_count: int) -> str:
    """Calculate focused sensor font size based on active sensor count"""
    # Base font sizes increased for better visibility
    base_font_map = {1: "8rem", 2: "8rem", 3: "7rem", 4: "6rem", 5: "5rem"}
    maximized_font_map = {1: "12rem", 2: "10rem", 3: "9rem", 4: "8rem", 5: "7rem"}
    
    if state.maximized:
        return maximized_font_map.get(sensor_count, "6rem")
    else:
        return base_font_map.get(sensor_count, "4rem")

def multi_sensor_view() -> Div:
    """Main orchestrator for multi-sensor UI - adapts based on sensor count"""
    connected = state.sensor_state.get_connected_sensors()

    if len(connected) == 0:
        return Div("No sensors connected. Expand setup panel to add sensors.", cls="card")

    if len(connected) == 1:
        # Single sensor: use existing clean UI
        sensor_id = connected[0]
        return temp_monitor_ui(
            current_temp=state.sensor_state.current_temps.get(sensor_id),
            target_temp=state.sensor_state.target_temps.get(sensor_id),
            last_update=state.sensor_state.last_updates.get(sensor_id),
            error_message=None
        )

    # Multiple sensors: use Focus Mode layout
    return focus_mode_layout(connected)

def focus_mode_layout(connected_sensors: List[str]) -> Div:
    """Focus Mode layout with compact sensor cards and one focused display"""
    sensor_count = len(connected_sensors)

    # Create compact sensor cards strip
    compact_cards = []
    focused_sensor_id = state.focused_sensor_id

    # Default to first sensor if none focused
    if focused_sensor_id is None or focused_sensor_id not in connected_sensors:
        focused_sensor_id = connected_sensors[0]
        state.focused_sensor_id = focused_sensor_id

    for sensor_id in connected_sensors:
        is_focused = (sensor_id == focused_sensor_id)
        if not is_focused:  # Only show non-focused sensors in compact strip
            compact_cards.append(compact_sensor_card(sensor_id))

    # Focused sensor display
    focused_display = focused_sensor_display(focused_sensor_id, sensor_count)

    return Div(
        # Compact sensor cards strip
        Div(*compact_cards, cls="compact-sensor-strip", style="display: flex; gap: 1rem; margin-bottom: 2rem; flex-wrap: wrap;"),
        # Focused sensor display
        focused_display,
        cls="focus-mode-layout"
    )

def compact_sensor_card(sensor_id: str) -> Article:
    """Small sensor display for the horizontal strip"""
    current_temp = state.sensor_state.current_temps.get(sensor_id)
    target_temp = state.sensor_state.target_temps.get(sensor_id)
    sensor_name = state.sensor_state.sensor_names.get(sensor_id, sensor_id)

    # Alert indicator
    alerts_enabled = state.alerts_enabled.get(sensor_id, True)
    alert_indicator = "🔔" if alerts_enabled else "🔕"

    return Article(
        H4(sensor_name, style="margin: 0 0 0.5rem 0; font-size: 0.875rem;"),
        P(
            f"{current_temp:.1f}°C" if current_temp is not None else "N/A",
            style="font-size: 2.5rem; font-weight: bold; margin: 0; text-align: center;"
        ),
        P(
            f"Target: {target_temp:.1f}°C" if target_temp is not None else "No target",
            style="font-size: 0.75rem; color: var(--muted-color); text-align: center; margin: 0.25rem 0;"
        ),
        P(alert_indicator, style="text-align: center; margin: 0;"),
        cls="card compact-sensor-card",
        style="min-width: 120px; text-align: center; cursor: pointer;",
        hx_post=f"/sensors/{sensor_id}/focus",
        hx_target=".focus-mode-layout",
        hx_swap="outerHTML"
    )

def focused_sensor_display(sensor_id: str, total_sensor_count: int) -> Article:
    """Large focused sensor display with responsive font sizing"""
    current_temp = state.sensor_state.current_temps.get(sensor_id)
    target_temp = state.sensor_state.target_temps.get(sensor_id)
    last_update = state.sensor_state.last_updates.get(sensor_id)
    sensor_name = state.sensor_state.sensor_names.get(sensor_id, sensor_id)

    # Responsive font size
    temp_font_size = get_focused_font_size(total_sensor_count)

    # Alert status
    alerts_enabled = state.alerts_enabled.get(sensor_id, True)
    global_muted = state.alerts_muted
    alert_status = "Disabled" if not alerts_enabled or global_muted else "Enabled"
    alert_color = "var(--muted-color)" if not alerts_enabled or global_muted else "var(--form-element-valid-border-color)"

    return Article(
        Div(
            H4(sensor_name, style="margin: 0 0 1rem 0; text-align: center;"),
            P(
                f"{current_temp:.1f}°C" if current_temp is not None else "N/A",
                style=f"font-size: {temp_font_size}; font-weight: bold; margin: 0; text-align: center;"
            ),
            P(
                f"Target: {target_temp:.1f}°C" if target_temp is not None else "Not set",
                style="font-size: 1.25rem; color: var(--muted-color); text-align: center; margin: 0.5rem 0;"
            ),
            P(
                f"Alerts: {alert_status}",
                style=f"font-size: 1rem; color: {alert_color}; text-align: center; margin: 0.5rem 0;"
            ),
            P(
                f"Last Update: {last_update.strftime('%H:%M:%S')}" if last_update else "No updates yet",
                style="font-size: 0.875rem; color: var(--muted-color); text-align: center; margin: 0;"
            ),
            style="text-align: center;"
        ),
        cls="card focused-sensor-display",
        id=f"{sensor_id}-focused-display"
    )

def sensor_setup_panel() -> Div:
    """Collapsible sensor setup panel with management controls"""
    # Check if panel should be expanded (first visit or localStorage)
    # For now, default to expanded on first load with sensors, collapsed otherwise
    should_expand = len(state.sensor_state.get_connected_sensors()) == 0

    panel_content = Div(
        # Scan button
        Button(
            "Scan for Devices",
            cls="primary",
            style="width: 200px; margin-bottom: 1rem;",
            hx_post="/scan",
            hx_target="#sensor-management-container"
        ),

        # Sensor management UI (existing)
        sensor_management_ui(
            sensors=[
                {
                    'sensor_id': sid,
                    'name': state.sensor_state.sensor_names.get(sid, sid),
                    'target_temp': state.sensor_state.target_temps.get(sid, 25.0),
                    'connected': state.sensor_state.is_sensor_connected(sid)
                }
                for sid in state.sensor_state.sensors.keys()
            ],
            available_devices=state.found_devices
        ),

        # Global mute toggle
        Form(
            Label(
                Input(
                    type="checkbox",
                    name="alerts_muted",
                    checked=state.alerts_muted,
                    role="switch"
                ),
                "Mute All Alerts"
            ),
            style="margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--border-color);",
            hx_post="/sensors/alerts/mute-all",
            hx_swap="none"
        ),

        id="sensor-setup-content",
        style="display: block;" if should_expand else "display: none;"
    )

    toggle_button = Button(
        "⚙️ Sensor Setup",
        cls="secondary outline",
        style="width: 200px; margin-bottom: 1rem;",
        onclick="toggleSetupPanel()"
    )

    return Div(
        toggle_button,
        panel_content,
        Script("""
            function toggleSetupPanel() {
                const content = document.getElementById('sensor-setup-content');
                const button = event.target;
                if (content.style.display === 'none') {
                    content.style.display = 'block';
                    button.textContent = '⚙️ Sensor Setup ▲';
                    try {
                        localStorage.setItem('setupPanelExpanded', 'true');
                    } catch (e) {
                        // Graceful fallback if localStorage unavailable (privacy mode)
                        console.warn('localStorage unavailable:', e);
                    }
                } else {
                    content.style.display = 'none';
                    button.textContent = '⚙️ Sensor Setup ▼';
                    try {
                        localStorage.setItem('setupPanelExpanded', 'false');
                    } catch (e) {
                        // Graceful fallback if localStorage unavailable (privacy mode)
                        console.warn('localStorage unavailable:', e);
                    }
                }
            }

            // Initialize from localStorage
            document.addEventListener('DOMContentLoaded', function() {
                let shouldExpand = true; // Default to expanded
                try {
                    shouldExpand = localStorage.getItem('setupPanelExpanded') !== 'false';
                } catch (e) {
                    // Graceful fallback if localStorage unavailable (privacy mode)
                    console.warn('localStorage unavailable:', e);
                }
                const content = document.getElementById('sensor-setup-content');
                const button = document.querySelector('button[onclick*="toggleSetupPanel"]');
                if (content && button) {
                    content.style.display = shouldExpand ? 'block' : 'none';
                    button.textContent = shouldExpand ? '⚙️ Sensor Setup ▲' : '⚙️ Sensor Setup ▼';
                }
            });
        """),
        id="sensor-setup-panel"
    )

def notification_controls(notifications_enabled: bool) -> Div:
    """Generate notification controls UI with PicoCSS styling
    
    Args:
        notifications_enabled: Current state of notifications
        
    Returns:
        Div: Container with notification controls
    """
    return Div(
        H3("Notifications"),
        Form(
            Label(
                Input(
                    type="checkbox",
                    name="notifications_enabled",
                    checked=notifications_enabled,
                    role="switch"  # PicoCSS switch role
                ),
                "Enable Notifications"
            ),
            hx_post="/toggle-notifications",
            hx_trigger="change",
            hx_swap="none"
        ),
        cls="card",  # PicoCSS card component
        id="notification-controls"
    )

def device_connection_ui(devices: List[Any], connected_device: Optional[Any] = None, selected_index: Optional[int] = None) -> Div:
    """Generate the device connection UI with consistent styling"""
    # Common flexbox styling - add align-items: stretch to ensure consistent heights
    flex_style = "display: flex; align-items: stretch; gap: 0.5rem;"
    
    # Create the scan button - add height and padding to match form elements
    scan_button = Button(
        "Scan for Devices",
        cls="primary",
        style=BUTTON_STYLE,
        hx_post="/scan",
        hx_target="#device-connection-container"
    )
    
    # Common select element for both connected and disconnected states
    device_select = Select(
        *[Option(
            device.name,
            value=str(i),
            selected=(i == selected_index)
        ) for i, device in enumerate(devices)] if devices else [
            Option("No devices found - scan first", disabled=True)
        ],
        name="device_index",
        id="device-select",
        style=BUTTON_STYLE
    )

    # Create form based on connection state
    connection_form = Form(
        device_select,
        Button(
            "Disconnect" if connected_device else "Connect",
            type="submit",
            cls="secondary" if connected_device else "primary",
            style=BUTTON_STYLE
        ),
        id="connect-form",
        name="connect-form",
        enctype="multipart/form-data",
        hx_post="/disconnect" if connected_device else "/connect",
        hx_target="#device-connection-container",
        style=flex_style
    )

    # Create the main controls container with scan button and form
    controls_container = Div(
        scan_button,
        connection_form,
        style=flex_style
    )

    # Return just the controls container without the connection status
    return Div(
        controls_container,
        id="device-connection-container",
        cls="margin-bottom"
    )

def monitoring_controls() -> Div:
    """Generate monitoring control buttons with PicoCSS styling"""
    return Div(
        Button(
            "Start Monitoring" if not state.monitoring else "Stop Monitoring",
            id="toggle-monitoring",
            cls="primary" if not state.monitoring else "secondary",
            style=BUTTON_STYLE,
            hx_post="/toggle-monitoring",
            hx_target="#monitoring-button-container",
            hx_swap="outerHTML"
        ),
        id="monitoring-button-container",
        style="display: flex; justify-content: space-between; align-items: center;"
    )

def status_dialog() -> Dialog:
    """Generate status dialog for critical notifications"""
    return Dialog(
        Article(
            H3("Status Update"),
            P(id="status-message"),
            Button(
                "Dismiss",
                cls="primary",
                onclick="this.closest('dialog').close()"
            ),
        ),
        id="status-dialog",
        style="position: fixed; bottom: 1rem; right: 1rem;"
    )


def sensor_management_ui(sensors: List[Dict[str, Any]], available_devices: List[Any]) -> Div:
    """Generate UI for managing multiple sensors

    Args:
        sensors: List of sensor configs with keys: sensor_id, name, target_temp, connected
        available_devices: List of available BLE devices
    """

    # Add new sensor button
    add_sensor_btn = Button(
        "+ Add Sensor",
        cls="primary",
        style="width: 200px; margin-bottom: 1rem;",
        hx_post="/sensors/add",
        hx_target="#sensor-management-container",
        hx_swap="outerHTML"
    )

    # Create management card for each sensor
    sensor_cards = []
    for sensor_info in sensors:
        sensor_id = sensor_info.get('sensor_id', 'unknown')
        sensor_name = sensor_info.get('name', sensor_id)
        target_temp = sensor_info.get('target_temp', 25.0)
        is_connected = sensor_info.get('connected', False)

        # Skip main sensor in management UI (handled separately)
        if sensor_id == "main":
            continue

        # Status indicator
        status_color = "var(--form-element-valid-border-color)" if is_connected else "var(--muted-color)"
        status_text = "● Connected" if is_connected else "● Disconnected"

        # Device dropdown
        device_select = Select(
            *[Option(
                f"{device.name} ({device.address})",
                value=str(i)
            ) for i, device in enumerate(available_devices)] if available_devices else [
                Option("No devices found", disabled=True)
            ],
            # Name must match route param expected by /sensors/{sensor_id}/connect
            name="device_index",
            id=f"{sensor_id}-device-select",
            style="width: 100%; margin-bottom: 0.5rem;",
            disabled=is_connected
        )

        # Connection button
        if is_connected:
            conn_button = Button(
                "Disconnect",
                cls="secondary",
                style="width: 100%;",
                hx_post=f"/sensors/{sensor_id}/disconnect",
                hx_target="#sensor-management-container",
                hx_swap="outerHTML"
            )
        else:
            conn_button = Button(
                "Connect",
                cls="primary",
                style="width: 100%;",
                hx_post=f"/sensors/{sensor_id}/connect",
                hx_include=f"closest article",
                hx_target="#sensor-management-container",
                hx_swap="outerHTML"
            )

        # Target temp form
        target_form = Form(
            Div(
                Label("Target (°C):", style="font-size: 0.875rem; margin-right: 0.5rem;"),
                Input(
                    type="number",
                    step="0.1",
                    name="target_temp",
                    value=str(target_temp),
                    style="width: 80px; display: inline-block; margin-right: 0.5rem;"
                ),
                Button(
                    "Set",
                    type="submit",
                    cls="primary",
                    style="padding: 0.25rem 0.5rem; font-size: 0.875rem;"
                ),
                style="display: flex; align-items: center;"
            ),
            hx_post=f"/sensors/{sensor_id}/target",
            hx_target="#sensor-management-container",
            hx_swap="outerHTML"
        )

        # Remove button
        remove_btn = Button(
            "Remove",
            cls="secondary outline",
            style="width: 100%; margin-top: 0.5rem;",
            hx_post=f"/sensors/{sensor_id}/remove",
            hx_confirm=f"Remove {sensor_name}?",
            hx_target="#sensor-management-container",
            hx_swap="outerHTML"
        )

        sensor_cards.append(
            Article(
                H4(sensor_name, style="margin-bottom: 0.5rem;"),
                P(status_text, style=f"color: {status_color}; font-size: 0.875rem; margin-bottom: 1rem;"),
                device_select,
                conn_button,
                Div(style="height: 0.5rem;"),  # Spacer
                target_form,
                remove_btn,
                cls="card"
            )
        )

    # Grid layout for sensor cards
    if sensor_cards:
        grid = Div(
            *sensor_cards,
            cls="grid",
            style="grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 1rem;"
        )
    else:
        grid = P("No additional sensors configured. Click 'Add Sensor' to add one.",
                style="color: var(--muted-color); text-align: center; padding: 2rem;")

    return Div(
        H3("Multi-Sensor Management", style="margin-bottom: 1rem;"),
        add_sensor_btn,
        grid,
        id="sensor-management-container"
    )


def multi_sensor_grid_ui(sensor_data: List[Dict[str, Any]]) -> Div:
    """Generate grid UI for N sensors (1+)

    For single sensor: Returns large display (same as temp_monitor_ui)
    For multiple sensors: Returns grid layout with cards

    Args:
        sensor_data: List of dicts with keys: sensor_id, name, current_temp, target_temp, last_update
    """
    if not sensor_data:
        return Div("No sensor data available", cls="card")

    # Single sensor: use large display
    if len(sensor_data) == 1:
        sensor = sensor_data[0]
        return temp_monitor_ui(
            current_temp=sensor.get('current_temp'),
            target_temp=sensor.get('target_temp'),
            last_update=sensor.get('last_update'),
            error_message=None
        )

    # Multiple sensors: use grid layout
    sensor_count = len(sensor_data)

    # Determine grid columns based on count
    if sensor_count <= 2:
        grid_cols = "1fr 1fr"
    elif sensor_count <= 4:
        grid_cols = "1fr 1fr"
    else:
        grid_cols = "1fr 1fr 1fr"

    # Font size based on count
    if sensor_count <= 2:
        temp_font_size = "4rem"
    elif sensor_count <= 4:
        temp_font_size = "3rem"
    else:
        temp_font_size = "2rem"

    # Create card for each sensor
    sensor_cards = []
    for sensor in sensor_data:
        sensor_id = sensor.get('sensor_id', 'unknown')
        sensor_name = sensor.get('name', sensor_id)
        current_temp = sensor.get('current_temp')
        target_temp = sensor.get('target_temp')
        last_update = sensor.get('last_update')

        sensor_cards.append(
            Article(
                H4(sensor_name, style="margin-bottom: 0.5rem;"),
                P(
                    f"{current_temp:.1f}°C" if current_temp is not None else "N/A",
                    style=f"font-size: {temp_font_size}; font-weight: bold; margin: 0; text-align: center;",
                    id=f"{sensor_id}-temp-value"
                ),
                P(
                    f"Target: {target_temp:.1f}°C" if target_temp is not None else "No target",
                    style="font-size: 1rem; color: var(--muted-color); text-align: center; margin-top: 0.5rem;"
                ),
                P(
                    f"{last_update.strftime('%H:%M:%S')}" if last_update else "",
                    style="font-size: 0.75rem; color: var(--muted-color); text-align: center; margin-top: 0.25rem;"
                ),
                cls="card",
                style="text-align: center; height: 100%;",
                id=f"{sensor_id}-display"
            )
        )

    return Div(
        H3(f"Multi-Sensor Monitoring ({sensor_count} sensors)", style="margin-bottom: 1rem;"),
        Div(
            *sensor_cards,
            cls="grid",
            style=f"grid-template-columns: {grid_cols}; gap: 1rem;",
            id="sensor-grid"
        ),
        id="multi-sensor-display"
    )
