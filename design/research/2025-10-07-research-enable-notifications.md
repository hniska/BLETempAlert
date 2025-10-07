---
date: 2025-10-07
topic: "How does the 'Enable Notifications' work"
status: complete
jj_commit: be2d1dcf
---

# Research: How does the "Enable Notifications" work

**Date**: 2025-10-07
**Research Topic**: How does the "Enable Notifications" work
**JJ Commit**: be2d1dcf

## Research Question
How does the "Enable Notifications" feature work in the BLETempAlertWeb application?

## Summary
The "Enable Notifications" feature is a PicoCSS-styled toggle switch that allows users to enable/disable ntfy.sh push notifications for temperature alerts. When enabled, the application sends notifications for temperature events (target reached, approaching, exceeded) via the ntfy protocol. The feature integrates with the configuration system, state management, notification manager, and monitoring loops.

## Detailed Findings

### UI Component
- **Location**: `ui_components.py:423-450`
- **Function**: `notification_controls(notifications_enabled: bool) -> Div`
- **Implementation**:
  - Renders a PicoCSS checkbox with `role="switch"`
  - Checkbox input has `name="notifications_enabled"` and `checked=notifications_enabled`
  - Uses HTMX: `hx_post="/toggle-notifications"`, `hx_trigger="change"`, `hx_swap="none"`
  - Text label: "Enable Notifications"
  - Wrapped in a card container with ID `notification-controls`

### Route Handler
- **Location**: `routes.py:741-756`
- **Endpoint**: `POST /toggle-notifications`
- **Parameters**: `notifications_enabled: Optional[str]` (form value)
- **Logic**:
  1. Converts form string value to boolean: `enabled = notifications_enabled == "on"`
  2. Updates application state: `state.notifications_enabled = enabled`
  3. Updates persistent configuration: `state.config_manager.update_ntfy_config(enabled=enabled)`
  4. Returns empty response (using `hx-swap="none"`)
  5. Logs the toggle action and new state

### State Management
- **Location**: `state_manager.py:52-54`
- **Property**: `AppState.notifications_enabled: bool`
- **Initialization**: Loaded from config on startup: `self.notifications_enabled = self.config_manager.ntfy_config.enabled`
- **Access**: Used by monitoring loops to determine whether to send notifications

### Configuration Management
- **Location**: `config_manager.py:33-59`
- **Config Class**: `NtfyConfig`
- **Fields**:
  - `enabled: bool` - Master enable/disable flag
  - `server: str` - Ntfy server URL (default: "https://ntfy.sh")
  - `topic: str` - Notification topic
  - `username: Optional[str]` - Authentication username
  - `password: Optional[str]` - Authentication password
  - `priority: str` - Default priority (default: "default")
  - `tags: List[str]` - Default tags for notifications
- **Persistence**:
  - Stored in `config/config.toml` under `[ntfy]` section
  - Updated via `ConfigManager.update_ntfy_config(**kwargs)` in `config_manager.py:128-149`
  - Changes are saved to disk immediately using `tomli_w.dump()`

### Notification Manager
- **Location**: `notification_manager.py:9-90`
- **Class**: `NotificationManager`
- **Key Method**: `send_notification(message, title, priority, tags) -> bool`
- **Check**: First checks `if not self.config.enabled` and returns `False` if disabled
- **Protocol**: Sends HTTP POST to `{server}/{topic}` with custom headers
- **Headers**:
  - `Title`: Notification title
  - `Priority`: Alert priority level
  - `Tags`: Comma-separated tags
- **Authentication**: Uses `httpx.BasicAuth` if username/password configured
- **Error Handling**: Catches network errors, timeouts, and returns `False` on failure

### Integration with Monitoring Loops

#### Single Sensor Monitoring (`monitoring.py:11-154`)
- **Check**: `if state.notifications_enabled and state.target_temp is not None` (line 67)
- **Events**:
  - Target reached (within 0.5°C): Priority "default", tags ["thermometer", "target-reached"]
  - Approaching target (within 2.0°C): Priority "low", tags ["thermometer", "approaching"]
  - Exceeded target (>2.0°C): Priority "high", tags ["thermometer", "exceeded"]
- **Cooldown**: Uses `last_notification_temp` to prevent notification spam
- **UI Alerts**: Sets `state.ui_alert` to trigger browser audio alerts

#### Unified Multi-Sensor Monitoring (`monitoring.py:258-536`)
- **Check**: `if state.notifications_enabled` (lines 354, 401, 416, 436, 455)
- **Per-Sensor Notifications**: Each sensor can trigger its own notifications
- **Alert Manager Integration**: Uses `AlertManager.check_sensor_alert()` for threshold checks
- **Differential Alerts**: Checks temperature differences between sensors
- **Error Notifications**: Sends notifications if sensors fail or monitoring crashes

