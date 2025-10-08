---
date: 2025-10-08
topic: "BDD Scenarios for Temperature Alert System - Main Application"
status: complete
research_type: "behavioral_specification"
jj_commit: d0b07f0fa440acb5709a2dbf1adf0043210f4c74
---

# BDD Scenarios for Temperature Alert System - Main Application

## Overview
These Behavior Driven Development scenarios describe the actual behavior of the main application's temperature alert system. The system uses `state.ui_alert` for browser-based alerts (audio + dialog) and `AlertManager` for cooldown tracking.

**Key Components:**
- `monitoring.py:handle_sensor_notifications()` - Generates UI alerts based on temperature thresholds
- `state_manager.py:AlertManager` - Manages cooldown periods (60 seconds default)
- `static/js/main.js:playAlert()` - Handles browser audio and dialog display
- `routes.py:/temperature-stream` - Emits SSE `ui-alert` events to browser

## Feature: Temperature Threshold Alerts

### Scenario: Target Temperature Reached Alert
**Given** a sensor with target temperature set to 25°C
**And** the target_reached threshold is configured to 0.5°C (default)
**And** notifications are enabled
**When** the sensor reports a temperature of 24.8°C (within 0.5°C of target)
**Then** a notification should be sent via ntfy with message "{sensor_name}: Target temperature reached: 24.8°C"
**And** `state.ui_alert` should be set with audioId "temp-alert" and message "{sensor_name}: Target temperature reached! Current: 24.8°C"
**And** the SSE stream should emit a `ui-alert` event
**And** the browser should play the "temp-alert" audio (unless muted)
**And** the alert dialog should appear with the message (unless muted or in test mode)

### Scenario: Approaching Target Temperature Warning
**Given** a sensor with target temperature set to 25°C
**And** the approaching threshold is configured to 2.0°C (default)
**And** the target_reached threshold is 0.5°C
**And** notifications are enabled
**When** the sensor reports a temperature of 23.5°C (between 0.5°C and 2.0°C from target)
**Then** a notification should be sent via ntfy with message "{sensor_name}: Approaching target temperature! Current: 23.5°C"
**And** `state.ui_alert` should be set with audioId "temp-warning" and message "{sensor_name}: Approaching target temperature! Current: 23.5°C"
**And** the SSE stream should emit a `ui-alert` event
**And** the browser should play the "temp-warning" audio (unless muted)
**And** the alert dialog should appear with the message (unless muted or in test mode)

### Scenario: Temperature Exceeded Target Alert
**Given** a sensor with target temperature set to 25°C
**And** the exceeded threshold is configured to 2.0°C (default)
**And** notifications are enabled
**When** the sensor reports a temperature of 28°C (more than 2°C above target)
**Then** a notification should be sent via ntfy with message "{sensor_name}: Temperature exceeded target by 3.0°C! Current: 28.0°C"
**And** the notification priority should be "high"
**And** `state.ui_alert` should be set with audioId "temp-alert" and message "{sensor_name}: Temperature exceeded target by 3.0°C! Current: 28.0°C"
**And** the SSE stream should emit a `ui-alert` event
**And** the browser should play the "temp-alert" audio (unless muted)
**And** the alert dialog should appear with the message (unless muted or in test mode)

## Feature: Alert Muting (Browser-Side)

### Scenario: Muting Alerts Prevents Audio and Dialog
**Given** alerts are currently unmuted (alertsMuted = false in main.js)
**And** a sensor is being monitored
**When** the user clicks the "Mute Alerts" button
**Then** the button text should change to "Unmute Alerts"
**And** the alertsMuted flag should be set to true
**And** any currently playing audio should stop
**And** any open alert dialog should close
**And** future `playAlert()` calls should return early without playing audio or showing dialog

### Scenario: Muted Alerts Still Receive SSE Events
**Given** alerts are muted in the browser (alertsMuted = true)
**And** a sensor is being monitored with target temperature 25°C
**When** the sensor reports a temperature that triggers an alert (e.g., 24.8°C)
**Then** `state.ui_alert` should still be set on the server
**And** the SSE stream should still emit the `ui-alert` event
**And** the browser should receive the htmx:sseMessage event
**But** `playAlert()` should return early due to alertsMuted flag
**And** no audio should play
**And** no dialog should appear

