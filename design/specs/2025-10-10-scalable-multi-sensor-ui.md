---
date: 2025-10-10 10:39:00
title: "Scalable Multi-Sensor UI Design"
status: revised
type: design_spec
jj_commit: 9f38c7b9337345c4d55c4cfdbecea275bb69baeb
revision_date: 2025-10-10 16:30:00
---

# Design: Scalable Multi-Sensor UI

**Date**: 2025-10-10 10:39:00  
**Revision**: 2025-10-10 16:30:00  
**Status**: Revised (Ready for Implementation)  
**Author**: Chief Niska

## Problem Statement

The current dual-sensor UI has significant usability issues:

1. **Poor information hierarchy** - Setup controls and monitoring displays compete for attention
2. **Excessive vertical space** - Management UI pushes temperature displays far down the page
3. **Not scalable** - Current 2-column grid doesn't extend naturally to 3-5 sensors
4. **Cluttered during monitoring** - Device selection and connection controls visible when not needed
5. **No focus mechanism** - All sensors treated equally, but users often care about one primary sensor
6. **Missing per-sensor alert control** - Can't have "watch only" sensors without alerts
7. **Code duplication** - Separate dual-sensor and single-sensor code paths increase maintenance burden

The single-sensor view is clean and effective (large readable display, minimal controls). We need to bring that clarity to multi-sensor scenarios while supporting 1-5 sensors gracefully, **and unify the codebase** to eliminate the dual-sensor/single-sensor split.

## Goals

- **Scalable layout**: Support 1-5 sensors with clear visual hierarchy
- **Focus-driven UX**: Large readable display for primary sensor, smaller displays for others
- **Minimize clutter**: Hide setup/management UI during normal monitoring
- **Per-sensor configuration**: Independent alert settings for each sensor
- **Auto-adapt**: Single sensor automatically uses simple clean view
- **Distance readable**: Primary sensor display easily readable from across room
- **Unified codebase**: Replace dual-sensor mode with unified multi-sensor system (eliminates code duplication)
- **Backward compatible**: Existing single-sensor and dual-sensor workflows continue to work

## Non-Goals

- Support for more than 5 simultaneous sensors
- Mobile-specific responsive layout (desktop/tablet focused)
- Custom sensor naming/labeling (using Sensor 1, 2, 3... is sufficient for MVP)
- Historical comparison between sensors
- Synchronized alert coordination across sensors
- Grid Mode layout (Focus Mode only for MVP; Grid Mode deferred to future enhancement)
- Database persistence for per-sensor alert settings (in-memory first, persist later if needed)

## User Experience

### Single Sensor Flow (Backward Compatible)

When only one sensor is active, the system automatically uses the existing clean single-sensor view:
- Large temperature display (6rem font)
- Setup panel collapsed by default (can expand to add more sensors)
- Target temperature setting inline
- "Enable Multi-Sensor Mode" toggle visible for discoverability

This ensures the simple case stays simple while making multi-sensor features discoverable.

### Multi-Sensor Flow

#### Initial Setup (First Time)

1. User enables "Enable Multi-Sensor Mode" toggle → page reloads
2. Multi-sensor view appears with **one sensor slot** (`sensor_1`) by default
3. Collapsible "⚙️ Sensor Setup" panel is **expanded initially** (first-time hint)
4. User clicks "Scan for Devices"
5. User selects device from dropdown for Sensor 1, clicks "Connect"
6. Setup panel **auto-collapses** after successful connection (shows monitoring view)
7. User expands setup panel again, clicks "Add Sensor" to create Sensor 2 slot (`sensor_2`)
8. Repeat device selection and configuration for additional sensors (up to `sensor_5`)
9. Setup panel remembers collapsed/expanded state in localStorage

**Note**: Replaces existing dual-sensor mode entirely. Current `/dual-*` routes and `dual_sensor_mode` toggle will be deprecated.

#### Active Monitoring

**Focus Mode Layout** (MVP - only mode implemented):
```
┌─────────────────────────────────────────────┐
│  ⚙️ Sensor Setup (collapsed button)        │
├─────────────────────────────────────────────┤
│  [S1: 22.3°C]  [S2: 30.1°C]  [S3: 18.5°C] │ ← Small sensor cards (click to focus)
├─────────────────────────────────────────────┤
│                                             │
│              Sensor 2                       │
│                                             │
│              30.1°C                         │ ← Large focused display
│              Target: 30.0°C                 │
│              🔔 Alerting                    │
│                                             │
└─────────────────────────────────────────────┘
```

