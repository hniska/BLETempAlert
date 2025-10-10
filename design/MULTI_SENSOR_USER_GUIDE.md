# Multi-Sensor Temperature Monitoring - User Guide

## Overview

The Temperature Monitor application now supports monitoring multiple PASCO BLE temperature sensors simultaneously. This guide explains how to set up and use the multi-sensor features.

## Features

### Core Capabilities
- **Scalable Monitoring**: Monitor 1 to N sensors concurrently
- **Individual Configuration**: Set unique target temperatures per sensor
- **Dynamic Management**: Add/remove sensors on the fly
- **Concurrent Reading**: All sensors read simultaneously for efficiency
- **Per-Sensor Alerts**: Independent alert thresholds and notifications
- **Differential Alerts**: Alerts when sensors diverge by >5°C
- **Adaptive UI**: Display automatically adjusts based on sensor count

## Getting Started

### Prerequisites
1. PASCO BLE temperature sensors (one or more)
2. Sensors powered on and in range
3. Application running on compatible device with BLE support

### Unified Multi-Sensor Interface

The application uses a unified interface that automatically adapts based on the number of connected sensors:

#### Single Sensor (Automatic)
When only one sensor is connected, the interface shows the familiar large temperature display with minimal controls.

#### Multi-Sensor Focus Mode (Automatic)
When multiple sensors are connected, the interface switches to **Focus Mode**:
- **Focused Sensor**: Large display for the primary sensor you're monitoring
- **Sensor Strip**: Compact cards for other sensors (click to focus)
- **Setup Panel**: Collapsible management controls (⚙️ Sensor Setup)

#### Getting Started

1. **Expand Setup Panel**: Click "⚙️ Sensor Setup" to access management controls
2. **Scan for Devices**: Click "Scan for Devices" to discover BLE sensors
3. **Add Sensors**: Click "+ Add Sensor" to create sensor slots
4. **Connect Sensors**: Select devices and click "Connect" for each sensor
5. **Configure Alerts**: Toggle "Enable Alerts" for each sensor individually
6. **Start Monitoring**: Click "Start Monitoring" to begin real-time updates

#### Focus Switching

- Click any compact sensor card to make it the focused (large) display
- The focused sensor persists across page reloads
- Easily monitor one sensor closely while watching others peripherally

#### API Usage

Add and manage sensors programmatically:
```bash
# Add a sensor
curl -X POST http://localhost:5001/sensors/add \
  -d "sensor_name=Freezer&target_temp=0.0"

# Connect to device (device_index from scan)
curl -X POST http://localhost:5001/sensors/sensor_1/connect \
  -d "device_index=0"

# Set target temperature
curl -X POST http://localhost:5001/sensors/sensor_1/target \
  -d "target_temp=0.0"

# Toggle alerts for a sensor
curl -X POST http://localhost:5001/sensors/sensor_1/alerts \
  -d "enabled=on"

# Change focus to a different sensor
curl -X POST http://localhost:5001/sensors/sensor_2/focus
```

## Sensor Management

### Adding Sensors

**Via UI**:
1. Go to sensor management page
2. Click **"+ Add Sensor"**
3. Sensor appears with default name (e.g., "Sensor 1")
4. Configure as needed

**Sensor Limits**: No hard limit - add as many as needed (practical limit depends on BLE adapter)

### Connecting Sensors

1. Scan for devices first (if not already done)
2. Select device from dropdown for the sensor
3. Click **"Connect"**
4. Status changes to "● Connected" (green)

**Note**: Each device can only be connected to one sensor at a time.

### Disconnecting Sensors

1. Click **"Disconnect"** on the sensor card
2. Status changes to "● Disconnected" (gray)
3. Device becomes available for other sensors

### Removing Sensors

1. Click **"Remove"** on the sensor card
2. Confirm the removal dialog
3. Sensor is disconnected and removed

**Protected**: The "main" sensor cannot be removed (ensures single-sensor mode always works).

### Setting Target Temperatures

**Per-Sensor Targets**:
1. Enter temperature in °C in the target field
2. Click **"Set"**
3. Target is updated immediately

**Different targets for different sensors**:
- Freezer: 0°C
- Room: 22°C
- Incubator: 37°C

## Monitoring

### Starting Multi-Sensor Monitoring

