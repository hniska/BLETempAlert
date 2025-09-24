#!/usr/bin/env python3
"""Test SSE connection to verify the endpoint works."""
import requests
import time

def test_sse_endpoint(port=8000):
    """Test if the SSE endpoint is accessible."""
    url = f"http://localhost:{port}/temperature-stream"
    
    print(f"Testing SSE connection to {url}")
    
    try:
        # Test basic HTTP connection first
        response = requests.get(url, stream=True, timeout=5)
        print(f"✅ Connection successful! Status: {response.status_code}")
        print(f"✅ Content-Type: {response.headers.get('content-type')}")
        
        # Read a few SSE events
        print("\n📡 Reading SSE events:")
        for i, line in enumerate(response.iter_lines(decode_unicode=True)):
            if line:
                print(f"   {line}")
            if i > 10:  # Just read first few events
                break
                
    except requests.exceptions.ConnectionError:
        print(f"❌ Connection refused to {url}")
        print("   Make sure your server is running on the correct port")
        return False
    except requests.exceptions.Timeout:
        print(f"❌ Connection timeout to {url}")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False
    
    return True

def test_multiple_endpoints():
    """Test different possible SSE endpoints."""
    endpoints = [
        ("8000", "/temperature-stream"),
        ("8000", "/unified-temperature-stream"), 
        ("8001", "/temperature-stream")
    ]
    
    print("🔍 Testing multiple SSE endpoints:")
    
    for port, endpoint in endpoints:
        url = f"http://localhost:{port}{endpoint}"
        print(f"\n Testing: {url}")
        
        try:
            response = requests.get(url, timeout=2)
            print(f"   ✅ Status: {response.status_code}")
        except requests.exceptions.ConnectionError:
            print(f"   ❌ Connection refused")
        except requests.exceptions.Timeout:
            print(f"   ❌ Timeout")
        except Exception as e:
            print(f"   ❌ Error: {e}")

if __name__ == "__main__":
    print("=" * 50)
    print("SSE CONNECTION TEST")
    print("=" * 50)
    
    # Test the main endpoint
    if not test_sse_endpoint(8000):
        print("\n🔍 Testing alternative endpoints...")
        test_multiple_endpoints()
    
    print("\n" + "=" * 50)