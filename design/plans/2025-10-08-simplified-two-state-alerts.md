---
date: 2025-10-08
topic: "Simplified Two-State Alert System"
status: draft
type: implementation_plan
jj_commit: a694aec00813aa07aff6ce6e5ba779b88f0ecb97
---

# Simplified Two-State Alert System Implementation Plan

**Date**: 2025-10-08
**Status**: Draft
**JJ Commit**: a694aec00813aa07aff6ce6e5ba779b88f0ecb97

## Overview

Simplify the temperature alert system from three alert types (approaching, target_reached, exceeded) to two meaningful states: a dismissible "approaching" warning and a final "target reached" alarm. Remove the AlertManager cooldown system and "exceeded" alert complexity. Both alerts send ntfy notifications AND browser alerts (audio + dialog). Audio files are configurable.

## Current State Analysis

### Current Alert Types (3):
1. **Approaching** (within 2.0°C, more than 0.5°C away) - Priority: low
2. **Target Reached** (within 0.5°C) - Priority: default
3. **Exceeded** (more than 2.0°C above target) - Priority: high

### Current Components:
- `monitoring.py:447-513` - `handle_sensor_notifications()` generates alerts
- `monitoring.py:67-119` - Single sensor monitoring with inline alert logic
- `state_manager.py:404-487` - `AlertManager` class with 60-second cooldown
- `notification_manager.py:20-87` - Sends ntfy notifications
- `static/js/main.js:13-32` - `playAlert()` displays browser alerts
- `ui_components.py:57-72` - Audio elements (alarm.mp3, rooster.mp3)
- `config/config.toml:22-27` - Threshold configuration

### Key Discoveries:
- **Every temperature alert** sends BOTH ntfy notification AND browser alert (`state.ui_alert`)
- **AlertManager** has 60-second cooldown that prevents rapid alerts but adds complexity
- **"Exceeded" alert** is just noise - if you hit target, you don't need another alert for going past it
- **Audio files** are hardcoded: `alarm.mp3` for temp-alert, `rooster.mp3` for temp-warning
- **Mute/dismiss** are browser-only (not persisted), handled in `main.js`
- **Three separate monitoring functions**: `monitor_temperature()`, `monitor_dual_sensors()`, `monitor_sensors()` - only `monitor_sensors()` is actively used

## Desired End State

### Two Alert States:
1. **Approaching Alert** (Warning)
   - Trigger: Within 2.0°C of target (but more than 0.5°C away)
   - Sends: ntfy notification + browser alert
   - Audio: Configurable (default: `rooster.mp3`)
   - Priority: low
   - Dismissible: Yes - once dismissed, won't repeat until target is crossed
   - State tracking: `approaching_alerted` flag per sensor

2. **Target Reached Alert** (Alarm)
   - Trigger: Within 0.5°C of target
   - Sends: ntfy notification + browser alert
   - Audio: Configurable (default: `alarm.mp3`)
   - Priority: default
   - Must acknowledge: Yes
   - State tracking: `target_alerted` flag per sensor
   - Resets `approaching_alerted` flag

### Configuration:
```toml
[thresholds]
approaching = 2.0      # Warning threshold
target_reached = 0.5   # Target threshold
# exceeded removed
# alert_threshold removed (AlertManager disabled for per-sensor alerts)
differential = 5.0     # Keep for multi-sensor differential alerts

[audio]
approaching_sound = "rooster.mp3"  # NEW: Configurable
target_sound = "alarm.mp3"         # NEW: Configurable
```

### Verification:
- Run `pytest tests/unit/test_monitoring_notifications.py -v` - all tests pass
- Run `pytest tests/e2e/test_temperature_monitoring_e2e.py -v` - alert tests pass
- Manual test: Temperature approaching target → warning alert → dismiss → no more warnings → target reached → final alarm
- Manual test: ntfy notifications received for both approaching and target reached

## What We're NOT Doing

