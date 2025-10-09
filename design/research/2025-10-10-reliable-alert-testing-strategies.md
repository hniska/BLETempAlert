---
date: 2025-10-10
topic: "Reliable Alert Testing Strategies for E2E Tests"
status: research
type: research
related_to: "2025-10-09-fix-e2e-test-alert-timing.md"
---

# Reliable Alert Testing Strategies for E2E Tests

**Date**: 2025-10-10  
**Status**: Research Findings  
**Related**: Fix E2E Test Alert Timing Issues

## Problem Statement

The `test_alert_shows_on_threshold_breach` E2E test is flaky because:
1. **Unpredictable mock temperature** - Mock sensor generates random temperatures
2. **Timing-sensitive UI** - Alert toast appears for only 2 seconds then disappears
3. **Business logic constraints** - Alerts only trigger when temperature is within 2°C of target (approaching/target_reached), not when far exceeded
4. **Race conditions** - SSE stream starts immediately, alerts may trigger before test setup completes

## Research Sources

### Martin Fowler: "Eradicating Non-Determinism in Tests"
**Source**: https://martinfowler.com/articles/nonDeterminism.html

**Key Findings**:
- Non-deterministic tests are "useless" and "virulent infection" that ruins entire test suites
- **Quarantine Strategy**: Move flaky tests to separate suite immediately
- **Never use bare sleeps**: Use callbacks or polling instead (we already fixed this with `wait_for_htmx_settle()`)
- **Test Doubles**: Replace unpredictable dependencies with controlled versions
- **Asynchronous Testing**: "Never use bare sleeps to wait for asynchronous responses: use a callback or polling"

**Quote**: 
> "automated tests are useless if they are non-deterministic. So any advantage you gain by talking to the real system is overwhelmed by the need to stamp out non-determinism"

### General E2E Testing Best Practices
**Sources**: Telerik, Dev-Tester, Codecov, HackerNoon

**Key Strategies**:
1. **Intelligent Waiting** - Replace static waits with dynamic waits responding to actual state
2. **Reliable Selectors** - Use test-ID-based locators (we already use `data-testid="alert-toast"`)
3. **Test Isolation** - Ensure tests don't affect each other
4. **Test Data Control** - Create and manage deterministic test data
5. **Layered Testing** - Unit tests for logic, integration tests for connections, E2E for workflows

## Solution Options Analysis

### Current Approach (Flaky)
```python
# Tests at VISUAL layer - waits for toast to be visible
page.wait_for_selector('[data-testid="alert-toast"][data-visible="1"]', timeout=10000)
```

**Problems**:
- Toast auto-hides after 2 seconds (see `static/js/main.js:48-51`)
- Mock temperature is unpredictable
- Test might wait while toast has already appeared and disappeared
- Temperature might not be in the 2°C "approaching" window

**Success Rate**: ~33% (1 pass, 2 fails in testing)

---

### Option 1: Event-Driven Testing (RECOMMENDED)
**Test Level**: E2E with Playwright  
**What It Tests**: Alert function is called (captures event, not visual)

```python
def test_alert_shows_on_threshold_breach(self, page, test_server):
    """Test that alerts are triggered when temperature breaches threshold"""
    
    # Setup: Capture alert events at JavaScript level
    page.evaluate('''() => {
        window._test_alerts = [];
        
        // Intercept playAlert before toast is created
        document.addEventListener('DOMContentLoaded', () => {
            const originalPlayAlert = window.playAlert;
            window.playAlert = function(audioId, message) {
                window._test_alerts.push({audioId, message, timestamp: Date.now()});
                // Still call original to keep normal behavior
                if (originalPlayAlert) {
                    return originalPlayAlert.call(this, audioId, message);
                }
            };
        });
    }''')
    
    page.goto(f'{test_server}?test=1&no_dialogs=1')
    # ... scan, connect, set target, enable notifications, start monitoring ...
    
    # Wait for alert EVENT (not visual toast)
    page.wait_for_function(
        '() => window._test_alerts && window._test_alerts.length > 0',
        timeout=10000
    )
    
    # Verify alert data
    alerts = page.evaluate('() => window._test_alerts')
    assert len(alerts) > 0, "No alerts were triggered"
    assert alerts[0]['message'], "Alert message is empty"
    assert alerts[0]['audioId'] in ['temp-alert', 'temp-warning']
```

