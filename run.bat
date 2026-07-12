@echo off
rem cad-coworker launcher for Windows (double-click or run from cmd)
rem Usage: run.bat [--port 8765] [--host 127.0.0.1] [--reload]
setlocal
cd /d "%~dp0"

where uv >nul 2>nul
if errorlevel 1 (
    echo error: uv is required: https://docs.astral.sh/uv/getting-started/installation/
    pause
    exit /b 1
)

if not exist ".venv" (
    echo Setting up environment...
    uv sync
    if errorlevel 1 (
        echo error: uv sync failed
        pause
        exit /b 1
    )
)

rem Browser opens the default port; pass --port to change the server port
echo Starting cad-coworker at http://127.0.0.1:8765/ ...
start "" http://127.0.0.1:8765/
uv run --no-sync cad-coworker %*
