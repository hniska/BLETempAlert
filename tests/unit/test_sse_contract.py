"""
ABOUTME: Unit-level contract test for SSE endpoint formatting and headers.
ABOUTME: Streams a small chunk to validate SSE content-type and structure.
"""
import pytest
import httpx


@pytest.mark.asyncio
async def test_temperature_stream_contract():
    url = 'http://localhost:5001/temperature-stream?test=1'
    timeout = httpx.Timeout(10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream('GET', url, headers={'Accept': 'text/event-stream'}) as response:
            assert response.status_code == 200
            assert response.headers['content-type'].startswith('text/event-stream')

            # Read some bytes to ensure SSE framing appears
            content = b''
            async for chunk in response.aiter_bytes():
                content += chunk
                if b'data:' in content and len(content) > 100:
                    break

            text = content.decode('utf-8', errors='ignore')
            assert 'data:' in text
            assert 'event:' in text or 'id:' in text or 'retry:' in text
