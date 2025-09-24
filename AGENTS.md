# Repository Guidelines

## Project Structure & Module Organization
Core runtime lives in `main.py`, supported by device integrations (`asyncpascodevice.py`, `device_utils.py`) and state/notification managers under the project root. Web-facing routes and UI logic are in `routes.py`, `ui_components.py`, and the `static/` directory (HTML, CSS, JS). Configuration files belong in `config/`, runtime data persists to `data/`, and logs stream into `logs/`. Tests are grouped under `tests/` with dedicated `unit/`, `integration/`, and shared `fixtures/` subfolders; reference `conftest.py` for common setup.

## Build, Test, and Development Commands
Use the Makefile for consistent workflows: `make run` launches the app with required folders, while `make run-test` enables sensor-free development via `--test-mode`. Background operation is handled through `make start`, `make start-test`, and `make stop`; `make status` surfaces running PIDs. For the combined demo UI, rely on `make demo-start`, `make demo-stop`, and `make demo-status`. Direct execution (`python main.py`) remains available when debugging without process wrappers.

## Coding Style & Naming Conventions
Follow the guidance in `coding_style.md`: prefer four-space indentation, readable control flow, and descriptive names that reflect intent (`sensor_session`, not `ss`). Split policy from mechanics—configuration logic belongs in `config_manager.py`, execution in the relevant manager modules. Keep modules boring and explicit; add comments only to capture rationale or tricky external constraints. TODO/FIXME comments should follow the documented format with actionable follow-ups.

## Testing Guidelines
Pytest is the primary framework (see `pytest.ini`). Execute `pytest` before submitting; hardware-dependent checks live under `tests/integration/` and are marked `@pytest.mark.integration`. For CI-friendly runs, execute `pytest -m "not integration"` to skip Bluetooth hardware requirements. Name new tests with `test_*` files and functions, colocated with the module under test, and favour fixtures defined in `tests/fixtures/` or `conftest.py`.

## Commit & Pull Request Guidelines
Recent history uses imperative, Capitalized summaries (`Add comprehensive test suite...`). Keep subject lines under ~72 characters and expand with bulleted context in the body when detailing multi-file work. Reference tickets or TODOs where relevant. Pull requests should outline purpose, notable trade-offs, and include test evidence (`pytest`, `make run-test`) plus screenshots for UI-facing changes. Link issues and tag reviewers familiar with BLE integrations or the web UI when specialized input is needed.
