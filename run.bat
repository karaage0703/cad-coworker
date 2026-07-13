@echo off
rem cad-coworker launcher for Windows (double-click or run from cmd)
rem Usage: run.bat [--port 9000] [--host 127.0.0.1] [--reload]
setlocal
cd /d "%~dp0"

where uv >nul 2>nul
if errorlevel 1 (
    echo error: uv is required: https://docs.astral.sh/uv/getting-started/installation/
    pause
    exit /b 1
)

rem Sync every launch so a stale or half-built .venv gets repaired.
rem Python 3.12 is pinned because cadquery-ocp only ships cp312/cp313 wheels.
uv sync --python 3.12
if errorlevel 1 (
    echo error: uv sync failed
    pause
    exit /b 1
)

uv run --no-sync cad-coworker --open-browser %*
