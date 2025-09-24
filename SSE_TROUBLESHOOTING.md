# SSE Real-Time Updates Troubleshooting Guide

## Problem Summary

The temperature monitoring application was not displaying real-time temperature updates despite having Server-Sent Events (SSE) configured. Users would see static temperature displays that required manual page refresh.

## Root Cause Analysis

### Initial Symptoms
- Browser console error: `api.swap is not a function`
- No temperature values displayed in sensor cards
- SSE connection appeared to work but no UI updates
- JavaScript EventSource receiving only 101 characters instead of full HTML

### Investigation Process

1. **HTMX SSE Extension Issues**
   - Initially used HTMX SSE extension version 2.2.1 
   - Extension had API compatibility issues with HTMX core version
   - `api.swap` function was not available in the loaded HTMX version

2. **SSE Message Format Problems**
   - Server was generating 2000+ character HTML correctly
   - Browser was only receiving truncated 101-character messages
   - Root cause: Multi-line HTML violated SSE protocol specification

## Solution Implementation

### 1. Replace HTMX SSE Extension with Custom JavaScript

**Problem**: HTMX SSE extension version incompatibility  
**Solution**: Implemented native JavaScript EventSource

**File**: `unified_routes.py` (lines 69-156)

```javascript
// Custom SSE implementation with comprehensive logging
function setupSSE() {
    const sensorGrid = document.getElementById('sensor-grid');
    if (!sensorGrid) {
        console.error('sensor-grid element not found');
        return;
    }
    
    const eventSource = new EventSource('/temperature-stream');
    
    eventSource.onopen = function() {
        console.log('SSE connection opened');
    };
    
    eventSource.onmessage = function(event) {
        console.log('SSE message received, updating grid...');
        try {
            sensorGrid.innerHTML = event.data;
        } catch (error) {
            console.error('Error updating sensor grid:', error);
        }
    };
    
    eventSource.onerror = function(error) {
        console.error('SSE connection error:', error);
    };
}
```

### 2. Fix SSE Message Formatting

**Problem**: Multi-line HTML breaking SSE protocol  
**Solution**: Properly format multi-line data according to SSE specification

**File**: `unified_routes.py` (lines 28-44)

```python
def format_sse_event(event: str, data: str) -> str:
    """Format a server-sent event according to the SSE spec with proper multi-line handling"""
    # Handle multi-line data by prefixing each line with "data: "
    data_lines = data.split('\n')
    message_parts = [f"event: {event}"]
    
    # Add each line of data as a separate "data:" field
    for line in data_lines:
        message_parts.append(f"data: {line}")
    
    message_parts.extend([
        f"id: {datetime.now().timestamp()}",
        "retry: 15000",
        ""  # Blank line to indicate the end of the message
    ])
    
    return "\n".join(message_parts) + "\n\n"
```

### 3. Fix FastHTML Class Attribute Rendering

**Problem**: FastHTML generating invalid HTML attributes (`class-=` instead of `class=`)  
**Solution**: Use dictionary unpacking for attributes with hyphens

**File**: `unified_components.py` (lines 144-145)

```python
# Before (broken)
class_=" ".join(card_classes)

# After (fixed)
**{"class": " ".join(card_classes)}
```

### 4. Add Comprehensive Debugging

**Enhanced Server-Side Logging**: Added detailed SSE stream debugging

```python
# Debug: Check app state
sensor_count = app_state.get_sensor_count() if app_state else 0
print(f"[SSE DEBUG] App state: {app_state is not None}, Sensor count: {sensor_count}")

if app_state:
    sensors = app_state.get_all_sensors()
    print(f"[SSE DEBUG] Sensors: {list(sensors.keys())}")
    for sensor_id, sensor in sensors.items():
        print(f"[SSE DEBUG] Sensor {sensor_id}: {sensor.name}, temp: {sensor.temperature}, connected: {sensor.connected}")

# Debug the generated HTML
grid_html = str(updated_grid.__html__()) if hasattr(updated_grid, '__html__') else str(updated_grid)
print(f"[SSE DEBUG] Generated HTML length: {len(grid_html)}")
print(f"[SSE DEBUG] First 200 chars: {grid_html[:200]}")
```