1. Ensure at least one sensor is connected
2. Click **"Start Monitoring"**
3. All connected sensors begin reading concurrently

### Viewing Real-Time Data

The interface automatically adapts based on sensor count:

**Single Sensor**: Large, familiar display
- Current temperature (6rem font)
- Target temperature and status
- Last update time

**Multi-Sensor Focus Mode**:
- **Focused Display**: Large primary sensor (responsive font: 2 sensors = 6rem, 5 sensors = 4rem)
- **Sensor Strip**: Horizontal row of compact sensor cards above the focused display
- **Click to Focus**: Click any compact card to make it the focused sensor
- **Alert Indicators**: 🔔/🔕 icons show per-sensor alert status

### Monitoring Behavior

**Concurrent Reading**: All sensors read simultaneously every 1 second

**Error Handling**: Each sensor has independent error tracking
- One sensor failure doesn't stop others
- 3 consecutive errors → sensor marked disconnected
- Notification sent on sensor failure

**Database Logging**: Each sensor's data logged with sensor_id for tracking

## Alerts and Notifications

### Per-Sensor Alerts

Each sensor can have alerts enabled/disabled independently:

**Per-Sensor Alert Control**:
- Toggle "Enable Alerts" for each sensor in the setup panel
- When disabled: Pure monitoring mode (no audio/visual alerts)
- When enabled: Full alert functionality with notifications

**Alert Triggers** (when enabled):
- Target reached (within 0.5°C of target)
- Approaching target (within 2°C of target)
- Temperature exceeded (configurable thresholds)

**Alert Status Display**:
- **Enabled**: Shows "Alerts: Enabled" (green text)
- **Disabled**: Shows "Alerts: Disabled" (gray text)
- **Muted**: Shows "Alerts: Disabled" when global mute is active

**Global Mute**: "Mute All Alerts" button silences all sensors temporarily

### Differential Alerts

When monitoring multiple sensors:
- Alert triggered if any two sensors differ by >5°C
- Indicates potential issues:
  - Sensor malfunction
  - Environmental variation
  - Connection issue

**Example**:
```
Sensor 1: 20.0°C
Sensor 2: 26.0°C
→ Differential Alert: 6.0°C difference
```

### Notification Settings

Enable/disable notifications globally:
1. Toggle "Enable Notifications" switch
2. Affects all sensors
3. UI alerts still shown even if notifications disabled

## API Reference

### Sensor Management Endpoints

#### Add Sensor
```http
POST /sensors/add
Content-Type: application/x-www-form-urlencoded

sensor_name=My Sensor&target_temp=25.0
```

**Response**: Updated setup panel UI (HTML)

#### Connect Sensor
```http
POST /sensors/{sensor_id}/connect
Content-Type: application/x-www-form-urlencoded

device_index=0
```

**Parameters**:
- `sensor_id`: e.g., "sensor_1", "main"
- `device_index`: Index from scan results

#### Disconnect Sensor
```http
POST /sensors/{sensor_id}/disconnect
```

#### Set Target Temperature
```http
POST /sensors/{sensor_id}/target
Content-Type: application/x-www-form-urlencoded

target_temp=30.0
```

#### Toggle Sensor Alerts
```http
POST /sensors/{sensor_id}/alerts
Content-Type: application/x-www-form-urlencoded

enabled=on|off
```

Enables/disables alerts for the specified sensor.

#### Change Focus
```http
POST /sensors/{sensor_id}/focus
```

Makes the specified sensor the focused (large) display.

#### Global Mute Toggle
```http
POST /sensors/alerts/mute-all
```

Toggles global alert mute state.

#### Remove Sensor
```http
POST /sensors/{sensor_id}/remove
```

**Protection**: Cannot remove "main" sensor

### Monitoring Endpoints

#### Start/Stop Monitoring
```http
POST /toggle-monitoring
```

Works with any number of connected sensors (1 to N).

#### Multi-Sensor SSE Stream
```http
GET /sensors/stream
Accept: text/event-stream
```

Returns real-time updates for all connected sensors.

**Event Format**:
```
event: message
data: <HTML with sensor grid>
id: 1234567890.123
retry: 15000

```

### Sensor State Endpoint

#### Get Sensor Management UI
```http
GET /sensors/manage
```

Returns HTML page with all sensor management controls.

## Troubleshooting

### Sensor Won't Connect

