@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Setting up the environment...
    python -m venv .venv || goto :error
    ".venv\Scripts\python.exe" -m pip install -r requirements-kiosk.txt || goto :error
)

if not exist "instance\placement.db" (
    ".venv\Scripts\flask.exe" --app run seed
)

echo Starting DAV Placement Portal at http://127.0.0.1:5000
start "" http://127.0.0.1:5000
".venv\Scripts\python.exe" run.py
goto :eof

:error
echo Setup failed. Install Python 3.11 or newer and try again.
pause
