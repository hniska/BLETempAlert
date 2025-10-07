---
date: 2025-10-07T22:16:57+02:00
topic: "Direction-aware per-sensor alerts (disable generic path)"
status: completed
type: implementation_plan
jj_commit: unknown
---

# Direction-aware per-sensor alerts (disable generic path)

**Date**: 2025-10-07T22:16:57+02:00
**Status**: Draft
**JJ Commit**: unknown

## Overview
Disable the generic per-sensor AlertManager alert path in `monitoring.py` and rely solely on `handle_sensor_notifications()` for per-sensor notifications. This keeps direction-aware logic and prevents duplicate alerts while retaining AlertManager for differential and error/system alerts.

## Current State Analysis
- Generic alert path: `monitoring.py:392-416` invokes `AlertManager.check_sensor_alert()` using `thresholds.alert_threshold` from `config/config.toml`.
- Specific per-sensor notifications: `monitoring.py:418-427` calls `handle_sensor_notifications()` which implements target-reached, approaching, and exceeded logic.
- AlertManager class: `state_manager.py:404+` provides per-sensor threshold alerting, cooldowns, priorities, and differential alerts.

### Key Discoveries:
- `AlertManager.check_sensor_alert()` is used alongside `handle_sensor_notifications()` within the same loop.
- Config thresholds present in `config/config.toml:22-28` and loaded by `config_manager.py`.

## Desired End State
- Only `handle_sensor_notifications()` generates per-sensor UI/ntfy alerts.
- AlertManager remains initialized and used for differential alerts and error/system notifications.
- No duplicate/parallel per-sensor alerts emitted.

## What We're NOT Doing
- Not changing threshold values in `config/config.toml`.
- Not altering `handle_sensor_notifications()` logic.
- Not removing `AlertManager` from the application.

## Implementation Approach
- Gate or remove the generic per-sensor AlertManager notification block in `monitoring.py:392-416`.
- Keep computation of `direction` if needed elsewhere; otherwise, minimally touch surrounding code.
- Ensure SSE/UI alert (`state.ui_alert`) remains driven by `handle_sensor_notifications()`.

## Phase 1: Gate generic per-sensor alerts

### Overview
Prevent generic AlertManager per-sensor alerts from sending notifications and setting `state.ui_alert`.

### Changes Required:

#### 1. Monitoring
**File**: `monitoring.py`
**Changes**: Comment or guard the block that sends the generic temperature alert and sets `state.ui_alert` after `check_sensor_alert()`.

```python
# Pseudocode: wrap in conditional that is always false or controlled by config flag if present
if False and alert and state.notifications_enabled:
    ...  # send_notification + state.ui_alert
```

**Integration Points**: `handle_sensor_notifications()` remains as-is; differential alerts remain as-is further below.

### Success Criteria:

#### Automated Verification:
- [x] Unit tests for `handle_sensor_notifications()` still pass: `pytest -k monitoring_notifications`
- [x] No linter errors: `pytest -q` (repo uses pytest and lints in CI)

#### Manual Verification:
- [x] With target 25°C and current 20°C, no generic "Temperature alert!" UI/ntfy message occurs.
- [x] Approaching/Target/Exceeded messages still appear per thresholds.
- [x] Differential alert path unaffected.

---

## Phase 2: Tests

### Overview
Add/adjust unit tests to ensure no generic alert emission and correct direction-aware behavior remains.

### Changes Required:

#### 1. Tests
**File**: `tests/unit/test_monitoring_notifications.py`
**Changes**: Add test to assert no alert emitted when 4–5°C below target via generic path. Validate approaching/target/exceeded behaviors unaffected.

### Success Criteria:

#### Automated Verification:
- [x] `pytest -m "not integration"` passes

#### Manual Verification:
- [x] Observed SSE UI displays only the specific messages.

---

## Testing Strategy
- Unit tests around `handle_sensor_notifications()` and a smoke test around the monitoring loop to ensure the generic path no longer triggers a send.

## Performance Considerations
No material change; fewer notifications may slightly reduce load.

## Migration Notes
None. Change is runtime-only; no schema or data migration.

## Risk Assessment

### Technical Risks:
- Risk: Accidental removal of needed alerts. Mitigation: keep AlertManager for differential and system alerts; limit change scope to per-sensor generic path.

### Implementation Risks:
- Risk: Tests rely on generic path. Mitigation: update tests to assert reliance on `handle_sensor_notifications()` only.

## References
- Research: `design/research/2025-10-07-research-double-alert-manager.md`
- Code: `monitoring.py`, `state_manager.py`, `config_manager.py`, `config/config.toml`


