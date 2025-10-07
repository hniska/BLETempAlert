# BLETempAlertWeb Agent Guidelines

## Build/Run Commands
- `make run` - Create required directories and run the application
- `make run-test` - Run in test mode (no physical sensor needed)
- `make clean` - Remove generated files and cache directories
- `python temperature_monitor.py` - Run the application directly
- `python temperature_monitor.py --test-mode` - Run in test mode
- `uv run` - Use uv to run the python code

## Testing
- Test framework: pytest
- `pytest tests/` - Run all tests
- `pytest tests/test_file.py::test_function` - Run single test
- `pytest -v tests/` - Run tests with verbose output
- `pytest -m "not integration"` - Skip hardware-dependent tests

## Code Style Guidelines
- **Consistency is king** - Follow existing conventions
- **Readability over efficiency** - Prefer readable code
- **Boring is best** - Simple, maintainable code over clever solutions
- **Split implementation from interface** - Separate concerns
- **Variable naming**: Semantic, descriptive names with units (timeoutSec, lengthMeter)
- **Constants**: All literals assigned to constants (except 0, 1, -1, "")
- **Error handling**: Fail fast, report actionable errors
- **Testing**: Small targeted test cases, no complex test logic
- **Comments**: Use sparingly, code should be self-documenting
- **TODO format**: `TODO[(Context)]: <Action> by/when <Deadline Condition>`
- **FIXME**: Stronger TODOs that block merges, must be addressed

## Project Structure
- Web-based temperature monitoring application using PASCO BLE sensors
- Configuration via TOML files in config/ directory
- Database: SQLite for temperature data storage
- Key components: BLE device management, data logging, notifications
- Verification:
  - ✅ make start-test - Starts server in background
  - ✅ make status - Shows server is running
  - ✅ make stop - Stops the server
  - ✅ Server responds to HTTP requests on port 5001
- to start and stop the test version use the make targets use the make targets, make start-test and make stop