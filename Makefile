.PHONY: run run-test start start-test stop status clean help demo-start demo-stop demo-status test test-unit test-integration test-e2e test-root test-fast test-full

# PID file for process management
PID_FILE = temp_monitor.pid
LOG_FILE = temp_monitor.log
PYTHON = /home/hniska/stash.tail-f.com/BLETempAlertWeb/venv/bin/python

# Demo PID file for unified demo
DEMO_PID_FILE = unified_demo.pid
DEMO_LOG_FILE = unified_demo.log

# Show help message
help:
	@echo "Available targets:"
	@echo "  run          - Create required directories and run the application (foreground)"
	@echo "  run-test     - Run in test mode (foreground, no physical sensor needed)"
	@echo "  start        - Start the application in background"
	@echo "  start-test   - Start in test mode in background"
	@echo "  stop         - Stop the background application"
	@echo "  status       - Check if application is running"
	@echo "  clean        - Remove generated files and cache directories"
	@echo "  demo-start   - Start the unified demo in test mode (background, with Mock sensors)"
	@echo "  demo-stop    - Stop the unified demo"
	@echo "  demo-status  - Check if unified demo is running"
	@echo ""
	@echo "Test targets:"
	@echo "  test         - Run all tests (alias for test-full)"
	@echo "  test-unit    - Run unit tests only (tests/unit/)"
	@echo "  test-integration - Run integration tests only (tests/integration/)"
	@echo "  test-e2e     - Run Playwright end-to-end tests (tests/e2e/)"
	@echo "  test-root    - Run root-level tests (tests/*.py)"
	@echo "  test-fast    - Run unit tests only (no E2E, quick feedback)"
	@echo "  test-full    - Run all tests including E2E (comprehensive)"
	@echo "  playwright-install - Install Playwright browsers"
	@echo ""
	@echo "  help         - Show this help message"

# Create required directories and run the application (foreground)
run:
	mkdir -p data logs
	$(PYTHON) main.py

# Run with test mode (foreground, no physical sensor needed)
run-test:
	mkdir -p data logs
	$(PYTHON) main.py --test-mode

# Start the application in background
start:
	@if [ -f $(PID_FILE) ]; then \
		echo "Application may already be running (PID file exists)"; \
		echo "Use 'make stop' first or 'make status' to check"; \
		exit 1; \
	fi
	mkdir -p data logs
	nohup $(PYTHON) main.py > $(LOG_FILE) 2>&1 & echo $$! > $(PID_FILE)
	@echo "Temperature monitor started in background (PID: $$(cat $(PID_FILE)))"
	@echo "Log file: $(LOG_FILE)"
	@echo "Use 'make stop' to stop or 'make status' to check status"

# Start in test mode in background
start-test:
	@if [ -f $(PID_FILE) ]; then \
		echo "Application may already be running (PID file exists)"; \
		echo "Use 'make stop' first or 'make status' to check"; \
		exit 1; \
	fi
	mkdir -p data logs
	nohup $(PYTHON) main.py --test-mode > $(LOG_FILE) 2>&1 & echo $$! > $(PID_FILE)
	@echo "Temperature monitor started in test mode (PID: $$(cat $(PID_FILE)))"
	@echo "Log file: $(LOG_FILE)"
	@echo "Use 'make stop' to stop or 'make status' to check status"

# Stop the background application
stop:
	@if [ ! -f $(PID_FILE) ]; then \
		echo "No PID file found. Application may not be running."; \
		exit 1; \
	fi
	@PID=$$(cat $(PID_FILE)); \
	if kill -0 $$PID 2>/dev/null; then \
		echo "Stopping temperature monitor (PID: $$PID)"; \
		kill $$PID; \
		sleep 2; \
		if kill -0 $$PID 2>/dev/null; then \
			echo "Process still running, forcing termination"; \
			kill -9 $$PID; \
		fi; \
		echo "Temperature monitor stopped"; \
	else \
		echo "Process with PID $$PID is not running"; \
	fi
	rm -f $(PID_FILE)