### Scenario: Unmuting Alerts Restores Audio and Dialog
**Given** alerts are muted (alertsMuted = true)
**When** the user clicks the "Unmute Alerts" button
**Then** the button text should change to "Mute Alerts"
**And** the alertsMuted flag should be set to false
**And** any currently playing audio should stop (cleanup)
**And** any open alert dialog should close (cleanup)
**And** future temperature alerts should trigger full playAlert() behavior (audio + dialog)

## Feature: Alert Dismissing (Browser Dialog)

### Scenario: Dismissing Alert Dialog Closes It
**Given** an alert dialog is displayed with a temperature alert message
**When** the user clicks the "Dismiss" button
**Then** the alert dialog should close
**And** any playing audio should stop
**And** the audio playback should reset to position 0

### Scenario: Dismissing Alert Dialog with Escape Key
**Given** an alert dialog is displayed with a temperature alert message
**When** the user presses the Escape key
**Then** the alert dialog should close
**And** any playing audio should stop
**And** the audio playback should reset to position 0

### Scenario: Dismissing Alert Does Not Affect Server State
**Given** an alert dialog is displayed from a `ui-alert` SSE event
**When** the user dismisses the dialog
**Then** the dialog should close in the browser
**But** the server-side `state.ui_alert` is already cleared after emission
**And** no server-side state changes occur from dismissal
**And** future temperature readings can trigger new alerts

## Feature: Alert Cooldown Behavior (AlertManager)

### Scenario: AlertManager Cooldown Prevents Rapid Alerts
**Given** a sensor triggered an alert at timestamp T
**And** the AlertManager recorded this in `last_alert_times[sensor_id]`
**And** the cooldown period is 60 seconds (default)
**When** the same sensor temperature triggers another alert condition at T+30 seconds
**Then** `AlertManager.check_sensor_alert()` should return None
**And** no new alert should be created
**And** no notification should be sent

### Scenario: AlertManager Cooldown Expires After 60 Seconds
**Given** a sensor triggered an alert at timestamp T
**And** the AlertManager cooldown period is 60 seconds
**When** the same sensor temperature triggers another alert condition at T+65 seconds
**Then** `AlertManager.check_sensor_alert()` should return a new alert
**And** a new notification should be sent
**And** `last_alert_times[sensor_id]` should be updated to T+65

### Scenario: AlertManager Cooldown is Per-Sensor
**Given** sensor "sensor_1" triggered an alert and is in cooldown
**When** sensor "sensor_2" triggers an alert condition
**Then** sensor "sensor_2" should create a new alert immediately
**And** sensor "sensor_1"'s cooldown should not affect sensor "sensor_2"
**And** each sensor has independent `last_alert_times` tracking

### Scenario: Notification Cooldown is Separate from AlertManager
**Given** a sensor is being monitored with target temperature 25°C
**And** `last_notification_temp` is None (no previous notification)
**When** temperature reaches 24.8°C (target reached threshold)
**Then** a notification should be sent
**And** `last_notification_temp` should be set to 24.8
**And** this is independent of AlertManager cooldown tracking

## Feature: SSE Alert Delivery

### Scenario: UI Alert Delivered via SSE
**Given** a sensor is being monitored
**And** the browser has an active SSE connection to `/temperature-stream`
**When** `state.ui_alert` is set on the server with audioId and message
**Then** the SSE generator should detect `state.ui_alert` is not None
**And** the generator should emit a `format_sse_event("ui-alert", json.dumps(alert_info))`
**And** the generator should clear `state.ui_alert` to None
**And** the browser should receive an htmx:sseMessage event on the alert-receiver div
**And** the event detail should contain the alert JSON data

### Scenario: Alert Receiver Processes SSE Event
**Given** the browser has loaded main.js
**And** an htmx:sseMessage event is received on #alert-receiver
**When** the event detail.data contains valid JSON with audioId and message
**Then** the browser should parse the JSON
**And** should call `playAlert(audioId, message)`
**And** the alert should be displayed (unless muted or in test mode)