**Advantages**:
- ✅ Event captured permanently (not affected by 2-second timeout)
- ✅ Still tests full E2E flow (SSE → Browser JS → Alert trigger)
- ✅ More reliable - tests functionality not presentation
- ✅ Uses Playwright's built-in event system
- ✅ Keeps normal behavior (toast still renders for manual verification)

**Disadvantages**:
- ⚠️ Still depends on unpredictable mock temperature
- ⚠️ Doesn't test visual toast rendering

**Recommended Pairing**: Combine with Option 5 (Temperature Control)

---

### Option 2: Seeded Mock Temperature
**Test Level**: E2E with deterministic data

```python
# Inject deterministic temperature sequence via JavaScript
page.evaluate('''() => {
    window.TEST_TEMP_SEQUENCE = [19.0, 19.5, 20.0, 20.5, 21.0, 21.5, 22.0];
    window.TEST_TEMP_INDEX = 0;
}''')
```

**Implementation Required**:
- Modify mock sensor in `asyncpascodevice.py` to check for `window.TEST_TEMP_SEQUENCE`
- Use sequence values if present, otherwise random

**Advantages**:
- ✅ Completely deterministic temperature progression
- ✅ Can test specific scenarios (rapid rise, slow approach, etc.)
- ✅ Makes timing predictable

**Disadvantages**:
- ⚠️ Requires modifying production mock code with test hooks
- ⚠️ Adds complexity to mock sensor
- ⚠️ Still has visual toast timing issue

---

### Option 3: Layered Testing Strategy
**Test Level**: Unit + Integration + E2E

**A. Unit Test** - Test business logic directly
```python
# tests/unit/test_alert_logic.py
async def test_alert_triggers_when_approaching_target():
    """Test that alert is set when temperature approaches target"""
    state.ui_alert = None
    
    # Test monitoring.py::handle_sensor_notifications() directly
    approaching_alerted, target_alerted = await handle_sensor_notifications(
        sensor_id="main",
        temperature=21.5,  # Within 2°C of target
        target_temp=22.0,
        approaching_alerted=False,
        target_alerted=False
    )
    
    assert state.ui_alert is not None
    assert state.ui_alert['audioId'] == 'temp-warning'
    assert 'Approaching' in state.ui_alert['message']
    assert approaching_alerted == True
```

**B. Integration Test** - Test SSE → Browser connection
```python
# tests/e2e/test_alert_integration.py
def test_alert_sse_event_reaches_browser(self, page, test_server):
    """Test that SSE alert events are received by browser"""
    # Use Option 1 approach (event interception)
    # Manually inject alert via SSE or direct state manipulation
```

**C. Visual Smoke Test** - Optional, marked as flaky
```python
# tests/e2e/test_alert_visual_smoke.py
@pytest.mark.flaky(reruns=2)
@pytest.mark.slow
def test_alert_toast_appears_visually(self, page, test_server):
    """Visual smoke test - toast actually renders"""
    # Current implementation
```

**Advantages**:
- ✅ Each layer tests specific concern
- ✅ Fast unit tests catch logic bugs
- ✅ Integration tests verify plumbing
- ✅ Visual tests optional for regression checking
- ✅ Follows testing best practices (test pyramid)

**Disadvantages**:
- ⚠️ More tests to maintain
- ⚠️ Doesn't solve the E2E test problem directly

---

### Option 4: Retry with Exponential Backoff
**Test Level**: E2E with mitigation

```python
@pytest.mark.flaky(reruns=3, reruns_delay=2)  # pytest-rerunfailures plugin
def test_alert_shows_on_threshold_breach(self, page, test_server):
    # Current implementation
```

**Configuration** (`pytest.ini`):
```ini
[pytest]
markers =
    flaky: mark test as flaky (may require retries)
```

