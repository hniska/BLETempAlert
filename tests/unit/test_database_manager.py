import pytest
import asyncio
from datetime import datetime, timedelta
from unittest.mock import patch, AsyncMock

from database_manager import DatabaseManager
from config_manager import DataRecordingConfig


class TestDatabaseManager:
    """Test cases for DatabaseManager functionality."""

    async def test_initialize_creates_tables(self, temp_db_path):
        """Test that database initialization creates required tables."""
        config = DataRecordingConfig(enabled=True, path=temp_db_path)
        db = DatabaseManager(config)
        await db.initialize()
        
        # Check that tables exist
        async with db.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ) as cursor:
            tables = [row[0] for row in await cursor.fetchall()]
            
        assert 'runs' in tables
        assert 'temperature_logs' in tables
        await db.close()

    async def test_create_run_returns_run_id(self, db_manager):
        """Test that creating a run returns a valid run ID."""
        run_id = await db_manager.create_run(
            target_temp=25.0,
            direction="heating"
        )
        
        assert isinstance(run_id, int)
        assert run_id > 0

    async def test_create_run_stores_correct_data(self, db_manager):
        """Test that run data is stored correctly."""
        target_temp = 22.5
        direction = "cooling"
        
        run_id = await db_manager.create_run(target_temp, direction)
        
        # Verify data was stored correctly
        async with db_manager.connection.execute(
            "SELECT target_temperature, direction FROM runs WHERE id = ?",
            (run_id,)
        ) as cursor:
            row = await cursor.fetchone()
            
        assert row[0] == target_temp
        assert row[1] == direction

    async def test_record_temperature_stores_data(self, db_manager):
        """Test that temperature recording stores data correctly."""
        run_id = await db_manager.create_run(25.0, "heating")
        temperature = 23.7
        
        await db_manager.record_temperature(run_id, temperature)
        
        # Verify temperature was recorded
        async with db_manager.connection.execute(
            "SELECT temperature FROM temperature_logs WHERE run_id = ?",
            (run_id,)
        ) as cursor:
            row = await cursor.fetchone()
            
        assert row[0] == temperature

    async def test_record_multiple_temperatures(self, db_manager):
        """Test recording multiple temperature readings."""
        run_id = await db_manager.create_run(25.0, "heating")
        temperatures = [20.1, 21.5, 22.8, 24.2]
        
        for temp in temperatures:
            await db_manager.record_temperature(run_id, temp)
            
        # Verify all temperatures were recorded
        async with db_manager.connection.execute(
            "SELECT temperature FROM temperature_logs WHERE run_id = ? ORDER BY timestamp",
            (run_id,)
        ) as cursor:
            logged_temps = [row[0] for row in await cursor.fetchall()]
            
        assert logged_temps == temperatures

    async def test_get_run_data_returns_correct_format(self, db_manager):
        """Test that get_run_data returns data in correct format."""
        run_id = await db_manager.create_run(25.0, "heating")
        temperatures = [20.0, 22.0, 24.0]
        
        for temp in temperatures:
            await db_manager.record_temperature(run_id, temp)
            
        run_data = await db_manager.get_run_data(run_id)
        
        assert len(run_data) == 3
        # Should return tuples of (temperature, timestamp)
        for i, (temp, timestamp) in enumerate(run_data):
            assert temp == temperatures[i]
            assert isinstance(timestamp, str)  # SQLite returns timestamp as string

    async def test_get_run_data_empty_run(self, db_manager):
        """Test get_run_data for run with no temperature readings."""
        run_id = await db_manager.create_run(25.0, "heating")
        
        run_data = await db_manager.get_run_data(run_id)
        
        assert run_data == []

    async def test_get_run_summary_basic(self, db_manager):
        """Test basic run summary calculation."""
        run_id = await db_manager.create_run(25.0, "heating")
        temperatures = [20.0, 22.0, 24.0, 26.0, 25.0]
        
        for temp in temperatures:
            await db_manager.record_temperature(run_id, temp)
            
        summary = await db_manager.get_run_summary(run_id)

        assert summary is not None
        assert summary[0] == run_id    # id
        assert summary[3] == 25.0      # target_temperature
        assert summary[4] == "heating" # direction
        assert summary[5] == "main"    # sensor_id (new column)
        assert summary[6] == 20.0      # min_temp
        assert summary[7] == 26.0      # max_temp
        assert summary[8] == 23.4      # avg_temp
        assert summary[9] == 5         # reading_count

    async def test_get_run_summary_empty_run(self, db_manager):
        """Test summary for run with no temperature readings."""
        run_id = await db_manager.create_run(25.0, "heating")

        summary = await db_manager.get_run_summary(run_id)

        assert summary is not None
        assert summary[0] == run_id    # id
        assert summary[3] == 25.0      # target_temperature
        assert summary[4] == "heating" # direction
        assert summary[5] == "main"    # sensor_id (new column)
        assert summary[6] is None      # min_temp
        assert summary[7] is None      # max_temp
        assert summary[8] is None      # avg_temp
        assert summary[9] == 0         # reading_count

    async def test_database_connection_error_handling(self, temp_db_path):
        """Test handling of database connection errors."""
        config = DataRecordingConfig(enabled=True, path="/invalid/path/database.db")
        db = DatabaseManager(config)
        
        with pytest.raises(Exception):
            await db.initialize()

    async def test_get_run_data_no_connection(self, temp_db_path):
        """Test get_run_data when connection is None."""
        config = DataRecordingConfig(enabled=True, path=temp_db_path)
        db = DatabaseManager(config)
        # Don't initialize, so connection remains None
        
        result = await db.get_run_data(1)
        
        assert result == []

    async def test_get_run_summary_no_connection(self, temp_db_path):
        """Test get_run_summary when connection is None."""
        config = DataRecordingConfig(enabled=True, path=temp_db_path)
        db = DatabaseManager(config)
        # Don't initialize, so connection remains None
        
        result = await db.get_run_summary(1)
        
        assert result is None

    async def test_concurrent_temperature_recording(self, db_manager):
        """Test concurrent temperature recording doesn't cause data corruption."""
        run_id = await db_manager.create_run(25.0, "heating")
        
        # Record temperatures concurrently
        tasks = []
        temperatures = list(range(100, 120))  # 20 different temperatures
        
        for temp in temperatures:
            task = asyncio.create_task(db_manager.record_temperature(run_id, float(temp)))
            tasks.append(task)
            
        await asyncio.gather(*tasks)
        
        # Verify all temperatures were recorded
        async with db_manager.connection.execute(
            "SELECT COUNT(*) FROM temperature_logs WHERE run_id = ?",
            (run_id,)
        ) as cursor:
            count = (await cursor.fetchone())[0]
            
        assert count == len(temperatures)

    async def test_temperature_precision(self, db_manager):
        """Test that temperature values maintain precision."""
        run_id = await db_manager.create_run(25.0, "heating")
        precise_temp = 23.456789
        
        await db_manager.record_temperature(run_id, precise_temp)
        
        async with db_manager.connection.execute(
            "SELECT temperature FROM temperature_logs WHERE run_id = ?",
            (run_id,)
        ) as cursor:
            stored_temp = (await cursor.fetchone())[0]
            
        assert stored_temp == precise_temp

    async def test_get_run_summary_with_identical_temperatures(self, db_manager):
        """Test summary calculation when all temperatures are identical."""
        run_id = await db_manager.create_run(25.0, "heating")
        identical_temp = 22.5

        for _ in range(5):
            await db_manager.record_temperature(run_id, identical_temp)

        summary = await db_manager.get_run_summary(run_id)

        assert summary[5] == "main"          # sensor_id (new column)
        assert summary[6] == identical_temp  # min_temp
        assert summary[7] == identical_temp  # max_temp
        assert summary[8] == identical_temp  # avg_temp
        assert summary[9] == 5               # reading_count

    async def test_close_database_connection(self, temp_db_path):
        """Test that database connections are properly closed."""
        config = DataRecordingConfig(enabled=True, path=temp_db_path)
        db = DatabaseManager(config)
        await db.initialize()
        
        # Verify connection works
        async with db.connection.execute("SELECT 1") as cursor:
            result = await cursor.fetchone()
            assert result[0] == 1
            
        await db.close()
        
        # After closing, connection should be None
        assert db.connection is None

    async def test_run_name_generation(self, db_manager):
        """Test that run names are generated with timestamp format."""
        run_id = await db_manager.create_run(25.0, "heating")
        
        async with db_manager.connection.execute(
            "SELECT name FROM runs WHERE id = ?",
            (run_id,)
        ) as cursor:
            run_name = (await cursor.fetchone())[0]
            
        # Run name should be in format YYYYMMDD_HHMMSS
        assert len(run_name) == 15
        assert run_name[8] == '_'
        assert run_name.replace('_', '').isdigit()

    async def test_database_config_disabled(self, temp_db_path):
        """Test DatabaseManager with disabled configuration."""
        config = DataRecordingConfig(enabled=False, path=temp_db_path)
        db = DatabaseManager(config)
        
        assert db.enabled is False
        assert db.config.enabled is False

    async def test_database_path_handling(self, temp_db_path):
        """Test that database path is handled correctly."""
        config = DataRecordingConfig(enabled=True, path=temp_db_path)
        db = DatabaseManager(config)
        
        assert str(db.db_path) == temp_db_path
        assert db.db_path.name.endswith('.db')

    async def test_record_temperature_invalid_run_id(self, db_manager):
        """Test that recording temperature for non-existent run doesn't crash."""
        # This should not raise an exception by default in SQLite
        # Foreign key constraints are not enabled by default
        await db_manager.record_temperature(99999, 25.0)  # Non-existent run_id
        
        # Verify temperature was recorded even with invalid run_id
        async with db_manager.connection.execute(
            "SELECT temperature FROM temperature_logs WHERE run_id = ?",
            (99999,)
        ) as cursor:
            row = await cursor.fetchone()
            
        assert row[0] == 25.0