### Scenario: Test Mode Shows Toast Instead of Dialog
**Given** the application is running in test mode (window.TEST.noBlockingDialogs = true)
**And** an alert is triggered
**When** `playAlert()` is called
**Then** instead of showing a modal dialog
**A toast notification should appear at the top-right of the screen
**And** the toast should have data-testid="alert-toast"
**And** the toast should display for 2 seconds
**And** the toast should have data-visible="1" while displayed

## Feature: Notification System Integration

### Scenario: Notifications Enabled Sends to ntfy
**Given** notifications are enabled in config (ntfy.enabled = true)
**And** a sensor reaches target temperature
**When** `handle_sensor_notifications()` is called
**Then** `state.notification_manager.send_notification()` should be called
**And** the notification should be sent to the configured ntfy server
**And** the notification should include the sensor name in the message
**And** the notification should have appropriate tags (e.g., "thermometer", "target-reached")

### Scenario: Notifications Disabled Skips ntfy
**Given** notifications are disabled in config (ntfy.enabled = false)
**And** a sensor reaches target temperature
**When** `handle_sensor_notifications()` is called
**Then** the notification manager should return False without sending
**And** `state.ui_alert` should still be set for browser alerts
**And** browser alerts should still function normally

### Scenario: Notification Failure Does Not Block UI Alerts
**Given** notifications are enabled
**And** the ntfy server is unreachable
**When** a sensor reaches target temperature
**Then** `send_notification()` should fail and return False
**And** the failure should be logged
**But** `state.ui_alert` should still be set
**And** browser alerts should still be triggered via SSE

## Feature: Alert State Persistence

### Scenario: AlertManager State Persists During Monitoring
**Given** a sensor triggered an alert and is in cooldown
**And** the AlertManager has `last_alert_times[sensor_id]` set
**When** monitoring continues for the same sensor
**Then** the cooldown state should persist in memory
**And** subsequent alert checks should respect the cooldown
**And** the state persists until monitoring stops or application restarts

### Scenario: Mute State is Browser-Only
**Given** alerts are muted in the browser (alertsMuted = true)
**When** the user refreshes the browser page
**Then** the mute state should reset to false (unmuted)
**And** the "Mute Alerts" button should show "Mute Alerts"
**And** the mute state is not persisted to server or localStorage

### Scenario: UI Alert is Transient
**Given** `state.ui_alert` is set on the server
**When** the SSE stream emits the ui-alert event
**Then** `state.ui_alert` should be cleared to None immediately
**And** the alert is not persisted across page refreshes
**And** each alert is a one-time event delivery

## Feature: Error Handling

### Scenario: Sensor Read Error During Monitoring
**Given** a sensor is being monitored
**When** reading temperature raises an exception
**Then** the error should be caught and logged
**And** `state.error_message` should be set with the error details
**And** the error counter should increment
**And** monitoring should continue (unless max errors reached)

### Scenario: Max Errors Stops Monitoring
**Given** a sensor has encountered multiple read errors
**And** the error count reaches MAX_ERRORS (5)
**When** the next monitoring cycle runs
**Then** monitoring should stop (state.monitoring = False)
**And** a notification should be sent: "Temperature monitoring stopped due to errors"
**And** the notification priority should be "high"

### Scenario: Invalid Alert JSON in SSE
**Given** the browser receives an htmx:sseMessage event
**When** the event detail.data contains invalid JSON
**Then** JSON.parse() should throw an exception
**And** the error should be caught and logged to console
**And** the alert should not be displayed
**And** the browser should continue processing future events

## Architecture Summary

### Alert Flow Diagram
```
Temperature Reading
       ↓
handle_sensor_notifications()
       ↓
Check thresholds (target_reached, approaching, exceeded)
       ↓
       ├─→ Send ntfy notification (if enabled)
       └─→ Set state.ui_alert = {audioId, message, sensor_id}
              ↓
       SSE Generator (/temperature-stream)
              ↓
       Detect state.ui_alert != None
              ↓
       Emit format_sse_event("ui-alert", json.dumps(alert_info))
              ↓
       Clear state.ui_alert = None
              ↓
       Browser receives htmx:sseMessage on #alert-receiver
              ↓
       Parse JSON and call playAlert(audioId, message)
              ↓
       Check alertsMuted flag
              ↓
       ├─→ If muted: return early
       └─→ If unmuted: play audio + show dialog
```

