Set WshShell = CreateObject("WScript.Shell")
AppPath = "c:\Users\User\applikationer\BLETempAlertWeb"
WshShell.CurrentDirectory = AppPath
WshShell.Run "cmd /c cd " & AppPath & " && call .venv\Scripts\activate && uv run temperature_monitor.py", 0, False

' Wait a moment for the server to start
WScript.Sleep 2000 ' 2 seconds
' Open the browser to the application URL
WshShell.Run "http://localhost:5001", 1, False 