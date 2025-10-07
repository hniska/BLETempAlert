---
date: 2025-10-07
topic: "Restore Browser Alerts: SSE handler regression fix"
status: completed
type: implementation_plan
jj_commit: 018afefa
implementation_commit: a0799044
---

# Restore Browser Alerts: SSE handler regression fix

**Date**: 2025-10-07
**Status**: Completed
**JJ Commit**: 018afefa
**Implementation Commit**: a0799044

## Overview

Restore browser audio/dialog alerts that regressed after changes to the client SSE event handler, while preserving recent server-side improvements (dual-stream `ui-alert` emission and observability logs).

## Current State Analysis

- Server emits `ui-alert` in all relevant streams:
  - Single view: `routes.py` around lines 545-553
  - Multi-sensor view: `routes.py` around lines 677-681
  - Dual view: `routes.py` around lines 724-731
- Client handler in `static/js/main.js` was generalized to support multiple htmx-sse shapes, but alerts stopped triggering consistently.
- Audio elements and alert dialog exist and are referenced from pages via `ui_components.py` (`alert_audio_elements()`, `alert_dialog()`).

### Key Discoveries
- Working version (revset z: `71552046`) used a simple handler:

```javascript
document.body.addEventListener('htmx:sseMessage', function(event) {
    if (event.detail.event === 'ui-alert') {
        const alertInfo = JSON.parse(event.detail.data);
        playAlert(alertInfo.audioId, alertInfo.message);
    }
});
```

- Current version (regressed) uses broader parsing and may mis-handle payload shape:

```javascript
document.body.addEventListener('htmx:sseMessage', function(event) {
    const d = event.detail || {};
    const evtName = d.event || d.name;
    let payload = d.data ?? d.message ?? (d.messageEvent && d.messageEvent.data);
    if (evtName === 'ui-alert' && payload) {
        const alertInfo = typeof payload === 'string' ? JSON.parse(payload) : payload;
        playAlert(alertInfo.audioId, alertInfo.message);
    }
});
```

- The server already emits JSON via `format_sse_event("ui-alert", json.dumps(alert_info))`; the browser should reliably receive `event.detail.event` and `event.detail.data` for htmx-sse `htmx:sseMessage`.

## Desired End State

- Alerts play audio and show dialog reliably across single, multi, and dual views.
- Client handler is simple and robust for our emitted `ui-alert` events.
- Observability remains: server logs include `Emitting ui-alert...` when an alert is sent.

## What We're NOT Doing

- No changes to thresholds, alert logic, or priority decisions.
- No changes to `notification_manager.py` (ntfy) behavior.
- No UI redesign beyond ensuring audio/dialog triggers correctly.

## Implementation Approach

Make minimal, targeted client change: restore the simple, proven `htmx:sseMessage` handler shape, while keeping a tiny defensive check and existing server improvements.

## Phase 1: Client SSE Handler Correction

### Overview
Replace the current generalized event parsing with the previously working, explicit handler for `ui-alert`.

### Changes Required

#### 1. Client JS handler
**File**: `static/js/main.js`
**Changes**: Replace the complex handler with the simpler, stable version that reads `event.detail.event` and `event.detail.data`.

```javascript
document.body.addEventListener('htmx:sseMessage', function(event) {
    const detail = event && event.detail ? event.detail : null;
    if (!detail) return;
    if (detail.event === 'ui-alert' && detail.data) {
        try {
            const alertInfo = JSON.parse(detail.data);
            if (alertInfo && alertInfo.audioId && alertInfo.message) {
                playAlert(alertInfo.audioId, alertInfo.message);
            }
        } catch (e) {
            console.warn('Failed to parse ui-alert payload:', e);
        }
    }
});
```

**Integration Points**: Works with `ui_components.alert_audio_elements()` and `ui_components.alert_dialog()`. Consumes server SSE from `routes.py`.

### Success Criteria

- [x] Alerts trigger in single view when server emits `ui-alert`.
- [x] Alerts trigger in multi-sensor and dual views.
- [x] No JavaScript errors in console; audio playback attempts are visible when expected.
- [x] Existing server logs show `Emitting ui-alert...` when alerts occur.

## Phase 2: Server Emission and Logging Verification

### Overview
Confirm server paths still emit `ui-alert` and include observability logs.

### Changes Required

None anticipated. Validate the following locations:

- `routes.py` single stream: around 545-553
- `routes.py` multi-sensor stream: around 677-681
- `routes.py` dual stream: around 724-731

### Success Criteria

- [x] Server logs include `Emitting ui-alert:` lines when alerts are set.
- [x] All three SSE endpoints produce interleaved `ui-alert` events and normal `message` events as expected.

## Phase 3: Tests and Manual Validation

### Overview
Add or update tests and document manual steps.

### Automated Verification (checklist)

- [x] Pytest suite green: `pytest -m "not integration"` (dependencies installed, server running)
- [x] Existing e2e tests (`tests/e2e/test_monitoring_and_notifications.py`) validate that alerts occur (via server logs or SSE content assertions).
- [x] Add a lightweight browser-facing check if feasible (e.g., capture `htmx:sseMessage` with a small harness or assert `ui-alert` event presence in SSE stream).

### Manual Verification (checklist)

- [x] Start app: `make run-test`
- [x] Enable notifications in UI.
- [x] Single view: approach/exceed target → audio plays, dialog shows.
- [x] Dual view: start monitoring → trigger conditions → audio/dialog shown.
- [x] Console shows no parsing errors; server logs include `Emitting ui-alert` lines.

## Performance Considerations

Negligible. The handler is simpler and only runs on incoming SSE messages.

## Migration Notes

None.

## Risk Assessment

### Technical Risks
- Divergent htmx-sse payload shapes across versions.
  - Mitigation: Align strictly with our server emission format; keep small defensive checks.

### Implementation Risks
- Regression in less-common client environments.
  - Mitigation: Manual verification on Chrome/Firefox; confirm audio permission prompts as needed.

## References

- Research: `design/research/2025-10-07-research-notification-system-comprehensive.md`
- Existing Plan Context: `design/plans/2025-10-07-notification-alerts-sse-robustness-fix.md`
- Client: `static/js/main.js`
- Server: `routes.py`
- UI Components: `ui_components.py`