### Component Responsibilities

**Server-Side (`monitoring.py`):**
- `monitor_temperature()` - Single sensor monitoring loop
- `monitor_dual_sensors()` - Dual sensor monitoring loop
- `monitor_sensors()` - Multi-sensor monitoring loop (1 to N sensors)
- `handle_sensor_notifications()` - Threshold checking and alert generation

**Server-Side (`state_manager.py`):**
- `AlertManager` - Cooldown tracking (60 seconds per sensor)
- `AppState.ui_alert` - Transient alert delivery mechanism

**Server-Side (`routes.py`):**
- `/temperature-stream` - SSE endpoint that emits ui-alert events
- `/dual-temperature-stream` - SSE endpoint for dual sensor mode
- `/sensors/stream` - SSE endpoint for multi-sensor mode

**Client-Side (`static/js/main.js`):**
- `playAlert(audioId, message)` - Display alert dialog and play audio
- `stopAllAlerts()` - Stop audio and close dialog
- `alertsMuted` - Browser-side mute flag
- Event listener for `htmx:sseMessage` on #alert-receiver

**Client-Side (`ui_components.py`):**
- `alert_audio_elements()` - Audio elements for temp-alert and temp-warning
- `alert_dialog()` - Modal dialog structure

### Configuration

**Thresholds (`config/config.toml`):**
```toml
[thresholds]
target_reached = 0.5    # Within 0.5°C of target
approaching = 2.0       # Within 2.0°C of target
exceeded = 2.0          # More than 2.0°C above target
alert_threshold = 2.0   # AlertManager threshold
differential = 5.0      # Max difference between sensors
```

**AlertManager (`state_manager.py:404`):**
```python
alert_cooldown_seconds = 60  # Default cooldown period
```

### Audio Files
- `static/alarm.mp3` - Used for temp-alert (audioId: "temp-alert")
- `static/classic.mp3` - Used for temp-warning (audioId: "temp-warning")

### Test Mode Behavior
When `window.TEST.noBlockingDialogs = true`:
- Alerts show as non-blocking toast notifications
- Toast appears at top-right with data-testid="alert-toast"
- Toast auto-dismisses after 2 seconds
- Prevents modal dialogs from blocking E2E tests

## Code References

### Alert Generation
- `monitoring.py:447-513` - `handle_sensor_notifications()` function
- `monitoring.py:88-119` - Alert generation in `monitor_temperature()`
- `monitoring.py:476-511` - UI alert setting with audioId and message

### Alert Delivery
- `routes.py:555-562` - SSE ui-alert emission in `/temperature-stream`
- `routes.py:686-691` - SSE ui-alert emission in `/sensors/stream`
- `routes.py:734-739` - SSE ui-alert emission in `/dual-temperature-stream`

### Alert Display
- `static/js/main.js:10-32` - `playAlert()` function
- `static/js/main.js:54-60` - `stopAllAlerts()` function
- `static/js/main.js:64-81` - htmx:sseMessage event listener
- `static/js/main.js:92-97` - Mute button handler

### Alert Management
- `state_manager.py:404-487` - `AlertManager` class
- `state_manager.py:413-452` - `check_sensor_alert()` method
- `state_manager.py:481-486` - `clear_sensor_alerts()` method

### Configuration
- `config_manager.py:80-98` - `ThresholdConfig` class
- `config/config.toml:22-28` - Threshold configuration values

## Related Documentation
- `design/validation/2025-10-08-direction-aware-alerts-validation.md` - Direction-aware alert implementation
- `design/plans/2025-10-07-direction-aware-alerts.md` - Alert system design
- `design/research/2025-10-07-research-notification-system-comprehensive.md` - Notification system overview
- `tests/unit/test_monitoring_notifications.py` - Alert unit tests
- `tests/e2e/test_temperature_monitoring_e2e.py` - Alert E2E tests
