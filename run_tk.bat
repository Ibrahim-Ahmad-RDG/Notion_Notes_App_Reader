@echo off
rem Launch the Tkinter edition, creating the virtualenv / installing its packages on first run.
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv .venv || goto :error
    ".venv\Scripts\python.exe" -m pip install --upgrade pip || goto :error
)
".venv\Scripts\python.exe" -c "import requests, keyring, truststore, webview" 2>nul || (
    echo Installing packages for the Tkinter edition...
    ".venv\Scripts\python.exe" -m pip install -r requirements-tk.txt || goto :error
)
start "" ".venv\Scripts\pythonw.exe" -m notion_feed_reader.tk_ui
exit /b 0

:error
echo Setup failed. See the messages above.
pause
exit /b 1
