"""
ABOUTME: E2E testing helper utilities for HTMX + SSE + Alerts
ABOUTME: Provides reliable waiting functions for Playwright tests
"""
import asyncio
from playwright.async_api import Page


# Global Fake EventSource script for intercepting and controlling SSE events in tests
global_FAKE_EVENTSOURCE_SCRIPT = """
(function(){
    console.log('[TEST] Global Fake EventSource init script is running!');
    class FakeEventSource {
        constructor(url) {
            this.url = url;
            this.onmessage = null;
            this.onerror = null;
            this.onopen = null;
            this._open = true;
            this.readyState = 1;  // OPEN state
            // Automatically call onopen if set
            setTimeout(() => {
                if (this.onopen) {
                    this.onopen({ type: 'open' });
                }
            }, 0);
        }

        _emit(eventType, data) {
            console.log('[TEST] Emitting SSE event:', eventType, data);

            // Wait for HTMX to be ready, then simulate HTMX SSE extension behavior
            const emitWhenReady = () => {
                if (typeof htmx === 'undefined') {
                    console.log('[TEST] HTMX not ready, retrying...');
                    setTimeout(emitWhenReady, 50);
                    return;
                }

                console.log('[TEST] HTMX ready, dispatching events');

                if (eventType === 'message') {
                    // For temperature updates, HTMX does an hx-swap on the element
                    const tempDisplay = document.querySelector('#temperature-display');
                    if (tempDisplay) {
                        console.log('[TEST] Swapping content in temperature-display');
                        // Simulate HTMX swap behavior
                        tempDisplay.innerHTML = data;
                    }
                } else if (eventType === 'ui-alert') {
                    // Dispatch on alert-receiver element for HTMX swap
                    const alertReceiver = document.querySelector('#alert-receiver');
                    if (alertReceiver) {
                        console.log('[TEST] Dispatching ui-alert event on alert-receiver');
                        alertReceiver.dispatchEvent(new CustomEvent('htmx:sseMessage', {
                            detail: { type: eventType, data: data },
                            bubbles: true,
                            cancelable: true
                        }));
                    } else {
                        console.error('[TEST] alert-receiver element not found!');
                    }
                }
            };

            emitWhenReady();

            // Also call onmessage for compatibility
            if (this.onmessage) {
                this.onmessage({
                    type: eventType,
                    data: data
                });
            }
        }

        close() {
            this._open = false;
            this.readyState = 2;  // CLOSED state
        }
    }

    // Expose fake for test control
    window.__fakeES = new FakeEventSource('test://sse');

    // Intercept EventSource constructor
    const RealES = window.EventSource;
    window.EventSource = function(url) {
        console.log('[TEST] EventSource constructor called with URL:', url);
        if (url.includes('/temperature-stream')) {
            console.log('[TEST] Intercepted EventSource, returning fake');
            return window.__fakeES;
        }
        console.log('[TEST] Creating real EventSource for:', url);
        return new RealES(url);
    };

    console.log('[TEST] Global Fake EventSource installed');
})();
"""


async def wait_for_htmx_ready(page: Page, timeout: int = 5000):
    """Wait for HTMX to initialize and settle"""
    # Wait for HTMX to be loaded
    await page.wait_for_function('() => window.htmx', timeout=timeout)

    # Wait for any pending HTMX operations to complete
    await page.wait_for_function("""
        () => {
            if (!window.htmx) return false;
            // Check for HTMX activity indicators
            const activeRequests = document.querySelectorAll('.htmx-request, .htmx-settling, .htmx-swapping, .htmx-added');
            return activeRequests.length === 0;
        }
    """, timeout=timeout)


async def wait_for_sse_connection(page: Page, timeout: int = 10000):
    """Wait for SSE EventSource connection to be established"""
    await page.wait_for_function("""
        () => {
            return window._sseDebug &&
                   window._sseDebug.eventSource &&
                   window._sseDebug.eventSource.readyState === 1;  // OPEN
        }
    """, timeout=timeout)


async def capture_next_dialog(page: Page):
    """Capture the next browser dialog that appears"""
    dialog_info = {}

    async def handler(dialog):
        dialog_info['type'] = dialog.type
        dialog_info['message'] = dialog.message
        await dialog.accept()

    page.once('dialog', handler)
    return dialog_info