**Interactions**:
- Click any small sensor card to make it the focused (large) display
- Click "⚙️ Sensor Setup" to expand management controls
- Focused sensor persists in localStorage across page reloads
- Responsive font sizing: 2 sensors = 6rem focused display, 5 sensors = 4rem

**Note**: Grid Mode deferred to Phase 4 (future enhancement). Focus Mode covers primary use case.

#### Setup Panel (Expanded)

```
┌─────────────────────────────────────────────┐
│  ⚙️ Sensor Setup                      [─]   │ ← Click to collapse
├─────────────────────────────────────────────┤
│  [Scan for Devices]                         │
│                                             │
│  ┌─ Sensor 1 ────────────────────────┐ [⨯] │
│  │  Device: [Test PASCO ▼]           │     │
│  │  [Disconnect]                     │     │
│  │  Target: [25.0] [Set]             │     │
│  │  ☑ Enable Alerts                  │     │
│  └───────────────────────────────────┘     │
│                                             │
│  ┌─ Sensor 2 ────────────────────────┐ [⨯] │
│  │  Device: [Another Sensor ▼]       │     │
│  │  [Disconnect]                     │     │
│  │  Target: [30.0] [Set]             │     │
│  │  ☑ Enable Alerts                  │     │
│  └───────────────────────────────────┘     │
│                                             │
│  [+ Add Sensor] (disabled at 5 sensors)    │
│                                             │
│  [🔕 Mute All Alerts] (global override)    │
│                                             │
│  [Connect All Available] [Disconnect All]  │
└─────────────────────────────────────────────┘
```

Each sensor slot shows:
- **Device dropdown**: Only shows devices not already assigned to other sensors (filtered)
- **Connect/Disconnect button**: Toggles connection state
- **Target temperature**: Input field + Set button
- **Enable Alerts toggle**: Per-sensor alert control (in-memory, not persisted)
  - When OFF: Pure display mode, no visual feedback, target temp optional
  - When ON: Visual indicators, sound, popup on alert
- **Remove button (⨯)**: Deletes sensor slot (cannot remove last sensor)

**Panel Behavior**:
- Expanded on first page load (no sensors connected)
- Auto-collapses after first successful sensor connection
- Collapse/expand state persisted in localStorage (`setupPanelExpanded` key)
- Always shows "Enable Multi-Sensor Mode" toggle for discoverability

## Technical Design

### Architecture Changes

**Migration Note**: This design **replaces** the existing dual-sensor mode. The following changes deprecate:
- `state.dual_sensor_mode` flag (replaced by sensor count check)
- `state.sensor_manager` (replaced by unified `state.sensor_state`)
- All `/dual-*` routes (replaced by `/sensors/*` routes)
- `dual_sensor_connection_ui()` and related dual-specific components

#### State Manager Extensions

Add multi-sensor UI state tracking to `state_manager.py` (extends existing `AppState`):

```python
class AppState:
    # Existing fields remain...
    # Remove: dual_sensor_mode, sensor_manager, dual_monitoring
    
    # NEW: Multi-sensor UI state
    focused_sensor_id: Optional[str] = None  # Which sensor is large display
    alerts_enabled: Dict[str, bool] = {}  # sensor_id -> alerts on/off (in-memory)
    alerts_muted: bool = False  # Global mute override
    
    # Existing MultiSensorState already has:
    # - sensors: Dict[str, Any]  # sensor_id -> device
    # - current_temps: Dict[str, float]
    # - target_temps: Dict[str, float]
    # - sensor_names: Dict[str, str]
    # - connection_states: Dict[str, str]
```

**Note**: Reuses existing `MultiSensorState` (lines 176-249 in `state_manager.py`). No new state class needed.

#### UI Components Refactor

**Deprecate**: `dual_sensor_connection_ui()`, `dual_temp_monitor_ui()`, `dual_temp_displays_content()`, `dual_monitoring_controls()`, `dual_sensor_mode_controls()`

**New/Modified Components** in `ui_components.py`:

1. **`multi_sensor_view()`**: Main orchestrator (NEW)
   - Detects number of active sensors via `state.sensor_state.get_connected_sensors()`
   - If count == 1: returns `temp_monitor_ui()` (existing, unchanged)
   - If count > 1: returns Focus Mode layout (compact cards + focused display)
   - Called from main route handler

2. **`sensor_setup_panel()`**: Collapsible management UI (NEW)
   - Wraps existing `sensor_management_ui()` in collapsible container
   - Adds "Scan for Devices", "Add Sensor", "Mute All Alerts" controls
   - Device dropdown filtering (reuse logic from `sensor_management_card()`)
   - Collapse/expand button with localStorage persistence

