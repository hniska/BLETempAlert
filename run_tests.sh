#!/bin/bash
# Test runner script with helpful options

set -e

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Print colored message
print_msg() {
    echo -e "${BLUE}==>${NC} $1"
}

print_success() {
    echo -e "${GREEN}✓${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}⚠${NC} $1"
}

print_error() {
    echo -e "${RED}✗${NC} $1"
}

# Show usage
show_usage() {
    cat << EOF
Usage: ./run_tests.sh [OPTIONS]

Test runner for BLETempAlertWeb

OPTIONS:
    all             Run all tests (unit + e2e)
    unit            Run only unit tests (fast, no server)
    e2e             Run only end-to-end tests (requires server)
    monitoring      Run only monitoring & notification tests
    coverage        Run tests with coverage report
    quick           Run fast unit tests only
    watch           Run tests in watch mode (re-run on file change)
    clean           Clean up test artifacts (databases, cache, etc.)

EXAMPLES:
    ./run_tests.sh unit           # Run unit tests
    ./run_tests.sh e2e            # Run e2e tests
    ./run_tests.sh coverage       # Run with coverage
    ./run_tests.sh clean          # Clean up artifacts

EOF
}

# Clean up test artifacts
clean_artifacts() {
    print_msg "Cleaning test artifacts..."

    # Remove pytest cache
    if [ -d ".pytest_cache" ]; then
        rm -rf .pytest_cache
        print_success "Removed .pytest_cache"
    fi

    # Remove Python cache
    find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    print_success "Removed __pycache__ directories"

    # Remove coverage files
    if [ -f ".coverage" ]; then
        rm .coverage
        print_success "Removed .coverage"
    fi

    if [ -d "htmlcov" ]; then
        rm -rf htmlcov
        print_success "Removed htmlcov/"
    fi

    # Stop any running test servers
    make stop 2>/dev/null || true
    print_success "Stopped test servers"

    print_success "Cleanup complete"
}

# Run unit tests
run_unit_tests() {
    print_msg "Running unit tests..."
    pytest tests/unit/ -v "$@"
}

# Run e2e tests
run_e2e_tests() {
    print_msg "Running end-to-end tests..."
    print_warning "E2E tests will start/stop the server automatically"
    pytest tests/e2e/ -v "$@"
}

# Run all tests
run_all_tests() {
    print_msg "Running all tests..."
    pytest tests/ -v "$@"
}

# Run monitoring tests specifically
run_monitoring_tests() {
    print_msg "Running monitoring and notification tests..."
    pytest tests/unit/test_monitoring_notifications.py tests/e2e/test_monitoring_and_notifications.py -v "$@"
}

# Run with coverage
run_with_coverage() {
    print_msg "Running tests with coverage..."
    pytest tests/ --cov=. --cov-report=html --cov-report=term-missing -v
    print_success "Coverage report generated in htmlcov/"

    # Try to open coverage report
    if command -v xdg-open &> /dev/null; then
        print_msg "Opening coverage report..."
        xdg-open htmlcov/index.html 2>/dev/null || true
    elif command -v open &> /dev/null; then
        print_msg "Opening coverage report..."
        open htmlcov/index.html 2>/dev/null || true
    fi
}

# Run in watch mode
run_watch_mode() {
    print_msg "Running tests in watch mode..."
    print_warning "Tests will re-run when files change"
    print_warning "Press Ctrl+C to stop"

    if ! command -v pytest-watch &> /dev/null; then
        print_error "pytest-watch not installed"
        print_msg "Install with: pip install pytest-watch"
        exit 1
    fi

    pytest-watch tests/ -v
}

# Main logic
case "${1:-help}" in
    all)
        run_all_tests "${@:2}"
        ;;
    unit)
        run_unit_tests "${@:2}"
        ;;
    e2e)
        run_e2e_tests "${@:2}"
        ;;
    monitoring)
        run_monitoring_tests "${@:2}"
        ;;
    coverage)
        run_with_coverage
        ;;
    quick)
        print_msg "Running quick unit tests..."
        pytest tests/unit/ -v -x "${@:2}"  # -x stops on first failure
        ;;
    watch)
        run_watch_mode
        ;;
    clean)
        clean_artifacts
        ;;
    help|--help|-h)
        show_usage
        ;;
    *)
        print_error "Unknown option: $1"
        echo
        show_usage
        exit 1
        ;;
esac
