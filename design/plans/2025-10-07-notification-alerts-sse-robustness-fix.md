---
-# [Feature/Component Name] Design Document
date: 2025-10-07
topic: "Notification Alerts SSE Robustness Fix"
status: draft
type: implementation_plan
jj_commit: implement: fix-dual-sensor-sse-mismatch
---

# Notification Alerts SSE Robustness Fix

**Date**: 2025-10-07
**Status**: Draft
**JJ Commit**: implement: fix-dual-sensor-sse-mismatch

## Overview

Harden the client SSE handler and ensure all SSE endpoints emit `ui-alert` so audio/dialog alerts work reliably in single and dual views. Add debug logging to validate end-to-end flow.

## Current State Analysis

- Server sets `state.ui_alert` and emits `ui-alert` in `/temperature-stream` and `/sensors/stream`.
- `/dual-temperature-stream` does not emit `ui-alert`.
- Client handler in `static/js/main.js` only reads `event.detail.event` and `event.detail.data`, while htmx-sse can provide `name`/`message` or nested `messageEvent.data`.

### Key Discoveries:
- `routes.py:545-552` emits `ui-alert` correctly in the single view stream.
- `routes.py:675-681` emits in multi-sensor stream.
- `routes.py:696-742` dual stream lacks `ui-alert` emission.
- `static/js/main.js:27-31` expects `event/detail` fields that may differ depending on htmx-sse.

## Desired End State

- Alerts play audio and show dialog in both single and dual views.
- SSE handler robustly handles event shapes and logs useful debug info.
- Server logs confirm `ui-alert` emission when it occurs.

## What We're NOT Doing

- No redesign of alert logic or thresholds.
- No changes to notification_manager or ntfy integration.

## Implementation Approach

- Minimal, targeted edits to JS event handling and dual stream emission; add lightweight logging.

## Phase 1: Client SSE Handler Hardening

### Overview
Support multiple htmx-sse event shapes and add console debug.

### Changes Required:

#### 1. Frontend Handler
**File**: `static/js/main.js`
**Changes**: Accept `event.detail.event` or `event.detail.name` and `data` or `message` or nested `messageEvent.data`. Log `event.detail` and handle JSON parsing errors gracefully.

```javascript
document.body.addEventListener('htmx:sseMessage', function(event) {
  const d = event.detail || {};
  console.debug('sseMessage detail:', d);
  const evtName = d.event || d.name;
  let payload = d.data ?? d.message ?? (d.messageEvent && d.messageEvent.data);
  if (evtName === 'ui-alert' && payload) {
    try {
      const alertInfo = typeof payload === 'string' ? JSON.parse(payload) : payload;
      playAlert(alertInfo.audioId, alertInfo.message);
    } catch (e) {
      console.warn('Failed to parse ui-alert payload:', e, payload);
    }
  }
});
```

### Success Criteria:
- [ ] Alerts trigger in single view when server emits `ui-alert`.
- [ ] Console shows `sseMessage detail:` with expected fields.

## Phase 2: Dual Stream `ui-alert` Emission

### Overview
Emit `ui-alert` from `/dual-temperature-stream` mirroring other streams.

### Changes Required:

#### 1. Server Emission
**File**: `routes.py`
**Changes**: In dual event generator, check `state.ui_alert`, log emission, yield `format_sse_event('ui-alert', json.dumps(alert_info))` before the regular message.

```python
# inside dual_event_generator loop, before sse_message(html_content)
if state.ui_alert:
    alert_info = state.ui_alert
    state.ui_alert = None
    logger.info(f"Emitting ui-alert (dual): {alert_info}")
    yield format_sse_event("ui-alert", json.dumps(alert_info))
```

### Success Criteria:
- [ ] Dual view receives `ui-alert` and plays audio/dialog.

## Phase 3: Emission Logging for Observability

### Overview
Add info logs at existing emission points.

### Changes Required:

#### 1. Server Logs
**File**: `routes.py`
**Changes**: Log when emitting `ui-alert` in `/temperature-stream` and `/sensors/stream`.

```python
logger.info(f"Emitting ui-alert: {alert_info}")
```

### Success Criteria:
- [ ] Logs include emission lines correlating with alerts.

## Testing Strategy

### Unit Tests:
- JS event parsing variations (simulate shapes); core logic invoked.

### Integration/E2E Tests:
- Single-view flow triggers `ui-alert` and audio.
- Dual-view flow triggers `ui-alert` and audio.

### Manual Testing Steps:
1. Start app in single view, enable notifications, approach target.
2. Observe console debug and alert dialog/audio.
3. Switch to dual mode, start monitoring, repeat.

## Performance Considerations

- Negligible impact; changes are conditional and tiny.

## Migration Notes

- None.

## Risk Assessment

### Technical Risks:
- Event shape differences across htmx-sse versions: mitigated by robust parsing and debug logs.

### Implementation Risks:
- None significant; small surface area.

## References

- Research: `design/research/2025-10-07-research-notification-system-comprehensive.md`
- Server: `routes.py`
- Client: `static/js/main.js`
