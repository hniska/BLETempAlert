"""Database management module for temperature monitoring."""

import logging
from pathlib import Path
import aiosqlite
from aiosqlite import Connection as AioConnection
from typing import Optional, List, Tuple
from datetime import datetime
from config_manager import DataRecordingConfig

# Create module-level logger
logger = logging.getLogger(__name__)

class DatabaseManager:
    """Manages database operations for temperature monitoring."""
    
    def __init__(self, config: DataRecordingConfig):
        """Initialize database manager.
        
        Args:
            config: Data recording configuration object
        """
        self.config = config
        self.db_path = Path(config.path)
        self.connection: Optional[AioConnection] = None
        self.enabled = config.enabled
        self.logger = logger  # Assign the module logger to instance
        
    async def initialize(self) -> None:
        """Initialize database connection and schema."""
        try:
            self.logger.debug(f"Creating data directory: {self.db_path.parent}")
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            
            self.logger.debug(f"Connecting to database at: {self.db_path}")
            self.connection = await aiosqlite.connect(self.db_path)
            self.logger.info(f"Successfully connected to database: {self.db_path}")
            
            await self._create_schema()
            
            # Verify database is writable
            await self.connection.execute("PRAGMA journal_mode=WAL")
            await self.connection.commit()
            self.logger.debug("Database initialized and writable")
            
        except Exception as e:
            self.logger.exception(f"Failed to initialize database: {e}")
            if self.connection:
                await self.connection.close()
                self.connection = None
            raise

    async def _create_schema(self) -> None:
        """Create database schema if it doesn't exist."""
        schema = """
        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            start_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            target_temperature REAL,
            direction TEXT,
            sensor_id TEXT DEFAULT 'main'
        );

        CREATE TABLE IF NOT EXISTS temperature_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            temperature REAL,
            sensor_id TEXT DEFAULT 'main',
            FOREIGN KEY (run_id) REFERENCES runs (id)
        );

        CREATE INDEX IF NOT EXISTS idx_temperature_logs_run_id
        ON temperature_logs(run_id);

        CREATE INDEX IF NOT EXISTS idx_temperature_logs_sensor_id
        ON temperature_logs(sensor_id);

        CREATE INDEX IF NOT EXISTS idx_runs_sensor_id
        ON runs(sensor_id);
        """

        try:
            await self.connection.executescript(schema)
            await self.connection.commit()

            # Migrate existing tables if they don't have sensor_id column
            await self._migrate_schema()

            self.logger.info("Database schema initialized successfully")
        except Exception as e:
            self.logger.error(f"Error initializing database schema: {e}")
            raise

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

            # Check if temperature_logs table has sensor_id column
            async with self.connection.execute("PRAGMA table_info(temperature_logs)") as cursor:
                columns = await cursor.fetchall()
                has_sensor_id = any(col[1] == 'sensor_id' for col in columns)

            if not has_sensor_id:
                self.logger.info("Migrating temperature_logs table to add sensor_id column")
                await self.connection.execute(
                    "ALTER TABLE temperature_logs ADD COLUMN sensor_id TEXT DEFAULT 'main'"
                )

            await self.connection.commit()
            self.logger.info("Schema migration completed successfully")

        except Exception as e:
            self.logger.error(f"Error during schema migration: {e}")
            # Don't raise - migration errors shouldn't prevent app from starting
            # Existing databases without migration will continue to work

    async def create_run(self, target_temp: float, direction: str, sensor_id: str = "main") -> int:
        """Create a new monitoring run.

        Args:
            target_temp: Target temperature in Celsius
            direction: Heating or cooling direction
            sensor_id: Sensor identifier (default: "main" for backward compatibility)

        Returns:
            Run ID for the created run
        """
        try:
            run_name = datetime.now().strftime("%Y%m%d_%H%M%S")
            if sensor_id != "main":
                run_name = f"{run_name}_{sensor_id}"

            self.logger.debug(f"Creating new run - Name: {run_name}, Target: {target_temp}°C, Direction: {direction}, Sensor: {sensor_id}")

            async with self.connection.execute(
                """INSERT INTO runs (name, target_temperature, direction, sensor_id)
                   VALUES (?, ?, ?, ?)""",
                (run_name, target_temp, direction, sensor_id)
            ) as cursor:
                await self.connection.commit()
                run_id = cursor.lastrowid
                self.logger.info(f"Created new run with ID: {run_id} for sensor: {sensor_id}")
                return run_id
        except Exception as e:
            self.logger.exception(f"Failed to create run: {e}")
            raise

    async def record_temperature(self, run_id: int, temperature: float, sensor_id: str = "main") -> None:
        """Record a temperature reading.

        Args:
            run_id: Run ID to associate with this reading
            temperature: Temperature value in Celsius
            sensor_id: Sensor identifier (default: "main" for backward compatibility)
        """
        try:
            self.logger.debug(f"Recording temperature for run {run_id}, sensor {sensor_id}: {temperature}°C")
            async with self.connection.execute(
                "INSERT INTO temperature_logs (run_id, temperature, sensor_id) VALUES (?, ?, ?)",
                (run_id, temperature, sensor_id)
            ):
                await self.connection.commit()
                self.logger.debug(f"Successfully recorded temperature {temperature}°C for run {run_id}, sensor {sensor_id}")
        except Exception as e:
            self.logger.exception(f"Failed to record temperature {temperature}°C for run {run_id}, sensor {sensor_id}: {e}")
            raise

    async def get_run_data(self, run_id: int) -> List[Tuple[float, datetime]]:
        """Get all temperature readings for a specific run.
        
        Args:
            run_id: ID of the run to query
            
        Returns:
            List of (temperature, timestamp) tuples
        """
        if self.connection is None:
            self.logger.error("Database connection is not initialized")
            return []
            
        async with self.connection.execute(
            """SELECT temperature, timestamp 
               FROM temperature_logs 
               WHERE run_id = ? 
               ORDER BY timestamp""",
            (run_id,)
        ) as cursor:
            return await cursor.fetchall()

    async def get_run_summary(self, run_id: int) -> Optional[dict]:
        """Get summary statistics for a specific run.
        
        Args:
            run_id: ID of the run to summarize
            
        Returns:
            Dictionary containing run summary statistics or None if connection not available
        """
        if self.connection is None:
            self.logger.error("Database connection is not initialized")
            return None
            
        async with self.connection.execute(
            """SELECT r.*, 
                      MIN(t.temperature) as min_temp,
                      MAX(t.temperature) as max_temp,
                      AVG(t.temperature) as avg_temp,
                      COUNT(t.id) as reading_count
               FROM runs r 
               LEFT JOIN temperature_logs t ON t.run_id = r.id
               WHERE r.id = ?
               GROUP BY r.id""",
            (run_id,)
        ) as cursor:
            return await cursor.fetchone()

    async def close(self) -> None:
        """Close database connection."""
        if self.connection:
            await self.connection.close()
            self.connection = None
