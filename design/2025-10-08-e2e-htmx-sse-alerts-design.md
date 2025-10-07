# E2E Testing for HTMX + SSE + Browser Alerts

## Current Context
- Unified FastHTML app serves the main UI via `unified_routes.py` with inline JS that establishes an `EventSource` to `/temperature-stream` and sets up HTMX-driven refresh triggers.
- SSE endpoint `/temperature-stream` streams pre-rendered HTML for the dashboard sensor grid, updating every 2 seconds (production) via `unified_routes.py`.
- Browser alert logic lives in `static/js/main.js` (`playAlert`) and is triggered by SSE/HTMX flows in the UI.
- Test mode infrastructure exists (`--test-mode` in `main.py` → `device_utils.initialize_device_class(test_mode)`) using `MockPASCODevice` where available.
- E2E tests exist (`tests/e2e/test_dual_sensor_workflow.py`) using Playwright, with a Make target `test-e2e` and `pytest.ini` markers.

## Requirements

### Functional Requirements
- Add robust E2E tests that validate: SSE-driven temperature display, continuous updates, alert triggering, and threshold configuration.
- Provide stable selectors (`data-testid`) for key interactive elements to reduce flakiness.
- Enable deterministic test behavior (faster SSE cadence; controlled dialogs) while preserving production behavior.
- Capture failure artifacts (trace/screenshot/video) only on test failure.
- Integrate with existing Make targets and pytest configuration.

### Non-Functional Requirements
- Low flakiness under CI; predictable timing.
- Maintainability: small, focused changes aligned with existing patterns.
- No regressions in production; test-mode behavior must be opt-in.

## Design Decisions

### 1. Use Playwright for E2E coverage
We will lean on Playwright (already partially integrated) for browser-level E2E coverage due to its reliability and ecosystem.

### 2. Add stable selectors via `data-testid`
Introduce `data-testid` attributes in DOM locations used by tests to avoid brittle selectors.

### 3. Test-mode only UI hooks
Expose a lightweight `window.TEST` object and enhance the existing `window._sseDebug` to aid test synchronization. In test mode, provide a non-blocking toast harness for alerts.

### 4. Deterministic timing in test mode
Keep production timing intact; in test mode, allow faster SSE cadence for quick, predictable assertions.

### Trade-offs considered
- Alternative toasts vs. real dialogs in tests: toasts avoid modal-blocking issues and flakiness, but we preserve real dialogs for production and allow toggling via query flags in test mode.
- HTMX SSE extension: we keep the current vanilla `EventSource` to minimize scope and risk.

## Technical Design

### 1. Core Components
```python
# tests/e2e/helpers.py (new)
"""E2E testing helper utilities for HTMX + SSE + Alerts"""
import asyncio
from playwright.async_api import Page

async def wait_for_htmx_ready(page: Page, timeout: int = 5000):
    await page.wait_for_function('() => window.htmx', timeout=timeout)
    await page.wait_for_function(
        """
        () => {
            if (!window.htmx) return false;
            const active = document.querySelectorAll('.htmx-request, .htmx-settling, .htmx-swapping, .htmx-added');
            return active.length === 0;
        }
        """,
        timeout=timeout,
    )

async def wait_for_sse_connection(page: Page, timeout: int = 10000):
    await page.wait_for_function(
        """
        () => window._sseDebug &&
              window._sseDebug.eventSource &&
              window._sseDebug.eventSource.readyState === 1
        """,
        timeout=timeout,
    )

async def capture_next_dialog(page: Page):
    dialog_info = {}
    async def handler(dialog):
        dialog_info['type'] = dialog.type
        dialog_info['message'] = dialog.message
        await dialog.accept()
    page.once('dialog', handler)
    return dialog_info
```