**Advantages**:
- ✅ Simple to implement (add decorator)
- ✅ Keeps test in main suite
- ✅ Eventually catches real failures after retries

**Disadvantages**:
- ❌ Doesn't fix underlying problem
- ❌ Slows down CI (retries take time)
- ❌ Martin Fowler explicitly warns against this approach
- ❌ "Infection" spreads to other tests

**Recommendation**: Use only as temporary measure while implementing proper fix

---

### Option 5: Explicit Temperature Control via Test API (RECOMMENDED)
**Test Level**: E2E with controlled data

Add test-only endpoint to control mock temperature:

```python
# In routes.py (test mode only)
if test_mode_active:
    @rt("/test/set-temperature")
    async def post(temp: float):
        """Test-only endpoint to control mock temperature"""
        async with state.lock:
            if state.temp_sensor and hasattr(state.temp_sensor, 'set_test_temperature'):
                state.temp_sensor.set_test_temperature(temp)
        return {"status": "ok", "temperature": temp}
```

**Mock Sensor Implementation**:
```python
# In asyncpascodevice.py
class MockPascoSensor:
    def __init__(self):
        self._test_temperature = None
    
    def set_test_temperature(self, temp: float):
        """Test-only: Set specific temperature value"""
        self._test_temperature = temp
    
    async def async_read_data(self, measurement_type: str) -> float:
        if self._test_temperature is not None:
            # Use controlled test value
            temp = self._test_temperature
            self._test_temperature = None  # Reset after read
            return temp
        # Normal random behavior
        return 20 + (time.time() % 5) / 5
```

**Test Implementation**:
```python
def test_alert_shows_on_threshold_breach(self, page, test_server):
    page.goto(f'{test_server}?test=1&no_dialogs=1')
    # ... scan, connect ...
    
    # Set target temperature
    page.fill('input[name="target_temp"]', '21')
    page.click('button:has-text("Set Target")')
    wait_for_htmx_settle(page)
    
    # Enable notifications
    page.check('input[name="notifications_enabled"]')
    wait_for_htmx_settle(page)
    
    # Force temperature to specific value BEFORE monitoring starts
    import requests
    requests.post(f'{test_server}/test/set-temperature', json={"temp": 21.8})
    
    # Start monitoring - will immediately read 21.8°C
    page.click('button:has-text("Start Monitoring")')
    wait_for_htmx_settle(page)
    
    # Alert should trigger immediately (21.8°C is within 2°C approaching range)
    page.wait_for_selector('[data-testid="alert-toast"][data-visible="1"]', timeout=5000)
```

**Advantages**:
- ✅ **Deterministic** - Temperature is exactly controlled
- ✅ **Fast** - Alert triggers immediately
- ✅ **Isolated** - Test-only code path
- ✅ **Flexible** - Can test any temperature scenario
- ✅ **Clean** - No pollution of production code

**Disadvantages**:
- ⚠️ Requires test-only endpoint (security consideration)
- ⚠️ Adds test infrastructure

---

## Advanced Playwright Techniques (SUPERIOR APPROACHES)

### Technique A: Clock Control for Toast Timing (RECOMMENDED)

**Problem Solved**: Toast appears for 2 seconds then disappears - no more racing the timer

Playwright's Clock API lets you **control time** in the browser:

```python
def test_alert_toast_appears_and_hides(self, page, test_server):
    """Test toast visibility and auto-hide using controlled time"""
    page.goto(f'{test_server}?test=1&no_dialogs=1')
    
    # Install clock control BEFORE actions
    page.clock.install()
    
    # ... scan, connect, set target, enable notifications, start monitoring ...
    
    # Assert toast appears
    expect(page.locator('[data-testid="alert-toast"]')).to_be_visible()
    
    # Fast-forward 2 seconds (toast auto-hide timeout)
    page.clock.fast_forward(2000)
    
    # Assert toast is now hidden
    expect(page.locator('[data-testid="alert-toast"]')).to_be_hidden()
```

**Why This Is Better**:
- ✅ **Deterministic** - No race conditions with real timers
- ✅ **Fast** - No actual waiting
- ✅ **Tests real behavior** - Validates auto-hide works correctly
- ✅ **Built-in Playwright feature** - No custom code needed

