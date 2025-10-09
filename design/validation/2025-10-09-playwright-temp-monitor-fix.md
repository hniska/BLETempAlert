# Title: Ensure Playwright Temperature E2E Tests Use Single-Sensor UI in Test Mode

## Context
- Observed Playwright failures in `tests/e2e/test_temperature_monitoring_e2e.py` when the app rendered the dual-sensor interface under `/?test=1`.
- Dual-sensor UI suppresses the `#temperature-display` element expected by the tests and breaks the Scan → Connect → Start flow.
- Root cause: prior runs toggled dual-sensor mode on, and the state persisted across requests—even when the test query param was present.

## Change
- Updated `routes.get` to detect `test=1` (or global test mode) and forcibly reset the state to single-sensor mode.
- Reset dual monitoring flags and manager references in that branch to align SSE output and control wiring with test assumptions.

## Result
- Visiting `/?test=1` now consistently renders the single-sensor UI, exposing `#temperature-display` for immediate SSE updates.
- Manual checks confirm the Scan/Connect/Start workflow produces streaming temperature data and toast alerts as expected.
- Playwright temperature monitoring tests should now pass once re-run against this server snapshot.