3. **`focused_sensor_display()`**: Large primary sensor card (NEW)
   - Responsive font sizing based on sensor count (2→6rem, 5→4rem)
   - Shows current temp, target, alert state, last update
   - Similar to `temp_monitor_ui()` but for multi-sensor context

4. **`compact_sensor_card()`**: Small sensor display (NEW)
   - Essential info only (name, temp, target, alert indicator)
   - Click handler: `hx-post="/sensors/{sensor_id}/focus"` to change focus
   - Horizontal strip layout above focused display

5. **Reuse Existing**: `sensor_management_card()` (lines 138-269) for individual sensor controls within setup panel

#### Route Changes

**Deprecate** (remove in implementation):
- `/toggle-dual-sensor-mode`
- `/dual-scan`
- `/sensor-connect/{sensor_id}` (dual-specific)
- `/sensor-disconnect/{sensor_id}` (dual-specific)
- `/sensor-set-target/{sensor_id}` (dual-specific)
- `/start-dual-monitoring`, `/stop-dual-monitoring`
- `/dual-temperature-stream`
- `/connect-all-sensors`, `/disconnect-all-sensors`

**Keep/Modify** (already exist, lines 407-477 in `routes.py`):
- `POST /sensors/add` → Create new sensor slot (already exists)
- `POST /sensors/{sensor_id}/remove` → Delete sensor slot (already exists)
- `POST /sensors/{sensor_id}/connect` → Connect sensor (already exists)
- `POST /sensors/{sensor_id}/disconnect` → Disconnect sensor (already exists)
- `POST /sensors/{sensor_id}/target` → Set target temp (already exists)
- `GET /sensors/stream` → Multi-sensor SSE endpoint (already exists, line 653)

**Add New**:
- `POST /sensors/{sensor_id}/focus` → Change focused sensor (returns updated view)
- `POST /sensors/{sensor_id}/alerts` → Toggle per-sensor alerts (returns updated sensor card)
- `POST /sensors/alerts/mute-all` → Global mute override toggle
- `POST /sensors/setup-panel/toggle` → Collapse/expand setup panel (optional, can use JS only)

**Main Route** (`GET /`):
- Remove dual-sensor mode check (lines 156-157)
- Always render unified multi-sensor view
- Auto-detect sensor count and adapt UI

#### SSE Updates

**Deprecate**: `/dual-temperature-stream` (line 714)

**Use Existing**: `/sensors/stream` (line 653) already supports multi-sensor updates

**Modify** `/sensors/stream` to:
- Continue using `multi_sensor_grid_ui()` for rendering (already does this)
- Add CSS class `focused` to the focused sensor card based on `state.focused_sensor_id`
- Include alert state indicators in rendered HTML (already supported via sensor_data)
- No JSON payload changes needed (HTML-based SSE approach works)

### Data Model

#### Database Schema Addition

**Deferred to Phase 5** (not required for MVP). Per-sensor alerts stored in-memory only:

```python
# In AppState.__init__():
self.alerts_enabled: Dict[str, bool] = {}  # sensor_id -> True/False
```

If persistence is needed later:
```sql
ALTER TABLE sensor_config ADD COLUMN alerts_enabled BOOLEAN DEFAULT TRUE;
```

#### Configuration Extension

**Optional** (can hard-code for MVP). If configurable settings desired, add to `config.toml`:

```toml
[display]
max_sensors = 5
responsive_font_sizes = {2: "6rem", 3: "5rem", 4: "4.5rem", 5: "4rem"}
# Note: layout_mode removed (Focus Mode only)
```

**Recommendation**: Hard-code these values in `ui_components.py` for MVP, add config later if users request customization.

### Implementation Considerations

#### Device Assignment Logic

- When scanning for devices, track which devices are already assigned
- Filter device dropdown to show only unassigned devices
- On disconnect, make device available to other sensors again

#### Focus State Persistence

- Store `focused_sensor_id` in `AppState` (in-memory)
- Default to first sensor by ID on page load (`sensor_1` if present, else first in sorted list)
- Persist user's last focused sensor in localStorage (`focusedSensorId` key)
- On page load: check localStorage → if sensor still connected, restore focus; else default to first
- Update localStorage on every focus change (via JS in `/sensors/{id}/focus` response)

#### Responsive Font Scaling

Calculate focused sensor font size based on active sensor count:
```python
def get_focused_font_size(sensor_count: int) -> str:
    font_map = {1: "6rem", 2: "6rem", 3: "5rem", 4: "4.5rem", 5: "4rem"}
    return font_map.get(sensor_count, "4rem")
```

#### Layout Mode Toggle

**Removed** (Grid Mode deferred to Phase 4). Focus Mode is the only layout for MVP.

