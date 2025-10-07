---
date: 2025-10-07
topic: "How does the notification system work with alerts and sounds in dual and single views"
status: complete
jj_commit: be2d1dcf
---

# Research: How does the notification system work with alerts and sounds in dual and single views

**Date**: 2025-10-07
**Research Topic**: How does the notification system work with alerts and sounds in dual and single views
**JJ Commit**: be2d1dcf

## Research Question
How does the notifications work, they should show an alert and make a sound etc. both in the dual view and single view

## Summary
The notification system in BLETempAlertWeb operates through multiple layers: push notifications via ntfy.sh, browser-based audio alerts, and visual UI alerts. The system works consistently across both single sensor and dual/multi-sensor views, with audio elements, alert dialogs, and SSE-based real-time updates. The unified system supports per-sensor notifications with configurable thresholds, cooldowns, and priority levels.

## Detailed Findings

### Audio Alert System

#### Audio Elements (`ui_components.py:57-72`)
- **Two audio files**: `temp-alert` (alarm.mp3) and `temp-warning` (rooster.mp3)
- **Implementation**: Hidden audio elements with `preload="auto"` for instant playback
- **Audio IDs**: 
  - `temp-alert`: Used for high-priority alerts (target reached, exceeded)
  - `temp-warning`: Used for low-priority alerts (approaching target)

#### Alert Dialog (`ui_components.py:75-100`)
- **Modal dialog**: HTML5 `<dialog>` element with `role="alertdialog"`
- **Content**: Alert message, dismiss button, mute button
- **Styling**: PicoCSS-based with custom button styles
- **Accessibility**: Proper ARIA roles and keyboard support

### JavaScript Audio Handler (`static/js/main.js:2-54`)

#### Core Functions
- **`playAlert(audioId, message)`**: Plays audio and shows dialog
- **`stopAllAlerts()`**: Stops all audio and closes dialog
- **Mute functionality**: Global mute state with toggle button
- **Keyboard support**: ESC key to dismiss alerts

#### SSE Integration
- **Event listener**: `htmx:sseMessage` for `ui-alert` events
- **Data flow**: Receives JSON with `audioId` and `message`
- **Automatic playback**: Triggers audio and dialog on alert events

### Notification Flow Architecture

#### 1. Temperature Monitoring (`monitoring.py`)
**Single Sensor Monitoring** (`monitoring.py:65-120`):
- **Target reached** (±0.5°C): `temp-alert` audio, "default" priority
- **Approaching** (0.5-2.0°C): `temp-warning` audio, "low" priority  
- **Exceeded** (>2.0°C): `temp-alert` audio, "high" priority

**Multi-Sensor Monitoring** (`monitoring.py:258-536`):
- **Per-sensor alerts**: Each sensor triggers independent notifications
- **AlertManager integration**: Uses `AlertManager.check_sensor_alert()`
- **Differential alerts**: Cross-sensor temperature comparisons
- **Error notifications**: Connection failures and monitoring crashes

#### 2. UI Alert Generation (`monitoring.py:500-534`)
```python
state.ui_alert = {
    "audioId": "temp-alert",  # or "temp-warning"
    "message": f"{sensor_name}: Target temperature reached! Current: {temperature:.1f}°C",
    "sensor_id": sensor_id
}
```

#### 3. SSE Stream Processing (`routes.py:546-550`, `unified_routes.py:271-326`)
- **Detection**: Checks `state.ui_alert` in monitoring loops
- **Event emission**: Sends `ui-alert` SSE event with JSON data
- **Cleanup**: Clears `state.ui_alert` after sending

### Unified System Implementation

#### State Management (`unified_state.py:190-406`)
- **AlertState class**: Manages active alerts and cooldowns
- **Alert types**: `TEMPERATURE_HIGH`, `TEMPERATURE_LOW`, `CONNECTION_LOST`, `SENSOR_ERROR`
- **Cooldown system**: Prevents notification spam with configurable intervals
- **Per-sensor tracking**: Individual alert states for each sensor

#### UI Components (`unified_components.py:262-309`)
- **Alert display**: Shows active alerts with dismiss functionality
- **Sensor cards**: Visual indicators for alert states
- **Responsive design**: Adapts to single or multiple sensors

### Dual vs Single View Differences

#### Single Sensor View
- **Large temperature display**: Focused on one sensor
- **Simple alert flow**: Direct temperature-to-alert mapping
- **Legacy compatibility**: Uses `state.current_temp` and `state.target_temp`

#### Dual/Multi-Sensor View  
- **Grid layout**: Multiple sensor cards in responsive grid
- **Per-sensor alerts**: Each sensor can trigger independent notifications
- **Aggregate display**: Shows overall connection status and alert summary
- **Differential alerts**: Can alert on temperature differences between sensors

### Configuration System

#### Per-Sensor Configuration (`unified_state.py:18-38`)
- **Temperature ranges**: `min_temp`, `max_temp` per sensor
- **Alert settings**: `alert_enabled`, `alert_cooldown_minutes`
- **Individual control**: Each sensor can have different alert settings

#### Global Notification Settings (`config_manager.py:33-59`)
- **Ntfy configuration**: Server, topic, authentication
- **Master enable/disable**: Global notification toggle
- **Priority levels**: Default priority for notifications