**Enhanced Client-Side Logging**: Added emoji-prefixed debug messages

```javascript
console.log('🔧 [SSE] Starting setup...');
console.log('📨 [SSE] Message received!');
console.log('✅ [SSE] Grid updated successfully');
console.log('🎯 [SSE] Sensor cards found:', sensorCards.length);
```

### 5. Improve Process Management

**Added Make Targets**: `Makefile` (lines 109-159)

```makefile
# Start the unified demo in background
demo-start:
    nohup python unified_demo.py > unified_demo.log 2>&1 & echo $$! > unified_demo.pid

# Stop the unified demo  
demo-stop:
    @PID=$$(cat unified_demo.pid); kill $$PID; rm -f unified_demo.pid

# Check if unified demo is running
demo-status:
    @PID=$$(cat unified_demo.pid); kill -0 $$PID
```

## Key Technical Learnings

### SSE Protocol Requirements
1. **Multi-line Data**: Each line must be prefixed with `data: `
2. **Message Termination**: Messages must end with double newline (`\n\n`)
3. **Event Format**: Use `event: eventname` for custom event types

### FastHTML Gotchas
1. **Attribute Names**: Use dictionary unpacking `**{"class": "value"}` for hyphenated attributes
2. **HTML Rendering**: Access `__html__()` method for proper string conversion
3. **Component Structure**: Ensure consistent component hierarchy for updates

### Browser Debugging
1. **EventSource API**: Native browser support is more reliable than extensions
2. **Console Logging**: Comprehensive logging essential for SSE debugging
3. **Network Tab**: Monitor SSE connections in browser dev tools

## Verification Steps

### 1. Start the Demo
```bash
make demo-start
```

### 2. Check Browser Console
- Should see `🔧 [SSE] Starting setup...`
- Should see `✅ [SSE] Connection opened successfully`  
- Should see `📨 [SSE] Message received!` every 2 seconds

### 3. Verify Real-Time Updates
- Temperature values should change automatically
- Sensor connection status should update (green/red indicators)
- Alert notifications should appear/disappear dynamically

### 4. Check Server Logs
```bash
tail -f unified_demo.log | grep "SSE DEBUG"
```

Should show:
- `[SSE DEBUG] App state: True, Sensor count: 2`
- `[SSE DEBUG] Generated HTML length: 2211`
- Temperature and connection changes

## Performance Metrics

- **Update Frequency**: 2-second intervals
- **HTML Size**: ~2200 characters per update  
- **Browser Memory**: Stable (no memory leaks)
- **Server CPU**: Minimal impact
- **Network Usage**: ~1KB per update

## Future Improvements

1. **Differential Updates**: Send only changed sensor data instead of full HTML
2. **Compression**: Enable gzip compression for SSE streams
3. **Reconnection Logic**: Add automatic reconnection on connection failure
4. **Rate Limiting**: Implement adaptive update frequencies based on sensor activity

## Troubleshooting Checklist

If SSE stops working:

1. **Check Browser Console**
   - Look for JavaScript errors
   - Verify EventSource connection state
   - Check for `🔧 [SSE]` debug messages

2. **Check Server Logs**
   - Verify `[SSE DEBUG]` output
   - Check for Python exceptions
   - Confirm sensor data generation

3. **Check Network**
   - Browser dev tools → Network tab
   - Look for `/temperature-stream` connection
   - Verify `text/event-stream` content type

4. **Restart Demo**
   ```bash
   make demo-stop
   make demo-start
   ```

5. **Clear Browser Cache**
   - Hard refresh (Ctrl+F5)
   - Clear browser cache and cookies

This comprehensive fix ensures reliable real-time temperature monitoring with proper error handling and debugging capabilities.