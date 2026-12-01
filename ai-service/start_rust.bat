@echo off
setlocal
color 0E
title PLAUD NOTE [VERSI RUST] - AI Microservice (FastAPI + 6 Rust PyO3 Crates)
echo ================================================================
echo   PLAUD NOTE AI [VERSI RUST - rust-anything PyO3]
echo   6 Rust Crates Aktif (51 Fungsi Teras Deterministik)
echo ================================================================

cd /d "%~dp0"

:: Paksa mod Rust penuh (tiada fallback Python senyap)
set "RUST_ANYTHING_MODE=new"
if not defined OLLAMA_FLASH_ATTENTION set "OLLAMA_FLASH_ATTENTION=1"
if not defined OLLAMA_KV_CACHE_TYPE set "OLLAMA_KV_CACHE_TYPE=q4_0"
if not defined OLLAMA_MAX_LOADED_MODELS set "OLLAMA_MAX_LOADED_MODELS=1"
if not defined OLLAMA_NUM_CTX set "OLLAMA_NUM_CTX=4096"
if not defined OLLAMA_TIMEOUT_SECONDS set "OLLAMA_TIMEOUT_SECONDS=900"
if not defined WHISPER_DEVICE set "WHISPER_DEVICE=cpu"
if not defined WHISPER_COMPUTE_TYPE set "WHISPER_COMPUTE_TYPE=int8"

if exist "venv\Scripts\activate.bat" goto ACTIVATE_VENV

echo [ERROR] Folder venv tidak ditemui di "%~dp0venv".
pause
exit /b 1

:ACTIVATE_VENV
echo [1/3] Mengaktifkan venv dan mengesahkan 6 Rust PyO3 crates...
call venv\Scripts\activate.bat 2>nul

".\venv\Scripts\python.exe" -c "import minutes_core, dialogue_pronouns, topic_actions, transcript_parsers, pipeline_helpers, doc_text_utils; mods=[('minutes_core', minutes_core.extract_explicit_speakers), ('dialogue_pronouns', dialogue_pronouns.repair_truncated_json), ('topic_actions', topic_actions.resolve_named_assignee_in_text), ('transcript_parsers', transcript_parsers.parse_vtt), ('pipeline_helpers', pipeline_helpers.classify_transcript_turn), ('doc_text_utils', doc_text_utils.clean_doc_action_task)]; assert all('built-in' in repr(fn) for _, fn in mods), 'Rust module not loaded!'; print('  [OK] Semua 6 crate Rust PyO3 aktif & terkompil!')"
if errorlevel 1 (
    echo [ERROR] Gagal memuatkan salah satu crate Rust PyO3!
    echo Sila semak dengan: . ..\rust-anything-env.ps1 ^&^& rust-anything build ...
    pause
    exit /b 1
)

echo [2/3] Mengesahkan kebergantungan FastAPI / Whisper / PDF / DOCX...
".\venv\Scripts\python.exe" -c "import uvicorn, faster_whisper, reportlab, docx" >nul 2>&1
if errorlevel 1 (
    echo Memasang pakej daripada requirements.txt...
    ".\venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Gagal memasang pakej dependencies.
        pause
        exit /b 1
    )
) else (
    echo   [OK] Pakej dependencies sedia ada.
)

if not defined AI_SERVICE_HOST set "AI_SERVICE_HOST=127.0.0.1"
echo.
echo [3/3] Memulakan pelayan Uvicorn [VERSI RUST] pada http://%AI_SERVICE_HOST%:8000...
echo       Mod: RUST_ANYTHING_MODE=new (Rust Aktif)
echo.
".\venv\Scripts\python.exe" -m uvicorn main:app --host %AI_SERVICE_HOST% --port 8000 --reload

pause