**Reference**: https://playwright.dev/python/docs/clock

---

### Technique B: Fake EventSource for Deterministic SSE (RECOMMENDED)

**Problem Solved**: Unpredictable mock temperature - inject exact SSE events

Replace `EventSource` with a test-controlled fake:

```python
def test_alert_with_controlled_temperature(self, page, test_server):
    """Test alert with exact temperature via fake EventSource"""
    
    # Install fake EventSource BEFORE page loads
    page.add_init_script("""
        (function(){
            class FakeEventSource {
                constructor(url) {
                    this.url = url;
                    this.onmessage = null;
                    this.onerror = null;
                    this._open = true;
                }
                _emit(event, data) {
                    if (this.onmessage) {
                        this.onmessage({ 
                            type: event,
                            data: data 
                        });
                    }
                }
                close() { this._open = false; }
            }
            
            // Expose fake for test control
            window.__fakeES = new FakeEventSource('test://sse');
            
            // Intercept EventSource constructor
            const RealES = window.EventSource;
            window.EventSource = function(url) {
                if (url.includes('/temperature-stream')) {
                    return window.__fakeES;
                }
                return new RealES(url);
            };
        })();
    """)
    
    page.goto(f'{test_server}?test=1&no_dialogs=1')
    
    # ... scan, connect, set target (21°C), enable notifications, start monitoring ...
    
    # Inject exact temperature that will trigger alert
    # Format matches what server sends: HTML content with temp display
    page.evaluate("""
        window.__fakeES._emit('message', `
            <article id="temperature-display">
                <div>Current Temperature: 21.8°C</div>
                <div>Target: 21.0°C</div>
            </article>
        `);
    """)
    
    # Also inject the ui-alert event
    page.evaluate("""
        window.__fakeES._emit('ui-alert', JSON.stringify({
            audioId: 'temp-warning',
            message: 'Approaching target temperature! Current: 21.8°C'
        }));
    """)
    
    # Toast should appear immediately
    expect(page.locator('[data-testid="alert-toast"]')).to_be_visible(timeout=1000)
```

**Why This Is Better**:
- ✅ **Fully deterministic** - Exact control over SSE events
- ✅ **No backend changes** - Pure browser-side solution
- ✅ **Tests real flow** - SSE → JS → Alert still executed
- ✅ **One process** - No need for test API endpoints
- ✅ **Fast** - No waiting for mock sensor

**Reference**: https://developer.mozilla.org/en-US/docs/Web/API/EventSource

---

### Technique C: HTMX Lifecycle Events (IMPROVEMENT)

**Problem**: Generic "settle" helpers are imprecise

**Better Approach**: Wait on HTMX's own lifecycle events:

```python
def wait_for_htmx_after_settle(page, timeout_ms: int = 5000):
    """Wait for HTMX afterSettle event - more precise than checking classes"""
    page.evaluate("""
        () => {
            if (!window.__htmxSettleCount) {
                window.__htmxSettleCount = 0;
                document.body.addEventListener('htmx:afterSettle', () => {
                    window.__htmxSettleCount++;
                });
            }
        }
    """)
    
    # Get current count
    count_before = page.evaluate('() => window.__htmxSettleCount || 0')
    
    # Wait for count to increment
    page.wait_for_function(
        f'() => (window.__htmxSettleCount || 0) > {count_before}',
        timeout=timeout_ms
    )
```

**Usage**:
```python
page.click('button:has-text("Set Target")')
wait_for_htmx_after_settle(page)  # Waits for actual HTMX completion
```

**Why This Is Better**:
- ✅ **Uses HTMX's own events** - More accurate than checking CSS classes
- ✅ **Deterministic** - Waits for actual completion, not heuristics
- ✅ **Cleaner** - Single source of truth

**Reference**: https://htmx.org/events/#htmx:afterSettle

---

### Technique D: Playwright's Web-First Assertions

**Already Using**: We use `page.wait_for_selector()` 
**Better**: Use Playwright's auto-retrying `expect()` assertions:

