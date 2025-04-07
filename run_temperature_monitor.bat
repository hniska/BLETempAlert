@echo off
cd c:\Users\User\applikationer\BLETempAlertWeb
call .venv\Scripts\activate

rem Start the application
start /b cmd /c "uv run temperature_monitor.py"

rem Wait for the server to start
timeout /t 2 /nobreak >nul

rem Open the browser
start "" "http://localhost:5001" 