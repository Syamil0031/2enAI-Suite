@echo off
title Nextcloud Auto-Sync & RAG Service (Port 8001)
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found in %~dp0venv
    pause
    exit /b 1
)

echo Starting Nextcloud Auto-Sync & RAG Service on http://0.0.0.0:8001 ...
"venv\Scripts\python.exe" -m uvicorn app:app --host 0.0.0.0 --port 8001
pause