```python
# OLD (manual waiting)
page.wait_for_selector('[data-testid="alert-toast"][data-visible="1"]', timeout=10000)
toast_text = page.locator('[data-testid="alert-toast"]').text_content()
assert toast_text is not None

# NEW (auto-retrying assertions)
toast = page.locator('[data-testid="alert-toast"]')
expect(toast).to_be_visible(timeout=10000)
expect(toast).to_have_attribute('data-visible', '1')
expect(toast).to_contain_text('')  # Not empty
```

**Why This Is Better**:
- ✅ **Auto-retrying** - Built-in polling until condition met
- ✅ **Better error messages** - Shows what was expected vs actual
- ✅ **More readable** - Intent is clearer

**Reference**: https://playwright.dev/python/docs/test-assertions

---

### Technique E: Test Hooks via expose_function (CLEANER)

**Alternative to monkey-patching `playAlert`**:

```python
def test_alert_with_exposed_hook(self, page, test_server):
    """Test alert using clean callback hook"""
    
    # Expose Python function to browser
    alerts_received = []
    
    def capture_alert(alert_data):
        alerts_received.append(alert_data)
    
    page.expose_function('_test_capture_alert', capture_alert)
    
    # Hook into playAlert cleanly
    page.add_init_script("""
        window._original_playAlert = window.playAlert;
        window.playAlert = function(audioId, message) {
            // Call back to Python test
            window._test_capture_alert({audioId, message});
            // Continue normal behavior
            return window._original_playAlert?.call(this, audioId, message);
        };
    """)
    
    page.goto(f'{test_server}?test=1&no_dialogs=1')
    # ... trigger alert ...
    
    # Wait for Python callback
    page.wait_for_timeout(100)  # Small buffer for callback
    assert len(alerts_received) > 0
    assert alerts_received[0]['audioId'] in ['temp-alert', 'temp-warning']
```

**Why This Is Better**:
- ✅ **Type-safe** - Data flows through Python function
- ✅ **Cleaner** - No string evaluation needed
- ✅ **Debuggable** - Can set breakpoints in Python callback

**Reference**: https://playwright.dev/python/docs/api/class-page#page-expose-function

---

### Technique F: Quarantine Visual Tests (BEST PRACTICE)

**Keep ONE visual smoke test**, but isolate it:

```python
# tests/e2e/test_alert_visual_smoke.py
import pytest

@pytest.mark.visual_smoke
@pytest.mark.flaky(reruns=2, reruns_delay=1)
@pytest.mark.slow
class TestAlertVisualSmoke:
    """Visual smoke tests - run nightly, not in main CI"""
    
    def test_alert_toast_renders_visually(self, page, test_server):
        """Smoke test: Alert toast actually renders on screen"""
        # Current visual test with Clock control
        page.clock.install()
        # ... trigger alert ...
        expect(page.locator('[data-testid="alert-toast"]')).to_be_visible()
```

**pytest.ini configuration**:
```ini
[pytest]
markers =
    visual_smoke: Visual smoke tests (may be flaky, run periodically)
    flaky: Tests that may fail intermittently
    slow: Slow-running tests
```

**Run separately**:
```bash
# Main CI: Skip visual smoke tests
pytest -m "not visual_smoke"

# Nightly: Run everything including visual
pytest
```

**Why This Is Better**:
- ✅ **Follows Fowler's guidance** - Quarantine non-deterministic tests
- ✅ **Doesn't block CI** - Main tests remain fast and reliable
- ✅ **Still has coverage** - Catches visual regressions periodically

---

## Recommended Implementation

### Immediate Fix: **Technique A (Clock Control) + Technique B (Fake EventSource)**

**Implementation Steps**:

1. **Add Fake EventSource** to inject deterministic temperature events
2. **Add Clock Control** to test toast appearance and auto-hide
3. **Upgrade to `expect()` assertions** (Technique D)
4. **Improve HTMX waits** with lifecycle events (Technique C)

**Example Combined Test**:

