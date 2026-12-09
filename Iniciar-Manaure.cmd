@echo off
cd /d "%~dp0"
powershell -NoProfile -Command "try { Invoke-WebRequest 'http://127.0.0.1:8765/' -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 start "Manaure Network" /min python -u server.py
timeout /t 2 /nobreak >nul
start "" http://127.0.0.1:8765/