#### Auto-Switch to Single Sensor View

In `multi_sensor_view()` orchestrator:
```python
def multi_sensor_view() -> Div:
    connected = state.sensor_state.get_connected_sensors()
    
    if len(connected) == 0:
        return Div("No sensors connected. Expand setup panel to add sensors.")
    
    if len(connected) == 1:
        # Single sensor: use existing clean UI
        sensor_id = connected[0]
        return temp_monitor_ui(
            current_temp=state.sensor_state.current_temps.get(sensor_id),
            target_temp=state.sensor_state.target_temps.get(sensor_id),
            last_update=state.sensor_state.last_updates.get(sensor_id),
            error_message=None
        )
    
    # Multiple sensors: use Focus Mode layout
    return focus_mode_layout(connected)
```

#### Alert Filtering

Update alert emission logic (in `monitoring.py` or wherever alerts are triggered):
```python
def should_alert(sensor_id: str) -> bool:
    # Check global mute first
    if state.alerts_muted:
        return False
    
    # Check per-sensor alerts_enabled (default True if not set)
    return state.alerts_enabled.get(sensor_id, True)
```

**Note**: `NotificationManager` (lines 9-90 in `notification_manager.py`) doesn't need changes. Alert filtering happens before calling `send_notification()`.

## Alternatives Considered

### Keep Dual-Sensor Mode Separate (Rejected)

Keep existing dual-sensor code path, add third "Multi-Sensor Mode" for 3-5 sensors. Rejected because:
- Three separate code paths increase maintenance burden
- Duplicates device scanning, connection, SSE logic
- Confusing UX (three mode toggles)
- Harder to test and debug

### Fixed Sensor Slots (Rejected)

Always show Sensor 1-5 slots with empty states. Rejected because:
- Clutters UI when only using 1-2 sensors
- Implies sensors must be added in order
- More complex empty state handling

### Tabbed Interface (Rejected)

Separate "Monitor" and "Setup" tabs. Rejected because:
- Requires context switching to adjust settings
- Can't quickly glance at setup while monitoring
- Less fluid workflow for adding sensors on the fly

### Always Grid Layout (Rejected)

No focus mode, just responsive grid. Rejected because:
- Primary use case is monitoring one sensor closely while watching others peripherally
- Equal treatment of all sensors wastes space
- Harder to read from distance with all sensors small

### Sidebar Configuration (Rejected)

Persistent left sidebar for setup. Rejected because:
- Takes permanent horizontal space
- Setup happens infrequently, doesn't deserve permanent real estate
- Harder to implement responsive collapse

## Design Decisions (Resolved)

1. **Migration Strategy**: Replace dual-sensor mode entirely with unified multi-sensor system
   - Eliminates code duplication and maintenance burden
   - Backward compatible via auto-detection (1 sensor → simple UI)

2. **Initial Sensor Slots**: Start with one slot (`sensor_1`) by default
   - User clicks "Add Sensor" to create additional slots
   - Matches single-sensor simplicity while supporting growth

3. **Sensor ID Naming**: Keep `sensor_1`, `sensor_2`, ... (1-indexed)
   - Matches existing dual-sensor code
   - Display names remain "Sensor 1", "Sensor 2" (can add custom naming later)

4. **Setup Panel Visibility**: Expanded initially, auto-collapse after first connection
   - Persist collapsed/expanded state in localStorage (`setupPanelExpanded`)
   - Reduces clutter during monitoring

5. **Focus Default**: First sensor by ID (`sensor_1` if present), persist last focused in localStorage
   - Falls back to first available if persisted sensor disconnected

6. **Grid Mode**: Deferred to Phase 4 (Focus Mode only for MVP)
   - Reduces initial scope while covering primary use case

7. **Alert Persistence**: In-memory only (no database)
   - Add DB persistence in Phase 5 if users request it

8. **Backward Compatibility**: Always show "Enable Multi-Sensor Mode" toggle
   - Makes feature discoverable
   - Single-sensor users can expand setup panel to add more sensors

9. **Disconnected Sensors**: Remain visible with "Disconnected" status
   - Users know something is down and can troubleshoot

10. **Scanning Behavior**: Refresh all dropdowns, preserve existing connections
    - Allows discovering new devices without disrupting active sensors

## Implementation Plan

### Phase 0: Deprecation Prep (Remove Dual-Sensor Code)
1. **Identify all dual-sensor code** for removal:
   - Routes: `/toggle-dual-sensor-mode`, `/dual-scan`, `/start-dual-monitoring`, `/stop-dual-monitoring`, `/dual-temperature-stream`, `/connect-all-sensors`, `/disconnect-all-sensors`
   - UI components: `dual_sensor_mode_controls()`, `dual_sensor_connection_ui()`, `dual_temp_monitor_ui()`, `dual_temp_displays_content()`, `dual_monitoring_controls()`
   - State fields: `state.dual_sensor_mode`, `state.sensor_manager`, `state.dual_monitoring`