```python
from playwright.sync_api import expect

def test_alert_shows_on_threshold_breach(self, page, test_server):
    """Test alert with controlled time and temperature"""
    
    # 1. Install fake EventSource for deterministic SSE
    page.add_init_script("""
        (function(){
            class FakeEventSource {
                constructor(url) {
                    this.url = url;
                    this.onmessage = null;
                    this._open = true;
                }
                _emit(event, data) {
                    if (this.onmessage) {
                        this.onmessage({ type: event, data: data });
                    }
                }
                close() { this._open = false; }
            }
            
            window.__fakeES = new FakeEventSource('test://sse');
            const RealES = window.EventSource;
            window.EventSource = function(url) {
                if (url.includes('/temperature-stream')) {
                    return window.__fakeES;
                }
                return new RealES(url);
            };
        })();
    """)
    
    # 2. Install clock control for toast timing
    page.clock.install()
    
    page.goto(f'{test_server}?test=1&no_dialogs=1')
    
    # 3. Setup: Scan and connect
    page.click('button:has-text("Scan for Devices")')
    wait_for_htmx_settle(page)
    
    page.click('button:has-text("Connect")')
    wait_for_htmx_settle(page)
    
    # 4. Set target temperature (21°C)
    page.fill('input[name="target_temp"]', '21.0')
    page.click('button:has-text("Set Target")')
    wait_for_htmx_settle(page)
    
    # 5. Enable notifications
    page.check('input[name="notifications_enabled"]')
    wait_for_htmx_settle(page)
    
    # 6. Start monitoring
    page.click('button:has-text("Start Monitoring")')
    wait_for_htmx_settle(page)
    
    # 7. Inject SSE event with temperature in alert range (21.8°C)
    page.evaluate("""
        window.__fakeES._emit('message', `
            <article id="temperature-display">
                <div>Current Temperature: 21.8°C</div>
                <div>Target: 21.0°C</div>
            </article>
        `);
    """)
    
    # Small delay for HTMX to process SSE swap
    page.clock.run_for(100)
    
    # 8. Inject ui-alert SSE event
    page.evaluate("""
        window.__fakeES._emit('ui-alert', JSON.stringify({
            audioId: 'temp-warning',
            message: 'Approaching target temperature! Current: 21.8°C'
        }));
    """)
    
    # 9. Assert toast appears (with auto-retrying expect)
    toast = page.locator('[data-testid="alert-toast"]')
    expect(toast).to_be_visible(timeout=2000)
    expect(toast).to_have_attribute('data-visible', '1')
    expect(toast).to_contain_text('Approaching target')
    
    # 10. Fast-forward 2 seconds and verify auto-hide
    page.clock.fast_forward(2000)
    expect(toast).to_be_hidden()
```

**Why This Is Better**:
- ✅ **100% Deterministic** - No real temperature/timing dependencies
- ✅ **Fast** - No waiting for mock sensor, controlled time
- ✅ **Tests Real Path** - SSE → HTMX → JS → Alert → Toast all exercised
- ✅ **No Production Changes** - Pure test-side solution
- ✅ **Tests Auto-Hide** - Clock control proves timeout logic works

---

### Next Step: **Technique C (HTMX Lifecycle Events)**

Upgrade `wait_for_htmx_settle()` to use actual HTMX events (optional improvement).

---

### Later: **Technique F (Quarantine Visual Test)**

Move current flaky test to separate smoke test suite that runs nightly.

---

## Summary: Playwright-First Approach

### Best Combination (Recommended Roadmap)

**Now** (Phase 1):
- ✅ **Fake EventSource** (Technique B) - Deterministic SSE events
- ✅ **Clock Control** (Technique A) - Test toast timing without races
- ✅ **expect() Assertions** (Technique D) - Auto-retrying, better errors

**Soon** (Phase 2 - Optional):
- 🔄 **HTMX Lifecycle Events** (Technique C) - More accurate settle waits
- 🔄 **expose_function()** (Technique E) - Clean alert capture hook

**Always**:
- 🔄 **Quarantine Visual Tests** (Technique F) - Smoke tests run nightly only

### Why This Beats the Original Options

