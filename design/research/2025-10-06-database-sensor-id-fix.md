---
date: 2025-10-06 18:30:00
topic: "Database Manager sensor_id Support - Bug Fix"
status: completed
type: bug_fix_report
---

# Database Manager sensor_id Support - Bug Fix

**Date**: 2025-10-06 18:30:00
**Status**: ✅ **FIXED**
**Severity**: BLOCKER (monitoring could not start)

## Problem Summary

The Phase 2/3 multi-sensor implementation added `sensor_id` parameters to monitoring code, but the `DatabaseManager` class and database schema were never updated to support these parameters.

### Error Encountered

```
ERROR:monitoring:Error in monitoring task: DatabaseManager.create_run() got an unexpected keyword argument 'sensor_id'
Traceback (most recent call last):
  File "/home/hniska/stash.tail-f.com/BLETempAlertWeb/monitoring.py", line 294, in monitor_sensors
    run_id = await state.db_manager.create_run(
                   ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
TypeError: DatabaseManager.create_run() got an unexpected keyword argument 'sensor_id'
```

### Root Cause

**Incomplete Phase 2 implementation**: The monitoring logic was updated for multi-sensor support but the database layer was overlooked.

Missing:
1. `sensor_id` parameter in `create_run()` method
2. `sensor_id` parameter in `record_temperature()` method
3. `sensor_id` column in `runs` table
4. `sensor_id` column in `temperature_logs` table
5. Database migration for existing databases

## Solution Implemented

### 1. Updated Database Schema

**File**: `database_manager.py:53-82`

**Added**:
- `sensor_id TEXT DEFAULT 'main'` to `runs` table
- `sensor_id TEXT DEFAULT 'main'` to `temperature_logs` table
- Indexes on sensor_id columns for query performance

```sql
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    start_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    target_temperature REAL,
    direction TEXT,
    sensor_id TEXT DEFAULT 'main'  -- NEW
);

CREATE TABLE IF NOT EXISTS temperature_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    temperature REAL,
    sensor_id TEXT DEFAULT 'main',  -- NEW
    FOREIGN KEY (run_id) REFERENCES runs (id)
);

CREATE INDEX IF NOT EXISTS idx_temperature_logs_sensor_id
ON temperature_logs(sensor_id);

CREATE INDEX IF NOT EXISTS idx_runs_sensor_id
ON runs(sensor_id);
```

### 2. Added Schema Migration

**File**: `database_manager.py:96-127`

**Created**: `_migrate_schema()` method

