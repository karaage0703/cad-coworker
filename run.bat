@echo off
rem cad-coworker launcher for Windows (double-click or run from cmd)
rem Usage: run.bat [--port 9000] [--host 127.0.0.1] [--reload]
rem Note: use the space-separated form "--port 9000" (not "--port=9000")
rem so the launcher can open the browser at the right URL.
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

rem Pick up "--port <n>" so the browser URL matches the server port.
set "PORT=8765"
set "PREV="
for %%a in (%*) do (
    if defined PREV set "PORT=%%a" & set "PREV="
    if "%%a"=="--port" set "PREV=1"
)

echo Starting cad-coworker at http://127.0.0.1:%PORT%/ ...
rem Open the browser once the server actually responds (max ~30s).
start "" /b powershell -NoProfile -Command ^
    "for($i=0;$i -lt 60;$i++){try{Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:%PORT%/' -TimeoutSec 1|Out-Null;Start-Process 'http://127.0.0.1:%PORT%/';exit}catch{Start-Sleep -Milliseconds 500}}"

uv run --no-sync cad-coworker %*
