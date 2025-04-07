Set WshShell = CreateObject("WScript.Shell")
AppPath = "c:\Users\User\applikationer\BLETempAlertWeb"
WshShell.CurrentDirectory = AppPath
WshShell.Run "cmd /c cd " & AppPath & " && call .venv\Scripts\activate && uv run temperature_monitor.py", 0, False 