**Features**:
- Detects if existing tables lack `sensor_id` column
- Uses `ALTER TABLE` to add column to existing databases
- Non-blocking migration (won't prevent app startup on error)
- Automatic migration on database initialization

```python
async def _migrate_schema(self) -> None:
    """Migrate existing database schema to add sensor_id columns if missing."""
    try:
        # Check if runs table has sensor_id column
        async with self.connection.execute("PRAGMA table_info(runs)") as cursor:
            columns = await cursor.fetchall()
            has_sensor_id = any(col[1] == 'sensor_id' for col in columns)

        if not has_sensor_id:
            self.logger.info("Migrating runs table to add sensor_id column")
            await self.connection.execute(
                "ALTER TABLE runs ADD COLUMN sensor_id TEXT DEFAULT 'main'"
            )

        # Same for temperature_logs table...
```

### 3. Updated create_run() Method

**File**: `database_manager.py:129-158`

**Changes**:
- Added `sensor_id: str = "main"` parameter (default for backward compatibility)
- Updated INSERT statement to include sensor_id
- Enhanced run naming to include sensor_id for non-main sensors
- Improved logging to show sensor_id

```python
async def create_run(self, target_temp: float, direction: str, sensor_id: str = "main") -> int:
    """Create a new monitoring run.

    Args:
        target_temp: Target temperature in Celsius
        direction: Heating or cooling direction
        sensor_id: Sensor identifier (default: "main" for backward compatibility)

    Returns:
        Run ID for the created run
    """
    run_name = datetime.now().strftime("%Y%m%d_%H%M%S")
    if sensor_id != "main":
        run_name = f"{run_name}_{sensor_id}"

    async with self.connection.execute(
        """INSERT INTO runs (name, target_temperature, direction, sensor_id)
           VALUES (?, ?, ?, ?)""",
        (run_name, target_temp, direction, sensor_id)
    ) as cursor:
        # ...
```

### 4. Updated record_temperature() Method

**File**: `database_manager.py:160-178`

**Changes**:
- Added `sensor_id: str = "main"` parameter (default for backward compatibility)
- Updated INSERT statement to include sensor_id
- Improved logging to show sensor_id

```python
async def record_temperature(self, run_id: int, temperature: float, sensor_id: str = "main") -> None:
    """Record a temperature reading.

    Args:
        run_id: Run ID to associate with this reading
        temperature: Temperature value in Celsius
        sensor_id: Sensor identifier (default: "main" for backward compatibility)
    """
    async with self.connection.execute(
        "INSERT INTO temperature_logs (run_id, temperature, sensor_id) VALUES (?, ?, ?)",
        (run_id, temperature, sensor_id)
    ):
        # ...
```

### 5. Updated Unit Tests

**File**: `tests/unit/test_database_manager.py`

**Changes**: Updated 3 tests to account for new `sensor_id` column in query results

- `test_get_run_summary_basic` - Updated indices (5→6 for min_temp, etc.)
- `test_get_run_summary_empty_run` - Updated indices
- `test_get_run_summary_with_identical_temperatures` - Updated indices

**Schema change impact**: Query results now have `sensor_id` at index 5, shifting subsequent fields:

| Old Index | Field | New Index |
|-----------|-------|-----------|
| 5 | min_temp | 6 |
| 6 | max_temp | 7 |
| 7 | avg_temp | 8 |
| 8 | reading_count | 9 |

## Backward Compatibility

### ✅ Fully Maintained

1. **Default parameter values**: Both methods default `sensor_id="main"`
2. **Existing code works**: Old calls without sensor_id continue to work
3. **Database migration**: Existing databases automatically get new columns
4. **Default column values**: `DEFAULT 'main'` ensures existing rows are compatible

### Examples

**Old code (still works)**:
```python
run_id = await db.create_run(25.0, "heating")
await db.record_temperature(run_id, 22.5)
```

**New code (multi-sensor)**:
```python
run_id = await db.create_run(25.0, "heating", sensor_id="sensor_1")
await db.record_temperature(run_id, 22.5, sensor_id="sensor_1")
```

## Testing

### ✅ All Tests Pass

```bash
pytest tests/unit/test_database_manager.py -v
# 20/20 passed
```

### Manual Testing

**Test 1: New database with sensor_id**:
```python
run_id = await db.create_run(25.0, 'heating', sensor_id='sensor_1')
await db.record_temperature(run_id, 22.5, sensor_id='sensor_1')
# ✅ Works
```

**Test 2: Backward compatibility**:
```python
run_id = await db.create_run(30.0, 'cooling')
await db.record_temperature(run_id, 28.0)
# ✅ Works (defaults to sensor_id='main')
```

**Test 3: Existing database migration**:
```python
# Initialize database that was created before fix
db = DatabaseManager(config)
await db.initialize()
# ✅ Auto-migrates to add sensor_id columns
```

## Files Modified

1. **database_manager.py** (+70 lines)
   - Updated schema definition
   - Added migration method
   - Updated create_run() signature
   - Updated record_temperature() signature

2. **tests/unit/test_database_manager.py** (+3 lines)
   - Updated test assertions for new column indices

## Impact

### Before Fix
- ❌ Monitoring fails to start
- ❌ TypeError on create_run()
- ❌ Multi-sensor monitoring broken

### After Fix
- ✅ Monitoring starts successfully
- ✅ Single-sensor mode works (backward compatible)
- ✅ Multi-sensor mode works
- ✅ All tests passing
- ✅ Existing databases auto-migrate

## Verification

```bash
# Import test
python -c "from database_manager import DatabaseManager; print('✅ Import successful')"

# Functional test
python -c "
import asyncio
from database_manager import DatabaseManager
from config_manager import DataRecordingConfig

async def test():
    db = DatabaseManager(DataRecordingConfig(enabled=True, path='data/test.db'))
    await db.initialize()
    run_id = await db.create_run(25.0, 'heating', sensor_id='sensor_1')
    await db.record_temperature(run_id, 22.5, sensor_id='sensor_1')
    await db.close()
    print('✅ Database operations successful')

asyncio.run(test())
"

# Run all tests
pytest tests/unit/test_database_manager.py -v
# 20/20 passed ✅
```

## Lessons Learned

### What Went Wrong

1. **Incomplete feature implementation**: Phase 2 updated monitoring logic but not the database layer
2. **Missing integration testing**: Would have caught this before manual testing
3. **Large multi-file changes**: Easy to miss dependencies across modules

### Prevention for Future

1. **Checklist for multi-sensor features**:
   - [ ] State management
   - [ ] Monitoring logic
   - [ ] Database layer ← **MISSED THIS**
   - [ ] Routes/API
   - [ ] UI components
   - [ ] Tests

2. **Integration tests**: Add tests that exercise full stack (monitoring → database)

3. **Grep for parameter usage**: Before completing a feature, grep for all uses of new parameters

4. **Code review checklist**: Verify all layers updated when adding cross-cutting features

## Related Documents

- Phase 2 Completion Report: `design/research/2025-10-06-phase2-completion-report.md`
- Phase 3 Completion Report: `design/research/2025-10-06-phase3-completion-report.md`
- Implementation Plan: `design/plans/2025-10-06-unified-multi-sensor-implementation.md`

## Status

✅ **FIXED AND VERIFIED**

- All database methods support sensor_id
- Schema includes sensor_id columns
- Migration handles existing databases
- All tests pass (20/20)
- Backward compatibility maintained

**Ready for production use.**

---

**Fix completed**: 2025-10-06 18:30:00
**Fixed by**: Database layer update with automatic migration
**Verified by**: Unit tests + manual testing