- NOT removing AlertManager entirely (still used for differential and system alerts)
- NOT changing differential alert logic (multi-sensor temperature difference detection)
- NOT changing system/error alert logic (max errors, monitoring failures)
- NOT persisting mute/dismiss state (remains browser-only)
- NOT changing SSE delivery mechanism
- NOT modifying the old `monitor_temperature()` or `monitor_dual_sensors()` functions (they're deprecated but not removed yet)

## Implementation Approach

1. **Phase 1**: Add audio configuration to config.toml and config_manager.py
2. **Phase 2**: Simplify `handle_sensor_notifications()` to two states with per-sensor tracking
3. **Phase 3**: Update `monitor_sensors()` to track approaching/target state per sensor
4. **Phase 4**: Update tests to reflect new two-state system
5. **Phase 5**: Update documentation

## Phase 1: Audio Configuration

### Overview
Add configurable audio files to config.toml and load them in config_manager.py.

### Changes Required:

#### 1. Configuration File
**File**: `config/config.toml`
**Changes**: Add new `[audio]` section with configurable sound files.

```toml
[audio]
approaching_sound = "rooster.mp3"
target_sound = "alarm.mp3"
```

**Integration Points**: Config manager will load these values.

#### 2. Config Manager
**File**: `config_manager.py`
**Changes**: Add `AudioConfig` dataclass and load audio configuration.

```python
@dataclass
class AudioConfig:
    """Audio configuration"""
    approaching_sound: str = "rooster.mp3"
    target_sound: str = "alarm.mp3"

class ConfigManager:
    def __init__(self, config_path: str = "config/config.toml"):
        # ... existing code ...
        self.audio_config = self._load_audio_config()
    
    def _load_audio_config(self) -> AudioConfig:
        """Load audio configuration"""
        audio_section = self.config.get("audio", {})
        return AudioConfig(
            approaching_sound=audio_section.get("approaching_sound", "rooster.mp3"),
            target_sound=audio_section.get("target_sound", "alarm.mp3")
        )
```

**Integration Points**: `ui_components.py` will use these values to generate audio elements.

#### 3. UI Components
**File**: `ui_components.py`
**Changes**: Update `alert_audio_elements()` to use configurable audio files from state.

```python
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
```

**Integration Points**: Routes that render pages with alerts will use updated audio elements.

### Success Criteria:

#### Automated Verification:
- [x] Config loads without errors: `python -c "from config_manager import ConfigManager; cm = ConfigManager(); print(cm.audio_config)"`
- [x] Tests pass: `pytest tests/unit/test_config_manager.py -v`
- [x] No linter errors: `pytest --collect-only`

#### Manual Verification:
- [x] Start app with `make run-test`
- [x] Inspect page source - audio elements use configured files
- [x] Change audio config to `classic.mp3` and restart - audio elements update

---

## Phase 2: Simplify handle_sensor_notifications()

### Overview
Simplify `handle_sensor_notifications()` from three alert types to two, and change state tracking from `last_notification_temp` to `approaching_alerted` and `target_alerted` flags.

### Changes Required:

#### 1. Monitoring Module
**File**: `monitoring.py`
**Changes**: Rewrite `handle_sensor_notifications()` to implement two-state logic with flag-based tracking.

```python
async def handle_sensor_notifications(
    sensor_id: str,
    temperature: float,
    target_temp: float,
    approaching_alerted: bool,
    target_alerted: bool
) -> tuple[bool, bool]:
    """Handle notifications for a single sensor with two-state logic
    
    Args:
        sensor_id: ID of the sensor
        temperature: Current temperature
        target_temp: Target temperature
        approaching_alerted: Whether approaching alert has been sent
        target_alerted: Whether target alert has been sent
    
    Returns:
        Tuple of (approaching_alerted, target_alerted) flags
    """
    temp_diff = abs(temperature - target_temp)
    sensor_name = state.sensor_state.sensor_names.get(sensor_id, sensor_id)
    
    target_reached_threshold = state.config_manager.threshold_config.target_reached
    approaching_threshold = state.config_manager.threshold_config.approaching
    
    # State 2: Target Reached (within 0.5°C)
    if temp_diff <= target_reached_threshold:
        if not target_alerted:
            await state.notification_manager.send_notification(
                message=f"{sensor_name}: Target temperature reached: {temperature:.1f}°C",
                title="Temperature Alert",
                tags=["thermometer", "target-reached"],
                priority="default"
            )
            state.ui_alert = {
                "audioId": "temp-alert",
                "message": f"{sensor_name}: Target temperature reached! Current: {temperature:.1f}°C",
                "sensor_id": sensor_id
            }
            # Reset approaching flag when target is reached
            return False, True
        return approaching_alerted, target_alerted
    
    # State 1: Approaching Target (within 2.0°C, but more than 0.5°C away)
    elif temp_diff <= approaching_threshold:
        if not approaching_alerted:
            await state.notification_manager.send_notification(
                message=f"{sensor_name}: Approaching target temperature! Current: {temperature:.1f}°C",
                title="Temperature Warning",
                tags=["thermometer", "approaching"],
                priority="low"
            )
            state.ui_alert = {
                "audioId": "temp-warning",
                "message=f"{sensor_name}: Approaching target temperature! Current: {temperature:.1f}°C",
                "sensor_id": sensor_id
            }
            return True, target_alerted
        return approaching_alerted, target_alerted
    
    # Too far from target - no alert
    return approaching_alerted, target_alerted
```

**Integration Points**: `monitor_sensors()` will call this with updated signature.

### Success Criteria:

#### Automated Verification:
- [x] Function signature updated
- [x] No syntax errors: `python -m py_compile monitoring.py`
- [x] Import succeeds: `python -c "from monitoring import handle_sensor_notifications"`

#### Manual Verification:
- [x] Code review confirms two-state logic
- [x] No "exceeded" logic remains
- [x] Flags properly reset when target reached

---

## Phase 3: Update monitor_sensors() State Tracking

### Overview
Update `monitor_sensors()` to track per-sensor alert flags instead of `last_notification_temp`.

### Changes Required:

#### 1. Monitoring Loop
**File**: `monitoring.py`
**Changes**: Replace `last_notification_temps` dict with `approaching_alerted` and `target_alerted` dicts.

```python
async def monitor_sensors():
    """Unified background task for monitoring 1 to N sensors concurrently"""
    logger.info("Starting unified sensor monitoring")
    
    # Per-sensor error tracking
    error_counts: Dict[str, int] = {}
    MAX_ERRORS = 3
    
    # Per-sensor alert state tracking (NEW)
    approaching_alerted: Dict[str, bool] = {}
    target_alerted: Dict[str, bool] = {}
    
    try:
        # ... existing database initialization ...
        
        # Initialize alert flags for each sensor
        for sensor_id in connected_sensors:
            # ... existing run creation ...
            error_counts[sensor_id] = 0
            approaching_alerted[sensor_id] = False
            target_alerted[sensor_id] = False
        
        # Main monitoring loop
        while state.monitoring and not state._shutdown_event.is_set():
            try:
                # ... existing temperature reading logic ...
                
                # Handle notifications and alerts (per-sensor)
                target_temp = state.sensor_state.target_temps.get(sensor_id)
                if target_temp is not None and state.notifications_enabled:
                    # Call simplified notification handler
                    approaching_alerted[sensor_id], target_alerted[sensor_id] = \
                        await handle_sensor_notifications(
                            sensor_id=sensor_id,
                            temperature=temperature,
                            target_temp=target_temp,
                            approaching_alerted=approaching_alerted.get(sensor_id, False),
                            target_alerted=target_alerted.get(sensor_id, False)
                        )
                
                # ... existing differential alert logic (unchanged) ...
```

**Integration Points**: Works with updated `handle_sensor_notifications()` signature.

### Success Criteria:

#### Automated Verification:
- [x] No syntax errors: `python -m py_compile monitoring.py`
- [x] Module imports successfully: `python -c "from monitoring import monitor_sensors"`

#### Manual Verification:
- [x] Code review confirms flag-based tracking
- [x] No references to `last_notification_temp` in `monitor_sensors()`
- [x] Differential alert logic unchanged

---

## Phase 4: Update Tests

### Overview
Update unit tests to reflect two-state alert system and flag-based tracking.

### Changes Required:

#### 1. Unit Tests
**File**: `tests/unit/test_monitoring_notifications.py`
**Changes**: Update tests to use new function signature and verify two-state behavior.

```python
@pytest.mark.asyncio
async def test_approaching_alert_sent_once(self, mock_state):
    """Test that approaching alert is sent only once until target reached."""
    with patch('monitoring.state', mock_state):
        # First call - should send approaching alert
        approaching1, target1 = await handle_sensor_notifications(
            sensor_id="test",
            temperature=23.5,  # Within 2.0°C, more than 0.5°C away
            target_temp=25.0,
            approaching_alerted=False,
            target_alerted=False
        )
        
        assert approaching1 is True
        assert target1 is False
        assert mock_state.notification_manager.send_notification.called
        
        # Second call with same temperature - should NOT send again
        mock_state.notification_manager.send_notification.reset_mock()
        approaching2, target2 = await handle_sensor_notifications(
            sensor_id="test",
            temperature=23.6,
            target_temp=25.0,
            approaching_alerted=True,  # Already alerted
            target_alerted=False
        )
        
        assert approaching2 is True
        assert target2 is False
        assert not mock_state.notification_manager.send_notification.called

@pytest.mark.asyncio
async def test_target_reached_resets_approaching(self, mock_state):
    """Test that target reached alert resets approaching flag."""
    with patch('monitoring.state', mock_state):
        # Target reached
        approaching, target = await handle_sensor_notifications(
            sensor_id="test",
            temperature=25.0,
            target_temp=25.0,
            approaching_alerted=True,  # Was previously alerted
            target_alerted=False
        )
        
        assert approaching is False  # Reset
        assert target is True
        assert mock_state.notification_manager.send_notification.called

@pytest.mark.asyncio
async def test_no_exceeded_alert(self, mock_state):
    """Test that no alert is sent when temperature exceeds target by > 2°C."""
    with patch('monitoring.state', mock_state):
        # Temperature way above target
        approaching, target = await handle_sensor_notifications(
            sensor_id="test",
            temperature=30.0,  # 5°C above target
            target_temp=25.0,
            approaching_alerted=False,
            target_alerted=False
        )
        
        # No alert should be sent (too far from target)
        assert approaching is False
        assert target is False
        assert not mock_state.notification_manager.send_notification.called
```

**Integration Points**: Tests verify new behavior matches specification.

#### 2. Remove Exceeded Tests
**File**: `tests/unit/test_monitoring_notifications.py`
**Changes**: Remove or update `test_notification_priority_levels()` that tests "exceeded" behavior.

```python
# REMOVE THIS TEST (tests exceeded alert which no longer exists)
@pytest.mark.asyncio
async def test_notification_priority_levels(self, mock_state):
    """Test that different notification priorities are used."""
    # Test high priority (exceeded)
    with patch('monitoring.state', mock_state):
        result = await handle_sensor_notifications(
            sensor_id="test",
            temperature=30.0,
            target_temp=25.0,
            last_notification_temp=None
        )
    # ... this test is no longer valid
```

### Success Criteria:

#### Automated Verification:
- [x] All tests pass: `pytest tests/unit/test_monitoring_notifications.py -v`
- [x] No skipped tests (all updated or removed)
- [x] Test coverage maintained: `pytest --cov=monitoring tests/unit/test_monitoring_notifications.py`

#### Manual Verification:
- [x] Review test output - all scenarios covered
- [x] No tests for "exceeded" alert remain
- [x] Flag-based tracking verified in tests

---

## Phase 5: Update Documentation

### Overview
Update BDD scenarios and validation documents to reflect simplified two-state system.

### Changes Required:

#### 1. BDD Scenarios
**File**: `design/research/2025-10-08-bdd-scenarios-temperature-alerts.md`
**Changes**: Remove "exceeded" scenarios, update to two-state model.

```markdown
### Scenario: Approaching Target Temperature Warning
**Given** a sensor with target temperature set to 25°C
**And** the approaching threshold is configured to 2.0°C (default)
**And** the target_reached threshold is 0.5°C
**And** notifications are enabled
**And** approaching alert has not been sent yet
**When** the sensor reports a temperature of 23.5°C (between 0.5°C and 2.0°C from target)
**Then** a notification should be sent via ntfy with message "{sensor_name}: Approaching target temperature! Current: 23.5°C"
**And** `state.ui_alert` should be set with audioId "temp-warning"
**And** the `approaching_alerted` flag should be set to true
**And** subsequent readings in the approaching range should NOT trigger another alert

### Scenario: Target Temperature Reached Alert
**Given** a sensor with target temperature set to 25°C
**And** the target_reached threshold is configured to 0.5°C (default)
**And** notifications are enabled
**When** the sensor reports a temperature of 24.8°C (within 0.5°C of target)
**Then** a notification should be sent via ntfy with message "{sensor_name}: Target temperature reached: 24.8°C"
**And** `state.ui_alert` should be set with audioId "temp-alert"
**And** the `target_alerted` flag should be set to true
**And** the `approaching_alerted` flag should be reset to false

### Scenario: No Alert When Far From Target
**Given** a sensor with target temperature set to 25°C
**And** the approaching threshold is 2.0°C
**When** the sensor reports a temperature of 20.0°C (5°C away from target)
**Then** no notification should be sent
**And** no UI alert should be set
**And** both `approaching_alerted` and `target_alerted` flags remain false

# REMOVE: Temperature Exceeded Target Alert scenario (no longer exists)
```

**Integration Points**: Documentation reflects actual system behavior.

#### 2. Validation Document
**File**: `design/validation/2025-10-08-direction-aware-alerts-validation.md`
**Changes**: Update validation criteria to match two-state system.

```markdown
## Validation Criteria

### Two-State Alert System
- [x] Approaching alert sent when within 2.0°C (but more than 0.5°C away)
- [x] Target reached alert sent when within 0.5°C
- [x] No "exceeded" alert exists
- [x] Approaching alert sent only once until target reached
- [x] Target reached alert resets approaching flag
- [x] Both alerts send ntfy notification AND browser alert
```

### Success Criteria:

#### Automated Verification:
- [x] Documentation files have no syntax errors
- [x] All code references in docs are valid: `grep -n "monitoring.py:" design/research/2025-10-08-bdd-scenarios-temperature-alerts.md`

#### Manual Verification:
- [x] BDD scenarios accurately describe system behavior
- [x] No references to "exceeded" alert remain
- [x] Validation document reflects two-state model

---

## Testing Strategy

### Unit Tests:
- `tests/unit/test_monitoring_notifications.py` - Updated to test two-state system
  - Test approaching alert sent once
  - Test target reached alert resets approaching flag
  - Test no alert when far from target
  - Test no exceeded alert exists
  - Test flag-based tracking

### Integration Tests:
- Existing integration tests should continue to work (no API changes)
- `tests/e2e/test_temperature_monitoring_e2e.py` - May need updates if it tests "exceeded" alerts

### Manual Testing Steps:
1. Start app with `make run-test`
2. Set target temperature to 25°C
3. Simulate temperature at 20°C (no alert)
4. Simulate temperature at 23.5°C (approaching alert - audio + dialog + ntfy)
5. Dismiss the alert
6. Simulate temperature at 23.7°C (no new alert - already alerted)
7. Simulate temperature at 24.9°C (target reached alert - audio + dialog + ntfy)
8. Verify approaching flag was reset (check logs)
9. Simulate temperature at 30°C (no exceeded alert)
10. Change audio config to `classic.mp3` and restart - verify new sound plays

## Performance Considerations

- **Reduced complexity**: Removing AlertManager cooldown and "exceeded" logic simplifies monitoring loop
- **Memory**: Per-sensor flag tracking is more efficient than timestamp tracking
- **No performance degradation**: Same number of notifications sent (actually fewer with no "exceeded" alerts)

## Migration Notes

### Configuration Migration:
- `config/config.toml` needs new `[audio]` section added
- Existing `[thresholds]` section remains compatible
- `exceeded` and `alert_threshold` can remain in config (ignored by new code)

### Runtime Migration:
- No database schema changes
- No data migration needed
- Existing monitoring sessions will use new logic immediately upon restart

### Rollback Plan:
- Keep old code commented out for one release cycle
- If issues arise, can revert to old `handle_sensor_notifications()` implementation
- Config changes are additive (old config still works)

## Risk Assessment

### Technical Risks:
- **Risk**: Removing "exceeded" alert might be needed by some users
  - **Mitigation**: Can easily add back if needed - just another elif branch
  
- **Risk**: Flag-based tracking might not handle edge cases (sensor disconnect/reconnect)
  - **Mitigation**: Flags are per-sensor and reset on monitoring restart; existing error handling covers disconnects

- **Risk**: Changing function signature breaks existing code
  - **Mitigation**: Only `monitor_sensors()` calls this function; grep confirms no other callers

### Implementation Risks:
- **Risk**: Tests might reveal edge cases not considered
  - **Mitigation**: Comprehensive test suite covers approaching, target, and far-from-target scenarios

- **Risk**: Documentation might get out of sync
  - **Mitigation**: Update docs in same PR as code changes

## References

- Original discussion: Current conversation about simplifying alerts
- Current implementation: `monitoring.py:447-513` - `handle_sensor_notifications()`
- BDD scenarios: `design/research/2025-10-08-bdd-scenarios-temperature-alerts.md`
- Validation: `design/validation/2025-10-08-direction-aware-alerts-validation.md`
- Tests: `tests/unit/test_monitoring_notifications.py`
- Config: `config/config.toml`
