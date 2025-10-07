---
date: 2025-10-07T22:12:28+0200
topic: "Double AlertManager vs handle_sensor_notifications"
status: complete
jj_commit: unknown
---

# Research: Double AlertManager vs handle_sensor_notifications

**Date**: 2025-10-07T22:12:28+0200
**Research Topic**: Research this double alert manager thing
**JJ Commit**: unknown

## Research Question
How do the two notification systems (AlertManager and handle_sensor_notifications) coexist in the current codebase, and where are they implemented and invoked?

## Summary
The codebase has two parallel notification mechanisms that can both trigger alerts: (1) a generic per-sensor alert via `AlertManager.check_sensor_alert()` used in `monitoring.py` for each sensor with a configurable `alert_threshold`; and (2) a more specific per-sensor notification helper `handle_sensor_notifications()` that implements three-tier notifications (target reached, approaching, exceeded). Both are invoked within the unified monitoring loop, resulting in two potential alert paths for the same temperature reading.

## Detailed Findings

### 1) Generic Alerts via AlertManager
- Location of invocation: `monitoring.py:392-416`
- Purpose: Per-sensor alert based on absolute difference from target using `alert_threshold`.
- Behavior: Computes `temp_diff = abs(temperature - target_temp)` and calls `AlertManager.check_sensor_alert(...)`. If a non-None alert is returned and notifications are enabled, it sends a generic notification and sets `state.ui_alert`.

```392:416:/home/hniska/stash.tail-f.com/BLETempAlertWeb/monitoring.py
# Check for alerts using AlertManager
temp_diff = abs(temperature - target_temp)
direction = "heating" if target_temp > temperature else "cooling"

alert = state.alert_manager.check_sensor_alert(
    sensor_id=sensor_id,
    current_temp=temperature,
    target_temp=target_temp,
    threshold=state.config_manager.threshold_config.alert_threshold,
    direction=direction
)

if alert and state.notifications_enabled:
    sensor_name = state.sensor_state.sensor_names.get(sensor_id, sensor_id)
    await state.notification_manager.send_notification(
        message=f"{sensor_name}: Temperature alert! Current: {temperature:.1f}°C, Target: {target_temp:.1f}°C (diff: {temp_diff:.1f}°C)",
        title="Temperature Alert",
        tags=["thermometer", "alert"],
        priority=alert['priority']
    )
    state.ui_alert = {
        "audioId": "temp-alert",
        "message": f"{sensor_name}: Temperature alert! Current: {temperature:.1f}°C",
        "sensor_id": sensor_id
    }
```

- AlertManager definition and behavior: `state_manager.py:413-452`
- Core logic: Uses absolute difference and compares against threshold; includes cooldown and priority selection.

```413:452:/home/hniska/stash.tail-f.com/BLETempAlertWeb/state_manager.py
def check_sensor_alert(self, sensor_id: str, current_temp: float, target_temp: float, 
                      threshold: float, direction: str) -> Optional[Dict[str, Any]]:
    # cooldown check ...
    temp_diff = abs(current_temp - target_temp)
    if temp_diff >= threshold:
        # determine priority and build alert dict
        return alert
    return None
```

- Configuration: `config/config.toml:22-28` defines `alert_threshold`, loaded in `config_manager.py:84-97`.

```22:28:/home/hniska/stash.tail-f.com/BLETempAlertWeb/config/config.toml
[thresholds]
target_reached = 0.5
approaching = 2.0
exceeded = 2.0
alert_threshold = 2.0
differential = 5.0
```

### 2) Specific Per-Sensor Notifications via Helper
- Location of invocation: `monitoring.py:418-427` immediately after the AlertManager block.
- Purpose: Send tiered, scenario-specific notifications; also updates `last_notification_temps`.

```418:427:/home/hniska/stash.tail-f.com/BLETempAlertWeb/monitoring.py
# Also send simpler notifications for target reached
if state.notifications_enabled:
    last_notif = await handle_sensor_notifications(
        sensor_id=sensor_id,
        temperature=temperature,
        target_temp=target_temp,
        last_notification_temp=last_notification_temps.get(sensor_id)
    )
    if last_notif is not None:
        last_notification_temps[sensor_id] = last_notif
```

- Helper implementation: `monitoring.py:473-539`.
- Logic tiers: (a) target reached (within `target_reached`); (b) approaching (between `target_reached` and `approaching`); (c) exceeded (greater than `target_temp + exceeded`). For each case, sends a notification and sets `state.ui_alert`.

```493:537:/home/hniska/stash.tail-f.com/BLETempAlertWeb/monitoring.py
# Target temperature reached
if temp_diff <= target_reached_threshold and (...):
    await state.notification_manager.send_notification(...)
    state.ui_alert = {...}
    return temperature

# Approaching target
elif temp_diff <= state.config_manager.threshold_config.approaching and temp_diff > target_reached_threshold and (...):
    await state.notification_manager.send_notification(...)
    state.ui_alert = {...}
    return temperature

# Exceeded target by more than configured threshold
elif temperature > target_temp + state.config_manager.threshold_config.exceeded and (...):
    await state.notification_manager.send_notification(...)
    state.ui_alert = {...}
    return temperature

return None
```

## Code References
- `monitoring.py:392-416` - AlertManager invocation and notification
- `state_manager.py:413-452` - `AlertManager` class and `check_sensor_alert()` logic
- `monitoring.py:418-427` - `handle_sensor_notifications()` invocation
- `monitoring.py:473-539` - `handle_sensor_notifications()` implementation
- `config/config.toml:22-28` - Threshold configuration including `alert_threshold`
- `config_manager.py:84-97` - Thresholds dataclass with `alert_threshold`
- `routes.py:96-99, 826-829` - Places where `AlertManager` is instantiated alongside `SensorManager`

## Design Documentation References
- `design/research/2025-10-07-research-notification-system-comprehensive.md` - Notes AlertManager integration and helper function
- `design/UNIFIED_MULTI_SENSOR_SUMMARY.md` - Alert system summary and integration points
- `design/research/2025-10-06-phase3-completion-report.md` - Phase 3: AlertManager integration details

## Architecture Documentation
- Alert pipeline in unified monitoring:
  1. For each connected sensor, compute `temp_diff` and `direction`.
  2. Invoke `AlertManager.check_sensor_alert(...)` with `alert_threshold`.
  3. If alert returned and notifications enabled, send generic alert and set `state.ui_alert`.
  4. Independently, invoke `handle_sensor_notifications(...)` for tiered notifications; update `last_notification_temps`.
  5. Optionally, check differential alerts across sensors.

## Implementation Patterns
- Parallel use of a manager-based generic alert (priority, cooldown) and a helper-based tiered notification for per-sensor context.
- Configuration-driven thresholds loaded via `ConfigManager`.
- SSE/UI alert populated from both paths by assigning `state.ui_alert`.

## Component Interactions
- `monitoring.py` orchestrates per-sensor alert checks and notifications.
- `AlertManager` encapsulates threshold/cooldown/priority logic.
- `NotificationManager` handles message delivery.
- `routes.py` ensures managers are available when monitoring routes initialize.

## Open Questions
- None for this research scope; document strictly reflects current implementation.

## Related Files
- `monitoring.py`
- `state_manager.py`
- `config_manager.py`
- `config/config.toml`
- `routes.py`


