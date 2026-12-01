@echo off
title Nextcloud Auto-Sync & RAG Service (Port 8001)
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found in %~dp0venv
    pause
    exit /b 1
)

if not defined RAG_SERVICE_HOST set "RAG_SERVICE_HOST=127.0.0.1"
echo Starting Nextcloud Auto-Sync & RAG Service on http://%RAG_SERVICE_HOST%:8001 ...
"venv\Scripts\python.exe" -m uvicorn app:app --host %RAG_SERVICE_HOST% --port 8001
pause