#### Helper Function (`monitoring.py:470-536`)
- **Function**: `handle_sensor_notifications(sensor_id, temperature, target_temp, last_notification_temp)`
- **Returns**: Updated `last_notification_temp` if notification sent, `None` otherwise
- **Logic**: Same three-tier notification system (reached, approaching, exceeded)

## Code References

### UI and Routes
- `ui_components.py:423` - `notification_controls()` function definition
- `ui_components.py:442` - "Enable Notifications" label text
- `routes.py:741` - `/toggle-notifications` route handler
- `routes.py:745` - Boolean conversion: `enabled = notifications_enabled == "on"`
- `routes.py:750` - State update: `state.notifications_enabled = enabled`
- `routes.py:751` - Config update: `state.config_manager.update_ntfy_config(enabled=enabled)`

### State and Configuration
- `state_manager.py:53` - `notifications_enabled` property in `AppState`
- `config_manager.py:33` - `NtfyConfig` dataclass definition
- `config_manager.py:128` - `update_ntfy_config()` method

### Notification System
- `notification_manager.py:20` - `send_notification()` method
- `notification_manager.py:39` - Enable check: `if not self.config.enabled`
- `monitoring.py:67` - Single sensor notification check
- `monitoring.py:354` - Multi-sensor error notification check
- `monitoring.py:401` - Multi-sensor alert notification check
- `monitoring.py:470` - `handle_sensor_notifications()` helper function

## Architecture Documentation

### Data Flow
1. **User Interaction**: User clicks toggle switch in browser
2. **HTMX Request**: Browser sends POST to `/toggle-notifications` with form data
3. **Route Handler**: Converts form value to boolean and updates state
4. **State Update**: `state.notifications_enabled` updated in memory
5. **Config Persistence**: `config_manager.update_ntfy_config()` saves to TOML file
6. **Monitoring Check**: Background monitoring loops check `state.notifications_enabled`
7. **Notification Send**: If enabled and conditions met, calls `notification_manager.send_notification()`
8. **HTTP POST**: Notification manager sends POST to ntfy.sh server
9. **Push Delivery**: Ntfy server pushes notification to subscribed devices

### Component Interactions
```
UI (PicoCSS Switch)
    ↓ HTMX POST
Route Handler (/toggle-notifications)
    ↓
State Manager (notifications_enabled)
    ↓
Config Manager (update_ntfy_config)
    ↓
TOML File (config/config.toml)

Monitoring Loop (background task)
    ↓ checks state.notifications_enabled
Notification Manager (send_notification)
    ↓ HTTP POST
Ntfy Server
    ↓
User's Mobile Device
```

### Configuration File Structure
```toml
[ntfy]
enabled = true
server = "https://ntfy.sh"
topic = "your-topic-name"
username = "optional-username"
password = "optional-password"
priority = "default"
tags = ["thermometer", "temperature"]
```

## Implementation Patterns

### PicoCSS Switch Pattern
- Uses semantic HTML with `role="switch"` for accessibility
- Checkbox input with HTMX attributes for SPA-like behavior
- Form wrapper with card styling
- Label wraps input and text for better UX

### State Synchronization Pattern
- Runtime state in `AppState` for fast access
- Persistent state in TOML file for durability
- Both updated atomically on toggle
- Initial state loaded from config on startup

### HTMX No-Swap Pattern
- Uses `hx_swap="none"` since UI doesn't need to update
- Side effect (notification toggle) happens on server
- Checkbox state already matches desired state (optimistic UI)

### Notification Throttling Pattern
- `last_notification_temp` tracks when last notification sent
- Only sends notification if temperature changed significantly
- Prevents notification spam during stable periods
- Per-sensor tracking for multi-sensor mode

### Priority-Based Alerting Pattern
- Different priority levels based on severity:
  - `high`: Exceeded target by >2°C, errors, critical issues
  - `default`: Target reached, important events
  - `low`: Approaching target, warnings
- Custom tags for categorization
- UI alerts (`state.ui_alert`) for browser-side audio

## Related Files
- `ui_components.py` - UI rendering for notification controls
- `routes.py` - HTTP endpoint for toggling notifications
- `state_manager.py` - Application state management
- `config_manager.py` - Configuration loading and persistence
- `notification_manager.py` - Ntfy protocol implementation
- `monitoring.py` - Background monitoring loops with notification logic
- `config/config.toml` - Persistent configuration file
