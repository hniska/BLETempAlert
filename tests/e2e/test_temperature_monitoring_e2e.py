"""
ABOUTME: Comprehensive E2E tests for HTMX, SSE, and Alerts behaviors.
ABOUTME: Validates sensor grid rendering, continuous updates, and alert surfacing.
"""
import pytest
from playwright.async_api import async_playwright
from .helpers import wait_for_htmx_ready, wait_for_sse_connection, capture_next_dialog


pytestmark = pytest.mark.e2e


@pytest.mark.skip(reason="Needs conversion to sync Playwright - async/await conflicts with pytest-asyncio")
@pytest.mark.playwright
class TestTemperatureMonitoringE2E:

    @pytest.mark.asyncio
    async def test_temperature_feed_displays_via_sse(self):
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            try:
                await page.goto('http://localhost:5001?test=1')
                await wait_for_htmx_ready(page)
                await wait_for_sse_connection(page)
                await page.wait_for_selector('[data-testid="sensor-grid"]', state='visible')
                content = await page.locator('[data-testid="sensor-grid"]').text_content()
                assert content is not None and content.strip() != ''
            finally:
                await browser.close()

    @pytest.mark.asyncio
    async def test_temperature_updates_continuously(self):
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            try:
                await page.goto('http://localhost:5001?test=1')
                await wait_for_htmx_ready(page)
                await wait_for_sse_connection(page)
                await page.wait_for_selector('[data-testid="sensor-grid"]')
                first = await page.locator('[data-testid="sensor-grid"]').text_content()
                await page.wait_for_timeout(1500)
                second = await page.locator('[data-testid="sensor-grid"]').text_content()
                assert second is not None and first != second
            finally:
                await browser.close()

    @pytest.mark.asyncio
    async def test_alert_shows_on_threshold_breach(self):
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            try:
                _ = await capture_next_dialog(page)
                await page.goto('http://localhost:5001?test=1&no_dialogs=1')
                await wait_for_htmx_ready(page)
                # In test mode we expect toast harness instead of blocking dialog
                await page.wait_for_selector('[data-testid="alert-toast"][data-visible="1"]', timeout=10000)
                toast_text = await page.locator('[data-testid="alert-toast"]').text_content()
                assert toast_text is not None and len(toast_text) > 0
            finally:
                await browser.close()

    @pytest.mark.asyncio
    async def test_htmx_requests_to_server(self):
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            try:
                requests_made = []
                page.on('request', lambda req: requests_made.append(req.url))
                await page.goto('http://localhost:5001?test=1')
                await wait_for_htmx_ready(page)
                assert any('/temperature-stream' in url for url in requests_made)
                assert any('localhost:5001' in url for url in requests_made)
            finally:
                await browser.close()


