@echo off
setlocal
title PLAUD Clone - AI Microservice (FastAPI)
echo ========================================================
echo   Memulakan PLAUD Clone AI Microservice (FastAPI)
echo ========================================================

cd /d "%~dp0"

if not defined OLLAMA_FLASH_ATTENTION set "OLLAMA_FLASH_ATTENTION=1"
if not defined OLLAMA_KV_CACHE_TYPE set "OLLAMA_KV_CACHE_TYPE=q4_0"
if not defined OLLAMA_MAX_LOADED_MODELS set "OLLAMA_MAX_LOADED_MODELS=1"
if not defined OLLAMA_NUM_CTX set "OLLAMA_NUM_CTX=4096"
if not defined OLLAMA_TIMEOUT_SECONDS set "OLLAMA_TIMEOUT_SECONDS=900"
if not defined WHISPER_DEVICE set "WHISPER_DEVICE=cpu"
if not defined WHISPER_COMPUTE_TYPE set "WHISPER_COMPUTE_TYPE=int8"

if exist "venv\Scripts\activate.bat" goto ACTIVATE_VENV

echo [1/3] Mencipta virtual environment Python...
where py >nul 2>nul
if %errorlevel% equ 0 (
    py -m venv venv
) else (
    python -m venv venv
)

if not exist "venv\Scripts\activate.bat" (
    echo [ERROR] Gagal mencipta venv. Pastikan Python telah dipasang.
    pause
    exit /b 1
)

:ACTIVATE_VENV
echo [2/3] Mengaktifkan venv dan memeriksa dependencies...
call venv\Scripts\activate.bat 2>nul

".\venv\Scripts\python.exe" -c "import uvicorn, faster_whisper, reportlab, docx" >nul 2>&1
if errorlevel 1 (
    echo Memasang / mengesahkan pakej daripada requirements.txt...
    ".\venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Gagal memasang pakej dependencies.
        pause
        exit /b 1
    )
) else (
    echo [OK] Pakej dependencies telah sedia ada.
)

echo.
echo [3/3] Memulakan pelayan Uvicorn pada http://localhost:8000...
echo Sila pastikan Ollama sedang berjalan dengan model Qwen: ollama run qwen3:4b-instruct-2507-q4_K_M
echo.
".\venv\Scripts\python.exe" -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload

pause