# Check if application is running
status:
	@if [ ! -f $(PID_FILE) ]; then \
		echo "No PID file found. Application is not running."; \
		exit 1; \
	fi
	@PID=$$(cat $(PID_FILE)); \
	if kill -0 $$PID 2>/dev/null; then \
		echo "Temperature monitor is running (PID: $$PID)"; \
		echo "Log file: $(LOG_FILE)"; \
		echo "Use 'make stop' to stop"; \
	else \
		echo "PID file exists but process $$PID is not running"; \
		echo "Cleaning up stale PID file"; \
		rm -f $(PID_FILE); \
	fi

# Clean generated files and directories
clean:
	@make stop 2>/dev/null || true
	rm -rf data/* logs/*
	rm -f $(PID_FILE) $(LOG_FILE)
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	@echo "Cleaned up files and stopped any running processes"

# Start the unified demo in background
demo-start:
	@if [ -f $(DEMO_PID_FILE) ]; then \
		echo "Unified demo may already be running (PID file exists)"; \
		echo "Use 'make demo-stop' first or 'make demo-status' to check"; \
		exit 1; \
	fi
	nohup $(PYTHON) unified_demo.py --test-mode > $(DEMO_LOG_FILE) 2>&1 & echo $$! > $(DEMO_PID_FILE)
	@echo "Unified demo started in test mode (PID: $$(cat $(DEMO_PID_FILE)))"
	@echo "Server URL: http://localhost:8000"
	@echo "Log file: $(DEMO_LOG_FILE)"
	@echo "Use 'make demo-stop' to stop or 'make demo-status' to check status"

# Stop the unified demo
demo-stop:
	@if [ ! -f $(DEMO_PID_FILE) ]; then \
		echo "No demo PID file found. Demo may not be running."; \
		exit 1; \
	fi
	@PID=$$(cat $(DEMO_PID_FILE)); \
	if kill -0 $$PID 2>/dev/null; then \
		echo "Stopping unified demo (PID: $$PID)"; \
		kill $$PID; \
		sleep 2; \
		if kill -0 $$PID 2>/dev/null; then \
			echo "Process still running, forcing termination"; \
			kill -9 $$PID; \
		fi; \
		echo "Unified demo stopped"; \
	else \
		echo "Process with PID $$PID is not running"; \
	fi
	rm -f $(DEMO_PID_FILE)

# Check if unified demo is running
demo-status:
	@if [ ! -f $(DEMO_PID_FILE) ]; then \
		echo "No demo PID file found. Demo is not running."; \
		exit 1; \
	fi
	@PID=$$(cat $(DEMO_PID_FILE)); \
	if kill -0 $$PID 2>/dev/null; then \
		echo "Unified demo is running (PID: $$PID)"; \
		echo "Server URL: http://localhost:8000"; \
		echo "Log file: $(DEMO_LOG_FILE)"; \
		echo "Use 'make demo-stop' to stop"; \
	else \
		echo "PID file exists but process $$PID is not running"; \
		echo "Cleaning up stale PID file"; \
		rm -f $(DEMO_PID_FILE); \
	fi

# Test targets
test: test-full

# Run unit tests only
test-unit:
	@echo "Running unit tests..."
	$(PYTHON) -m pytest tests/unit/ -v

# Run integration tests only
test-integration:
	@echo "Running integration tests..."
	@if [ -n "$$(find tests/integration -name 'test_*.py' 2>/dev/null)" ]; then \
		$(PYTHON) -m pytest tests/integration/ -v; \
	else \
		echo "No integration tests found in tests/integration/"; \
	fi

# Run Playwright end-to-end tests
test-e2e:
	@echo "Installing Playwright browsers if needed..."
	@$(PYTHON) -m playwright install chromium || true
	@echo "Running end-to-end tests (server managed by fixtures)..."
	$(PYTHON) -m pytest tests/e2e/ -v -m e2e

# Run root-level tests
test-root:
	@echo "Running root-level tests..."
	$(PYTHON) -m pytest tests/test_*.py -v

# Quick test run (unit tests only, no E2E)
test-fast:
	@echo "Running quick tests (unit tests only)..."
	$(PYTHON) -m pytest tests/unit/ -v -m "not e2e"

# Comprehensive test run (all tests including E2E)
test-full: playwright-install
	@echo "Running all tests..."
	$(PYTHON) -m pytest tests/ -v

# Install Playwright browsers
playwright-install:
	@echo "Installing Playwright browsers..."
	$(PYTHON) -m playwright install chromium