### Push Notification Integration

#### Ntfy Protocol (`notification_manager.py:20-87`)
- **HTTP POST**: Sends to `{server}/{topic}` endpoint
- **Headers**: Title, Priority, Tags for categorization
- **Authentication**: Basic auth support for private topics
- **Error handling**: Network errors, timeouts, retry logic

#### Notification Types
- **Target reached**: "default" priority, `["thermometer", "target-reached"]` tags
- **Approaching**: "low" priority, `["thermometer", "approaching"]` tags
- **Exceeded**: "high" priority, `["thermometer", "exceeded"]` tags

## Code References

### Audio and UI Components
- `ui_components.py:57-72` - Audio element definitions
- `ui_components.py:75-100` - Alert dialog component
- `static/js/main.js:2-54` - JavaScript audio handler
- `static/js/main.js:27-32` - SSE event listener for alerts

### Monitoring and Alerts
- `monitoring.py:87-90` - Single sensor UI alert generation
- `monitoring.py:101-104` - Approaching target UI alert
- `monitoring.py:115-118` - Exceeded target UI alert
- `monitoring.py:500-504` - Multi-sensor target reached alert
- `monitoring.py:515-519` - Multi-sensor approaching alert
- `monitoring.py:530-534` - Multi-sensor exceeded alert

### SSE Stream Processing
- `routes.py:546-550` - UI alert detection in SSE stream
- `routes.py:676-679` - UI alert emission in dual sensor stream
- `unified_routes.py:271-326` - Unified SSE stream with alert support

### State Management
- `unified_state.py:116-188` - AlertState class with cooldown management
- `unified_state.py:280-304` - Alert checking and creation
- `state_manager.py:61` - UI alert state storage
- `unified_components.py:262-309` - Alert display component

### Configuration
- `unified_state.py:18-38` - Per-sensor configuration
- `config_manager.py:33-59` - Global notification configuration
- `notification_manager.py:20-87` - Ntfy protocol implementation

## Architecture Documentation

### Data Flow
```
Temperature Read (monitoring.py)
    ↓
Alert Check (AlertState.can_create_alert)
    ↓
Notification Send (notification_manager.send_notification)
    ↓
UI Alert Set (state.ui_alert = {...})
    ↓
SSE Stream Check (routes.py)
    ↓
SSE Event Emit (format_sse_event("ui-alert", json))
    ↓
Browser Receive (htmx:sseMessage)
    ↓
Audio Play (playAlert(audioId, message))
    ↓
Dialog Show (alertDialog.showModal())
```

### Component Interactions
```
Monitoring Loop
    ├── NotificationManager (ntfy push)
    ├── AlertState (cooldown management)
    └── UI Alert (browser audio)
        ↓
SSE Stream
    ├── Temperature Updates
    └── Alert Events
        ↓
Browser JavaScript
    ├── Audio Playback
    ├── Dialog Display
    └── User Controls (dismiss/mute)
```

### Alert Priority System
- **High Priority**: Temperature exceeded, connection lost, errors
  - Audio: `temp-alert` (alarm.mp3)
  - Ntfy: "high" priority
  - Visual: Red indicators, urgent styling

- **Default Priority**: Target reached, important events
  - Audio: `temp-alert` (alarm.mp3)  
  - Ntfy: "default" priority
  - Visual: Green indicators, success styling

- **Low Priority**: Approaching target, warnings
  - Audio: `temp-warning` (rooster.mp3)
  - Ntfy: "low" priority
  - Visual: Yellow indicators, warning styling

## Implementation Patterns

### Audio Alert Pattern
- **Preloaded audio**: `preload="auto"` for instant playback
- **Error handling**: `audio.play().catch()` for browser restrictions
- **Mute state**: Global mute with persistent toggle
- **Cleanup**: Stop all audio on dismiss/mute

### SSE Alert Pattern
- **State-based**: `state.ui_alert` as trigger mechanism
- **One-time**: Clear alert after sending to prevent duplicates
- **JSON payload**: Structured data with audioId and message
- **Event-driven**: Browser listens for specific SSE event type

### Cooldown Pattern
- **Per-alert tracking**: Unique keys for each sensor+alert_type
- **Time-based**: Configurable cooldown periods (default 5 minutes)
- **Automatic cleanup**: Cooldowns expire automatically
- **Testing support**: `clear_cooldown()` for test scenarios

### Responsive Alert Pattern
- **Single sensor**: Large display, simple alert flow
- **Multi-sensor**: Grid layout, per-sensor alerts
- **Adaptive UI**: Same components work for 1-N sensors
- **Unified state**: Single state management for all modes

## Related Files
- `ui_components.py` - Audio elements and alert dialog
- `static/js/main.js` - Browser audio handling
- `monitoring.py` - Alert generation and notification logic
- `unified_state.py` - Alert state management and cooldowns
- `unified_components.py` - Alert display components
- `routes.py` - SSE stream with alert events
- `unified_routes.py` - Unified SSE stream implementation
- `notification_manager.py` - Push notification service
- `config_manager.py` - Notification configuration
- `state_manager.py` - Application state with UI alert storage
