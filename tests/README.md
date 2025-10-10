# Testing Guide

This directory contains comprehensive tests for the BLETempAlertWeb application.

## Test Structure

```
tests/
├── unit/                          # Unit tests (fast, no external dependencies)
│   ├── test_config_manager.py     # Configuration management tests
│   ├── test_database_manager.py   # Database operations tests
│   ├── test_multi_sensor_state.py # Multi-sensor state tests
│   └── test_monitoring_notifications.py  # Monitoring & notification logic tests
├── e2e/                           # End-to-end tests (require running server)
│   ├── test_multi_sensor_workflow.py      # Multi-sensor UI workflow tests
│   └── test_monitoring_and_notifications.py  # Full monitoring workflow tests
└── conftest.py                    # Shared test fixtures
```

## Running Tests

### Quick Start

```bash
# Run all unit tests (fast, no server required)
pytest tests/unit/ -v

# Run all end-to-end tests (requires server)
pytest tests/e2e/ -v

# Run specific test file
pytest tests/unit/test_monitoring_notifications.py -v

# Run with output (see print statements)
pytest tests/unit/test_monitoring_notifications.py -v -s

# Run specific test
pytest tests/unit/test_monitoring_notifications.py::TestMonitoringLoop::test_monitoring_reads_temperature -v
```

### Unit Tests

Unit tests are fast and don't require a running server. They test individual components in isolation using mocks.

```bash
# Run all unit tests
pytest tests/unit/ -v

# Run only monitoring tests
pytest tests/unit/test_monitoring_notifications.py -v

# Run only database tests
pytest tests/unit/test_database_manager.py -v
```

**Unit tests cover:**
- Monitoring loop logic
- Notification triggering conditions
- Database logging
- Error handling
- State management
- Configuration loading

### End-to-End Tests

E2E tests require a running test server and test the full application workflow using Playwright for browser automation.

```bash
# Install Playwright browsers (first time only)
python -m playwright install chromium --with-deps

# Run all e2e tests (will start/stop server automatically)
make test-e2e

# Or run directly with pytest
pytest tests/e2e/ -v -m e2e

# Run only monitoring e2e tests
pytest tests/e2e/test_monitoring_and_notifications.py -v

# Run only UI workflow tests (Playwright)
pytest tests/e2e/test_multi_sensor_workflow.py -v

# Run with visible browser (for debugging)
pytest tests/e2e/ -v --headed
```

**E2E tests cover:**
- Temperature monitoring with simulated devices
- SSE (Server-Sent Events) updates
- HTMX interactions and UI updates
- Browser alerts and notifications
- Database persistence
- Complete user workflows
- Error scenarios

**Playwright Configuration:**
- Tests run in headless Chromium by default
- Traces, screenshots, and videos captured only on failure
- Artifacts saved to `test-results/` directory
- Test mode enabled via `?test=1` query parameter for deterministic behavior

### Running Specific Test Categories

```bash
# Run only tests marked as 'e2e'
pytest -m e2e -v

# Run all tests except e2e
pytest -m "not e2e" -v

# Run with coverage report
pytest --cov=. --cov-report=html tests/unit/
```

## Test Descriptions

### Unit Tests: `test_monitoring_notifications.py`

#### TestMonitoringLoop
- `test_monitoring_reads_temperature`: Verifies temperature is read from device
- `test_monitoring_updates_state`: Verifies state is updated with new readings
- `test_monitoring_logs_to_database`: Verifies temperatures are logged
- `test_monitoring_handles_read_errors`: Verifies error handling

#### TestNotificationLogic
- `test_notification_sent_when_target_reached`: Verifies notification when target reached
- `test_notification_not_sent_when_disabled`: Verifies no notification when disabled
- `test_notification_priority_levels`: Verifies correct priority levels used
- `test_notification_cooldown_prevents_spam`: Verifies cooldown prevents spam

#### TestNotificationManager
- `test_send_notification_when_enabled`: Verifies notification sending
- `test_send_notification_when_disabled`: Verifies disabled state respected
- `test_notification_includes_correct_headers`: Verifies HTTP headers
- `test_notification_handles_network_errors`: Verifies error handling

#### TestUIAlerts
- `test_ui_alert_set_on_target_reached`: Verifies UI alerts are triggered
- `test_ui_alert_includes_audio_id`: Verifies alert contains audio reference

### E2E Tests: `test_monitoring_and_notifications.py`

#### TestSingleSensorMonitoring
- `test_single_sensor_monitoring_produces_updates`: Verifies SSE temperature updates
- `test_monitoring_updates_database`: Verifies database logging during monitoring

