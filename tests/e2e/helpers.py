"""
ABOUTME: E2E testing helper utilities for HTMX + SSE + Alerts
ABOUTME: Provides reliable waiting functions for Playwright tests
"""
import asyncio
from playwright.async_api import Page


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
