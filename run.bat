@echo off
rem Launch the Notion DW Release Notes Reader, creating the virtualenv on first run.
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv .venv || goto :error
    ".venv\Scripts\python.exe" -m pip install --upgrade pip || goto :error
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :error
)
start "" ".venv\Scripts\pythonw.exe" -m notion_feed_reader
exit /b 0

:error
echo Setup failed. See the messages above.
pause
exit /b 1