#### TestNotificationSystem
- `test_notifications_sent_when_enabled`: Verifies notifications sent when enabled
- `test_notifications_not_sent_when_disabled`: Verifies notifications NOT sent when disabled

#### TestMultiSensorMonitoring
- `test_multi_sensor_monitoring_produces_updates`: Verifies multi-sensor SSE updates
- `test_multi_sensor_notifications_per_sensor`: Verifies per-sensor notifications

#### TestMonitoringErrorHandling
- `test_monitoring_handles_disconnection_gracefully`: Verifies graceful error handling
- `test_monitoring_without_target_temp_works`: Verifies monitoring works without target

#### TestCompleteWorkflow
- `test_complete_single_sensor_workflow_with_notifications`: Complete end-to-end test

### E2E Tests: `test_multi_sensor_workflow.py`

#### TestMultiSensorButtons
Tests all button functionality and visual feedback for multi-sensor mode.

#### TestMultiSensorErrorScenarios
Tests error handling and edge cases.

## Test Fixtures

### Provided by `conftest.py`

- `temp_db_path`: Temporary database file
- `db_manager`: DatabaseManager instance with temp DB
- `temp_config_dir`: Temporary config directory
- `sample_config_dict`: Sample configuration
- `config_manager`: ConfigManager with temp config
- `mock_pasco_device`: Single mock device
- `mock_device_list`: List of mock devices
- `mock_http_client`: Mock HTTP client for notifications

### Provided by test files

- `test_server`: Starts/stops test server (e2e tests)
- `mock_notification_client`: Intercepts ntfy notifications (e2e tests)
- `mock_state`: Mock state object (unit tests)
- `ntfy_config`: Test ntfy configuration (unit tests)
- `notification_manager`: NotificationManager instance (unit tests)

## Writing New Tests

### Unit Test Template

```python
@pytest.mark.asyncio
async def test_my_feature(mock_state):
    """Test description."""
    # Arrange
    mock_state.some_value = 42

    # Act
    with patch('module.state', mock_state):
        result = await my_function()

    # Assert
    assert result == expected_value
```

### E2E Test Template

```python
@pytest.mark.asyncio
async def test_my_workflow(test_server):
    """Test description."""
    base_url = test_server

    async with httpx.AsyncClient(timeout=30.0) as client:
        # Perform actions
        response = await client.post(f"{base_url}/endpoint")
        assert response.status_code == 200

        # Verify results
        assert "expected" in response.text
```

## Continuous Integration

Tests can be run in CI/CD pipelines:

```yaml
# Example GitHub Actions
- name: Run unit tests
  run: pytest tests/unit/ -v

- name: Run e2e tests
  run: pytest tests/e2e/ -v
```

## Debugging Tests

### View test output
```bash
pytest -v -s
```

### Run with debugger
```bash
pytest --pdb
```

### See full tracebacks
```bash
pytest --tb=long
```

### Run only failed tests from last run
```bash
pytest --lf
```

## Test Coverage

Generate coverage report:

```bash
# HTML report
pytest --cov=. --cov-report=html tests/

# Terminal report
pytest --cov=. --cov-report=term-missing tests/

# View HTML report
xdg-open htmlcov/index.html  # Linux
open htmlcov/index.html      # macOS
```

## Known Issues

1. **E2E tests may be slow**: They start/stop the server and wait for real timeouts
2. **Port conflicts**: If port 5001 is in use, tests will fail
3. **Database locking**: Multiple parallel test runs may cause SQLite locking issues

## Troubleshooting

### Server won't start in e2e tests
```bash
# Check if port is in use
lsof -i :5001

# Stop any existing servers
make stop

# Try running tests again
pytest tests/e2e/ -v
```

### Import errors
```bash
# Make sure you're in the project root
cd /home/hniska/stash.tail-f.com/BLETempAlertWeb

# Install dependencies
uv sync
```

### Tests timeout
```bash
# Increase timeout in pytest.ini or pass timeout argument
pytest --timeout=600 tests/e2e/
```

## Best Practices

1. **Keep unit tests fast**: Mock external dependencies
2. **Use descriptive test names**: Name should describe what is being tested
3. **Follow AAA pattern**: Arrange, Act, Assert
4. **Test one thing per test**: Each test should verify one behavior
5. **Use fixtures**: Share setup code via fixtures
6. **Clean up resources**: Use fixtures with teardown or context managers
7. **Test edge cases**: Test error conditions, boundary values, etc.
8. **Keep tests independent**: Tests should not depend on execution order