| Approach | Deterministic | Fast | No Backend | Tests Real Flow | Playwright Native |
|----------|--------------|------|------------|-----------------|-------------------|
| **Option 1** (Event hooks) | ✅ | ✅ | ✅ | ⚠️ Partial | ❌ |
| **Option 2** (Mock temps) | ⚠️ Fragile | ❌ | ✅ | ✅ | ❌ |
| **Option 3** (Split tests) | ⚠️ Partial | ✅ | ✅ | ⚠️ Partial | ❌ |
| **Option 4** (Retries) | ❌ | ❌ | ✅ | ✅ | ❌ |
| **Option 5** (Test API) | ✅ | ✅ | ❌ | ✅ | ❌ |
| **Playwright Combo** | ✅ | ✅ | ✅ | ✅ | ✅ |

### Key Takeaways

1. **Playwright has tools for exactly this problem** - Clock API, init scripts, fake APIs
2. **Control time and events, not state** - Fake EventSource + Clock beats sleeps and retries
3. **Keep one visual smoke test** - Quarantine it so it doesn't block CI
4. **Use Playwright's web-first assertions** - `expect()` everywhere
5. **HTMX events are first-class** - Wait on `htmx:afterSettle`, not CSS classes

### Implementation Effort

- **Fake EventSource**: ~30 lines of JS boilerplate (reusable)
- **Clock Control**: 2 lines per test (`page.clock.install()`, `page.clock.fast_forward()`)
- **expect() Upgrade**: Search/replace `wait_for_selector` → `expect().to_be_visible()`
- **Total Time**: ~1-2 hours for full rewrite with all techniques

### References

- [Playwright Clock API](https://playwright.dev/python/docs/clock)
- [Playwright Mock APIs](https://playwright.dev/python/docs/mock)
- [Playwright Web Assertions](https://playwright.dev/python/docs/test-assertions)
- [EventSource API](https://developer.mozilla.org/en-US/docs/Web/API/EventSource)
- [HTMX Events](https://htmx.org/events/)
- [Martin Fowler: Eradicating Non-Determinism](https://martinfowler.com/articles/nonDeterminism.html)

---

## Original Research (For Reference)

These were the initial options researched. The Playwright-first approach above is superior.

### Original Option 1: Event-Driven Waiting (Foundation)

Split concerns across test types:
- **Unit tests** - `handle_sensor_notifications()` logic with specific temperatures
- **Integration tests** - SSE → Browser event flow (Option 1 approach)
- **E2E tests** - Full user workflow with controlled data (Option 5)
- **Visual smoke tests** - Optional, marked flaky, run periodically

## Implementation Order

1. ✅ **Phase 1**: Add `wait_for_htmx_settle()` helper (COMPLETED)
2. ✅ **Phase 2**: Replace fixed delays with HTMX settle waits (COMPLETED)
3. 🔄 **Phase 3**: Implement Option 1 (Event-Driven Testing) - **RECOMMENDED NEXT**
4. 📋 **Phase 4**: Add Option 5 (Test API for temperature control)
5. 📋 **Phase 5**: Create layered test strategy (Option 3)

## Success Metrics

**Current State**: ~33% pass rate (1/3 runs)
**Target After Option 1**: >80% pass rate
**Target After Option 5**: >95% pass rate
**Long-term Goal**: 100% deterministic tests

## References

- Martin Fowler: "Eradicating Non-Determinism in Tests" - https://martinfowler.com/articles/nonDeterminism.html
- Playwright Documentation: https://playwright.dev/python/docs/evaluating
- Test Pyramid Pattern: https://martinfowler.com/bliki/TestPyramid.html
- Original issue: `design/plans/2025-10-09-fix-e2e-test-alert-timing.md`
- Original analysis: `design/research/2025-10-09-e2e-test-failures-analysis.md`

## Decision

**Recommendation**: Implement **Option 1 (Event-Driven Testing)** immediately as it:
- Solves the toast timing problem
- Maintains E2E test coverage
- Requires minimal changes
- Tests the right abstraction level
- Aligns with industry best practices

Follow up with **Option 5 (Temperature Control)** for complete determinism.


