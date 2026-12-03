@echo off
rem Wenlan literature platform launcher (called by Windows Scheduled Task)
cd /d "%~dp0backend"
"%~dp0.venv\Scripts\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 >> "%~dp0logs\server.log" 2>&1
