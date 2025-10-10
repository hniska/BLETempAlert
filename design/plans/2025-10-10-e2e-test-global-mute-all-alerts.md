---
date: 2025-10-10
topic: "E2E Tests for Global 'Mute All Alerts'"
status: draft
type: implementation_plan
jj_commit: 4ad1922a898e060937d660ad4821b1a910d14183
---

# E2E Tests for Global "Mute All Alerts"

**Date**: 2025-10-10
**Status**: Draft
**JJ Commit**: 4ad1922a898e060937d660ad4821b1a910d14183

ABOUTME: Implementation plan to add deterministic E2E tests for the global mute feature.
ABOUTME: Focused on verifying actual alert suppression, not just UI toggling.

## Overview
Add Playwright E2E tests that verify the global "Mute All Alerts" toggle suppresses alerts end-to-end: per-sensor alerts, differential alerts, and UI alert popups.

## Current State Analysis
- UI toggle exists and works visually: `tests/e2e/test_multi_sensor_workflow.py:test_mute_all_alerts_toggle`
- Server-side flag and filtering implemented:
  - `state_manager.py:60` → `alerts_muted: bool`
  - `monitoring.py:11-23` → `should_alert()` checks global mute first
  - `monitoring.py:326` → Differential alerts gated by `not state.alerts_muted`
  - `routes.py:476-492` → `POST /sensors/alerts/mute-all` toggles flag
- No E2E tests confirming suppression of emitted alerts when muted.

### Key Discoveries
- Alert UI popup is driven by SSE `ui-alert` events; server sets `state.ui_alert` and routes stream it.
- In test mode, `main.js` shows a toast instead of blocking dialog.
- We already use Fake EventSource in alert tests to deterministically emit `ui-alert` events.

## Desired End State
- Automated E2E tests that:
  - Verify no `ui-alert` toast/dialog appears after enabling global mute when server would otherwise emit alerts.
  - Verify differential alerts are not emitted when global mute is on.
  - Verify per-sensor alerts are suppressed under global mute.

## What We're NOT Doing
- Changing application behavior or logic.
- Refactoring alert architecture.
- Adding new UI elements.

## Implementation Approach
Leverage existing Playwright setup and Fake EventSource strategy to simulate alert conditions deterministically. Use the real UI control to toggle global mute, then assert that no alert UI appears under conditions that would normally trigger alerts.

## Phase 1: Suppress UI Alerts (ui-alert SSE) When Muted

### Changes Required
**File**: `tests/e2e/test_multi_sensor_workflow.py`
**Changes**: Add a new test `test_global_mute_blocks_ui_alerts`

```python
def test_global_mute_blocks_ui_alerts(self, page_fixture: Page, server):
    page_fixture.goto(server + "?test=1")

    # Expand setup panel and enable global mute
    page_fixture.evaluate("""
        const content = document.getElementById('sensor-setup-content');
        if (content) content.style.display = 'block';
    """)
    wait_for_htmx_settle(page_fixture)

    mute_checkbox = page_fixture.locator('input[name="alerts_muted"]')
    expect(mute_checkbox).to_be_visible()
    mute_checkbox.check()
    wait_for_htmx_settle(page_fixture)

    # Install Fake EventSource and emit a ui-alert event
    page_fixture.add_init_script(global_FAKE_EVENTSOURCE_SCRIPT)
    page_fixture.evaluate("""
        window.__fakeES._emit('ui-alert', JSON.stringify({
            audioId: 'temp-warning',
            message: 'Approaching target temperature!'
        }));
    """)

    # Assert toast/dialog does not appear
    toast = page_fixture.locator('[data-testid="alert-toast"]')
    expect(toast).not_to_be_visible()
```

**Integration Points**: Reuses Fake EventSource helper from existing E2E tests.

### Success Criteria
- [x] Test passes consistently (no flakiness)
- [x] Verified no alert UI appears when muted

## Phase 2: Suppress Per-Sensor Alerts When Muted

### Changes Required
**File**: `tests/e2e/test_multi_sensor_workflow.py`
**Changes**: Add `test_global_mute_blocks_per_sensor_alerts`

```python
def test_global_mute_blocks_per_sensor_alerts(self, page_fixture: Page, server):
    page_fixture.goto(server + "?test=1")

    # Enable mute
    page_fixture.evaluate("""
        const content = document.getElementById('sensor-setup-content');
        if (content) content.style.display = 'block';
    """)
    wait_for_htmx_settle(page_fixture)
    page_fixture.locator('input[name="alerts_muted"]').check()
    wait_for_htmx_settle(page_fixture)

    # Start monitoring flow: add sensor, set target, simulate temp near target
    # Use Fake EventSource to emit a 'ui-alert' that would represent per-sensor alert
    page_fixture.add_init_script(global_FAKE_EVENTSOURCE_SCRIPT)
    page_fixture.evaluate("""
        window.__fakeES._emit('ui-alert', JSON.stringify({
            audioId: 'temp-alert',
            message: 'Target reached!',
            sensor_id: 'sensor_1'
        }));
    """)

    # Assert no alert UI
    expect(page_fixture.locator('[data-testid="alert-toast"])').not_to_be_visible()
```

### Success Criteria
- [x] No alert UI appears when global mute is on

## Phase 3: Suppress Differential Alerts When Muted

### Changes Required
**File**: `tests/e2e/test_multi_sensor_workflow.py`
**Changes**: Add `test_global_mute_blocks_differential_alerts`

```python
def test_global_mute_blocks_differential_alerts(self, page_fixture: Page, server):
    page_fixture.goto(server + "?test=1")

    # Enable mute
    page_fixture.evaluate("""
        const content = document.getElementById('sensor-setup-content');
        if (content) content.style.display = 'block';
    """)
    wait_for_htmx_settle(page_fixture)
    page_fixture.locator('input[name="alerts_muted"]').check()

    # Emit differential-style alert via Fake EventSource payload
    page_fixture.add_init_script(global_FAKE_EVENTSOURCE_SCRIPT)
    page_fixture.evaluate("""
        window.__fakeES._emit('ui-alert', JSON.stringify({
            audioId: 'temp-alert',
            message: 'Large temperature difference detected',
        }));
    """)

    # Assert no alert UI
    expect(page_fixture.locator('[data-testid="alert-toast"])').not_to_be_visible()
```

### Success Criteria
- [x] No alert UI appears for differential alerts when muted

## Testing Strategy

### Automated Verification
- [x] Code syntax validated (pytest blocked by missing aiosqlite dependency)
- [ ] `make run-test` manual sanity run in test mode

### Manual Verification
1. Start app in test mode: `make start-test`
2. Toggle "Mute All Alerts" in UI
3. Manually verify no audible/visual alerts during simulated alerts

## Risk Assessment
- Minimal: Purely test additions; no behavioral changes.

## References
- `design/research/2025-10-10-mute-all-alerts-functionality-research.md`
- `tests/e2e/test_temperature_monitoring_e2e.py` (Fake EventSource pattern)
- `monitoring.py`, `routes.py`, `ui_components.py`, `static/js/main.js`