2. **Document migration path** for existing dual-sensor users
3. **Update E2E tests** to use new unified routes (tests in `tests/e2e/test_dual_sensor_workflow.py`)

### Phase 1: Core Multi-Sensor Infrastructure (Foundation)
1. Add state fields to `AppState`:
   - `focused_sensor_id: Optional[str]`
   - `alerts_enabled: Dict[str, bool]`
   - `alerts_muted: bool`
2. Add route handlers (reuse existing `/sensors/*` pattern):
   - `POST /sensors/{sensor_id}/focus`
   - `POST /sensors/{sensor_id}/alerts`
   - `POST /sensors/alerts/mute-all`
3. Update main route (`GET /`) to remove dual-sensor mode check
4. Modify `/sensors/stream` SSE to add `focused` CSS class based on `state.focused_sensor_id`

### Phase 2: UI Components (Visual Layer)
1. Implement `multi_sensor_view()` orchestrator:
   - Auto-detect sensor count
   - Return `temp_monitor_ui()` for 1 sensor
   - Return Focus Mode layout for 2+ sensors
2. Build `sensor_setup_panel()` collapsible wrapper:
   - Wrap existing `sensor_management_ui()`
   - Add collapse/expand button with localStorage persistence
   - Add "Mute All Alerts" toggle
3. Create `focused_sensor_display()` with responsive font sizing
4. Build `compact_sensor_card()` for horizontal strip
5. Add CSS for `.focused` class and collapsible panel animations
6. Implement device filtering in `sensor_management_ui()` (reuse dual-sensor logic)

### Phase 3: Per-Sensor Alerts (Behavior)
1. Update alert emission logic in `monitoring.py`:
   - Check `state.alerts_muted` first
   - Check `state.alerts_enabled.get(sensor_id, True)`
2. Add "Enable Alerts" toggle to sensor management cards
3. Implement `/sensors/{sensor_id}/alerts` endpoint
4. Implement `/sensors/alerts/mute-all` endpoint
5. Update visual alert indicators in UI to show per-sensor state

### Phase 4: Testing & Polish
1. **Unit tests**:
   - Focus state management
   - Alert filtering logic
   - Device assignment filtering
2. **Integration tests**:
   - Add/remove sensors
   - Focus switching
   - Per-sensor alert toggles
3. **E2E tests** (update existing dual-sensor tests):
   - Convert `test_dual_sensor_workflow.py` to use new routes
   - Add tests for 3-5 sensor scenarios
   - Test setup panel collapse/expand
   - Test focus switching
4. **Manual testing**: 1-5 sensor scenarios with real devices
5. **UI polish**: Animations, transitions, loading states
6. **Documentation**: Update `MULTI_SENSOR_USER_GUIDE.md`

### Phase 5: Migration & Cleanup (Optional Enhancements)
1. Remove deprecated dual-sensor code (after Phase 4 tests pass)
2. Add database persistence for `alerts_enabled` (if users request it)
3. Add Grid Mode layout (if users request it)
4. Add custom sensor naming (if users request it)
5. Add config file settings for max_sensors and font sizes (if users request customization)

## Success Metrics

- **Code simplification**: Dual-sensor code path removed, single unified multi-sensor system
- **Scalability**: Users can configure 3-5 sensors without scrolling to see primary temperature display
- **Clutter reduction**: Setup panel successfully hides after initial configuration
- **Focus clarity**: Focus switching is intuitive (no user confusion about which sensor is primary)
- **Alert control**: Per-sensor alert configuration works reliably (no false alerts from "watch only" sensors)
- **Backward compatibility**: Single-sensor users see clean simple UI (auto-adapts)
- **Test coverage**: All existing dual-sensor E2E tests pass with new unified routes
- **Performance**: No regression in SSE update latency or UI responsiveness

## Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Breaking change for existing dual-sensor users | High | Thorough E2E test coverage; gradual rollout with feature flag if needed |
| localStorage not available (privacy mode) | Low | Graceful fallback to default focus (first sensor) |
| Device filtering logic breaks with >5 sensors | Low | Hard limit at 5 sensors enforced in UI |
| SSE payload size increases with many sensors | Medium | Continue using HTML-based SSE (efficient); monitor payload sizes |
| Focus state desync between client/server | Medium | Server is source of truth; client localStorage is hint only |

