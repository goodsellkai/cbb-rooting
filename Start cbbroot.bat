@echo off
title cbbroot
REM Double-click this to build a small copy of the site and open it in your browser.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Could not find .venv. Run these once from this folder:
    echo     python -m venv .venv
    echo     .venv\Scripts\python -m pip install -e .
    echo.
    pause
    exit /b 1
)

echo Building the site and serving it on http://127.0.0.1:8000
echo The first run compiles the simulation and takes a few minutes.
echo.
echo Keep this window open while using the site. Press Ctrl+C to stop.
echo.

REM Open the browser once the build has had time to finish.
start "" /min cmd /c "timeout /t 90 /nobreak >nul & start http://127.0.0.1:8000"

".venv\Scripts\python.exe" -m cbbroot.cli serve --port 8000 --sims 20000

echo.
echo Server stopped.
pause