### 2. UI Integration Points
- `unified_routes.py`:
  - Add `data-testid` attributes for key containers (e.g., `sensor-grid`, settings lists, buttons) where needed.
  - Extend the inline script’s `_sseDebug` object to include `testMode` and simple test helpers.
  - Support optional query params `?test=1&no_dialogs=1` to expose `window.TEST = { enabled, noBlockingDialogs }` in the page when test mode is active.
- `static/js/main.js`:
  - In `playAlert`, when `window.TEST?.noBlockingDialogs` is true, show a non-blocking toast (`data-testid="alert-toast"`) instead of a modal dialog. Production behavior remains unchanged when test flags are not set.

### 3. Deterministic Timing
- Keep production SSE interval as-is.
- Permit faster SSE updates limited in test mode (determinism) without altering production timing.

### 4. Tooling and Config
- `requirements.txt`: include `pytest-playwright` and `playwright` for local/CI runs.
- `Makefile`: add `playwright-install`, `test-fast`, `test-full`, and enhance `test-e2e` to start the app, run tests, and stop the app cleanly.
- `pytest.ini`: add Playwright failure artifact settings (retain on failure) without changing existing markers.
- `.gitignore`: ignore Playwright artifacts (`test-results/`, `playwright-report/`, cache).
- `tests/README.md`: document how to run and debug E2E.

## Implementation Plan

- [ ] Phase 1: Foundation Setup
  - [ ] Add Playwright deps to `requirements.txt`
  - [ ] Enhance test mode determinism (keep production timing; allow faster cadence for tests)
  - [ ] Add `data-testid` attributes and expose `_sseDebug.testMode`
- [ ] Phase 2: Testing Utilities
  - [ ] Add `tests/e2e/helpers.py`
  - [ ] Add toast harness in `static/js/main.js` gated by `window.TEST.noBlockingDialogs`
  - [ ] Support `?test=1&no_dialogs=1` in `unified_routes.py` to inject `window.TEST`
- [ ] Phase 3: Core E2E Tests
  - [ ] Add `tests/e2e/test_temperature_monitoring_e2e.py`
  - [ ] Add `tests/unit/test_sse_contract.py`
  - [ ] Enhance `tests/e2e/test_dual_sensor_workflow.py` to use stable selectors and readiness helpers
- [ ] Phase 4: Integration & CI
  - [ ] Makefile targets for Playwright install and grouped test runs
  - [ ] `pytest.ini` addopts for failure artifacts
  - [ ] `tests/README.md` updates; `.gitignore` artifacts

## Testing Strategy

### Unit Tests
- SSE contract test to validate `/temperature-stream` format and content.
- Helper utilities sanity checks where feasible.

### Integration/E2E Tests
- Browser-level flows: temperature display via SSE, updates over time, alert triggering with toast in test mode, and HTMX request patterns.
- Deterministic runs using `?test=1` and non-blocking alerts via `?no_dialogs=1`.

### TDD Process
1. Write failing E2E/unit tests (helpers, contract, core flows).
2. Run to confirm failures.
3. Implement minimal changes to pass.
4. Refactor while keeping tests green.

## Observability
- Retain existing verbose console logs in the inline SSE script for debugging.
- Keep failure artifacts only on failures to aid diagnosis.

## Dependencies
- Runtime: unchanged for production.
- Dev/Test: `pytest-playwright`, `playwright`.

## Security Considerations
- `window.TEST` only set when test flags are present; no secrets exposed.
- SSE and HTMX endpoints unchanged functionally for production.

## Rollout Strategy
1. Implement incrementally per phases.
2. Verify locally with `make start-test` + Playwright runs.
3. Document in `tests/README.md`.

## References
- Plan: `design/plans/2025-10-08-e2e-testing-htmx-sse-alerts-implementation.md`
- Research: `design/research/2025-10-07-e2e-testing-htmx-sse-alerts.md`
- Current E2E: `tests/e2e/test_dual_sensor_workflow.py`
- SSE: `unified_routes.py`
- Alerts: `static/js/main.js`
- Test mode: `device_utils.py`