**Symptoms**: "Connection failed" or stays disconnected

**Solutions**:
1. Verify sensor is powered on
2. Ensure sensor is in BLE range
3. Check sensor isn't connected to another device
4. Try scanning again
5. Restart the sensor
6. Check BLE adapter status

### Monitoring Starts But No Data

**Symptoms**: Monitoring active but temperatures not updating

**Solutions**:
1. Check sensor connection status (should be green)
2. Verify sensor has battery power
3. Check for error messages in logs
4. Disconnect and reconnect sensor
5. Check BLE signal strength

### Differential Alerts Triggering Incorrectly

**Symptoms**: False differential alerts

**Possible Causes**:
1. Sensors in different environments (expected)
2. One sensor has poor connection
3. Sensor calibration drift

**Solutions**:
1. Verify sensors are in same environment if intended
2. Check connection quality for all sensors
3. Consider adjusting differential threshold (currently 5°C)

### Performance Issues with Many Sensors

**Symptoms**: Slow updates, lag in UI

**Solutions**:
1. Reduce number of concurrent sensors
2. Increase update interval (currently 1s)
3. Check system BLE adapter capacity
4. Monitor CPU/memory usage

### Cannot Remove Sensor

**Symptoms**: Remove button doesn't work or shows error

**If it's the "main" sensor**: This is protected and cannot be removed (by design)

**For other sensors**:
1. Disconnect sensor first
2. Ensure monitoring is stopped
3. Check browser console for errors

## Best Practices

### Sensor Naming

Use descriptive names for easy identification:
- ✅ "Freezer A", "Room 101", "Incubator 1"
- ❌ "Sensor 1", "Sensor 2", "Test"

### Target Temperatures

Set realistic targets with appropriate alerts:
- Consider environment stability
- Account for normal fluctuations
- Set thresholds that matter for your use case

### Connection Management

1. **Scan before connecting**: Always run a fresh scan
2. **One device per sensor**: Don't try to connect same device twice
3. **Disconnect when done**: Free up devices for other uses
4. **Monitor connection status**: Check green indicators

### Alert Configuration

1. **Enable notifications**: For critical monitoring
2. **Monitor alert frequency**: Adjust cooldown if needed
3. **Test alerts**: Verify notifications work before deployment
4. **Silence when appropriate**: Disable during maintenance

### Performance Optimization

1. **Connect only needed sensors**: Don't connect all if not needed
2. **Monitor system resources**: Check CPU/memory usage
3. **Stable environment**: Reduce BLE interference
4. **Regular maintenance**: Restart application periodically

## Advanced Usage

### Concurrent Monitoring Patterns

**Differential Temperature Monitoring**:
- Monitor hot and cold sides of a process
- Alert when difference exceeds threshold
- Example: Heat exchanger efficiency

**Zone Monitoring**:
- Multiple sensors in different zones
- Each with unique target
- Comprehensive environmental control

**Redundancy**:
- Multiple sensors in same location
- Compare readings for accuracy
- Detect sensor drift/failure

### Integration with External Systems

Use the API to integrate with other systems:

**Example: Home Automation**
```bash
# Poll sensor data
curl http://localhost:5001/sensors/stream

# Set target from external controller
curl -X POST http://localhost:5001/sensors/sensor_1/target \
  -d "target_temp=${EXTERNAL_SETPOINT}"
```

**Example: Data Logging**
- Subscribe to `/sensors/stream` SSE endpoint
- Parse temperature updates
- Store in external database
- Generate custom reports

## Appendix

### Sensor ID Format

- **Main sensor**: `"main"` (default, cannot remove)
- **Additional sensors**: `"sensor_1"`, `"sensor_2"`, etc.

Auto-generated in sequence when adding sensors.

### Default Values

- **Target Temperature**: 25.0°C
- **Alert Threshold**: 2.0°C
- **Differential Threshold**: 5.0°C
- **Alert Cooldown**: 60 seconds
- **Update Interval**: 1 second

### Supported Devices

- PASCO BLE Temperature Sensors
- Any BLE device exposing Temperature measurement

### Browser Compatibility

Tested with:
- Chrome/Chromium (recommended)
- Firefox
- Edge

Requires:
- Server-Sent Events (SSE) support
- HTMX library (included)

---

**For support or questions**: Check application logs or raise an issue in the project repository.
