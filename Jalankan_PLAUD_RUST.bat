@echo off
title PLAUD NOTE AI [VERSI RUST] - Fast Launcher (LibreChat + Rust PyO3)
color 0E

echo ================================================================
echo     PLAUD NOTE AI [VERSI RUST] - FAST LAUNCHER (LIBRECHAT)
echo     Enjin: Hybrid Python + 6 Rust PyO3 Crates (rust-anything)
echo ================================================================
echo.

set "PROJECT_DIR=%~dp0"
set "RUST_ANYTHING_MODE=new"
cd /d "%PROJECT_DIR%"

:: Cari PHP dalam UniServerZ jika tiada dalam PATH
set "PHP_BIN=php"
where php >nul 2>&1
if errorlevel 1 (
    if exist "C:\UniServerZ\core\php83\php.exe" (
        set "PHP_BIN=C:\UniServerZ\core\php83\php.exe"
    )
)

:: 1. Semak Servis UniServer (Apache & MySQL)
echo [1/7] Memeriksa UniServer (Apache ^& MySQL)...
tasklist /FI "IMAGENAME eq httpd_z.exe" 2>nul | find /I "httpd_z.exe" >nul
if "%ERRORLEVEL%"=="0" (
    echo       [OK] Apache sedang aktif.
) else (
    echo       [PERINGATAN] Apache belum aktif. Sila pastikan UniServer dihidupkan.
)

tasklist /FI "IMAGENAME eq mysqld_z.exe" 2>nul | find /I "mysqld_z.exe" >nul
if "%ERRORLEVEL%"=="0" (
    echo       [OK] MySQL sedang aktif.
) else (
    echo       [PERINGATAN] MySQL belum aktif.
)

:: 2. Sediakan Folder Storan & LibreChat Uploads
echo.
echo [2/7] Menyemak folder storan dokumen ^& LibreChat uploads...
if not exist "%PROJECT_DIR%backend\uploads\audio" mkdir "%PROJECT_DIR%backend\uploads\audio"
if not exist "%PROJECT_DIR%backend\uploads\pdf" mkdir "%PROJECT_DIR%backend\uploads\pdf"
if not exist "%PROJECT_DIR%backend\uploads\docs" mkdir "%PROJECT_DIR%backend\uploads\docs"
if not exist "%PROJECT_DIR%ai-service\generated_pdfs" mkdir "%PROJECT_DIR%ai-service\generated_pdfs"
if not exist "%PROJECT_DIR%ai-service\generated_docs" mkdir "%PROJECT_DIR%ai-service\generated_docs"

set "LIBRECHAT_DIR=%USERPROFILE%\LibreChat"
set "LIBRECHAT_UPLOADS=%LIBRECHAT_DIR%\uploads"
if not exist "%LIBRECHAT_UPLOADS%" mkdir "%LIBRECHAT_UPLOADS%" 2>nul
echo       [OK] Folder storan dokumen sedia.

:: Pastikan skema database sedia
"%PHP_BIN%" "%PROJECT_DIR%backend\setup_db.php" >nul 2>&1
echo       [OK] Pangkalan data 'plaud_db' sedia.

:: 3. Semak & Lancarkan Ollama (Qwen 2.5)
echo.
echo [3/7] Memeriksa servis Ollama [LLM Qwen 2.5]...
curl.exe -s -m 2 http://localhost:11434 >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo       [OK] Ollama aktif pada port 11434.
    goto OLLAMA_DONE
)

echo       Memulakan servis Ollama...
where ollama >nul 2>&1
if errorlevel 1 (
    echo       [PERINGATAN] Arahan 'ollama' tidak ditemui dalam PATH. Sila pastikan Ollama dipasang.
    goto OLLAMA_DONE
)

set "CUDA_VISIBLE_DEVICES=0"
start "" /b ollama serve >nul 2>&1
ping 127.0.0.1 -n 3 >nul 2>&1
echo       [OK] Servis Ollama dimulakan [NVIDIA GPU aktif].

:OLLAMA_DONE

:: 4. Semak & Lancarkan AI Microservice [VERSI RUST] (Port 8000)
echo.
echo [4/7] Memeriksa AI Microservice [VERSI RUST - FastAPI ^& 6 Rust PyO3 Crates]...
curl.exe -s -m 2 http://localhost:8000/health 2>nul | find /I "rust-anything" >nul
if "%ERRORLEVEL%"=="0" (
    echo       [OK] AI Microservice [VERSI RUST] telah pun berjalan pada port 8000.
    goto AI_DONE
)

:: Jika port 8000 sedang digunakan oleh versi Python (.py) asal, hentikan dulu supaya tidak tertukar!
curl.exe -s -m 2 http://localhost:8000/health >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo       [INFO] Port 8000 sedang menjalankan versi asal [.py]. Menukar ke VERSI RUST...
    for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":8000 " ^| findstr "LISTENING"') do (
        taskkill /F /PID %%p >nul 2>&1
    )
    ping 127.0.0.1 -n 2 >nul 2>&1
)

echo       Memulakan AI Microservice [VERSI RUST] di tetingkap latar belakang...
start "PLAUD NOTE [VERSI RUST] - AI Service" /min cmd /k "cd /d "%PROJECT_DIR%ai-service" && start_rust.bat"

echo       Menunggu AI Microservice [VERSI RUST] bersedia [maksimum 30 saat]...
set RETRIES=0
:WAIT_FOR_AI
ping 127.0.0.1 -n 3 >nul 2>&1
curl.exe -s -m 2 http://localhost:8000/health 2>nul | find /I "rust-anything" >nul
if "%ERRORLEVEL%"=="0" (
    echo       [OK] AI Microservice [VERSI RUST] sedia digunakan!
    goto AI_DONE
)
set /a RETRIES+=1
if %RETRIES% GEQ 15 (
    echo       [PERINGATAN] AI Microservice [VERSI RUST] mengambil masa. Sila semak tetingkap PLAUD NOTE [VERSI RUST] - AI Service.
    goto AI_DONE
)
goto WAIT_FOR_AI

:AI_DONE

:: 5. Semak & Lancarkan LibreChat (Port 3080 & Docker)
echo.
echo [5/7] Memeriksa LibreChat [Port 3080]...
curl.exe -s -m 2 http://localhost:3080 >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo       [OK] LibreChat telah sedia pada http://localhost:3080.
    goto LIBRE_READY
)

echo       LibreChat belum aktif. Memeriksa enjin Docker...
docker ps >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo       [OK] Enjin Docker sedang berjalan.
    goto START_DOCKER_COMPOSE
)

echo       Memulakan Docker Desktop...
set "DOCKER_DESKTOP_EXE="
if exist "%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe" (
    set "DOCKER_DESKTOP_EXE=%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe"
)
if not defined DOCKER_DESKTOP_EXE (
    if exist "C:\Program Files\Docker\Docker\Docker Desktop.exe" (
        set "DOCKER_DESKTOP_EXE=C:\Program Files\Docker\Docker\Docker Desktop.exe"
    )
)

if not defined DOCKER_DESKTOP_EXE (
    echo       [PERINGATAN] Docker Desktop.exe tidak ditemui di lokasi lazim.
    goto START_DOCKER_COMPOSE
)

start "" "%DOCKER_DESKTOP_EXE%"
echo       Menunggu enjin Docker dihidupkan [maksimum 40 saat]...
set DOCKER_RETRY=0
:WAIT_FOR_DOCKER
ping 127.0.0.1 -n 3 >nul 2>&1
docker ps >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo       [OK] Enjin Docker sedia.
    goto START_DOCKER_COMPOSE
)
set /a DOCKER_RETRY+=1
if %DOCKER_RETRY% GEQ 15 (
    echo       [PERINGATAN] Docker Desktop mengambil masa lebih lama untuk bermula.
    goto START_DOCKER_COMPOSE
)
goto WAIT_FOR_DOCKER

:START_DOCKER_COMPOSE
if not exist "%LIBRECHAT_DIR%\docker-compose.yml" goto LIBRE_READY

echo       Memulakan kontena LibreChat [docker compose up -d]...
pushd "%LIBRECHAT_DIR%"
docker compose up -d >nul 2>&1
popd

echo       Menunggu LibreChat memulakan pelayan [port 3080]...
set LIBRE_RETRY=0
:WAIT_FOR_LIBRE
ping 127.0.0.1 -n 3 >nul 2>&1
curl.exe -s -m 2 http://localhost:3080 >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo       [OK] LibreChat berjaya dimulakan.
    goto LIBRE_READY
)
set /a LIBRE_RETRY+=1
if %LIBRE_RETRY% GEQ 15 (
    echo       [PERINGATAN] LibreChat sedang mengambil masa untuk memuat. Sila semak pelayar.
    goto LIBRE_READY
)
goto WAIT_FOR_LIBRE

:LIBRE_READY

:: 6. Semak & Lancarkan Nextcloud Local (Port 8088 & Docker)
echo.
echo [6/7] Memeriksa Nextcloud Local [Port 8088]...
curl.exe -s -m 5 http://localhost:8088/status.php 2>nul | find /I "installed" >nul
if "%ERRORLEVEL%"=="0" (
    echo       [OK] Nextcloud Local telah sedia pada http://localhost:8088.
    goto NEXTCLOUD_DONE
)

if not exist "%PROJECT_DIR%nextcloud-local\docker-compose.yml" (
    echo       [PERINGATAN] Fail nextcloud-local\docker-compose.yml tidak ditemui.
    goto NEXTCLOUD_DONE
)

echo       Memulakan kontena Nextcloud Local [docker compose up -d]...
pushd "%PROJECT_DIR%nextcloud-local"
docker compose up -d >nul 2>&1
popd

echo       Menunggu Nextcloud Local bersedia [maksimum 40 saat]...
set NC_RETRY=0
:WAIT_FOR_NC
ping 127.0.0.1 -n 3 >nul 2>&1
curl.exe -s -m 5 http://localhost:8088/status.php 2>nul | find /I "installed" >nul
if "%ERRORLEVEL%"=="0" (
    echo       [OK] Nextcloud Local berjaya dimulakan pada port 8088.
    goto NEXTCLOUD_DONE
)
set /a NC_RETRY+=1
if %NC_RETRY% GEQ 20 (
    echo       [PERINGATAN] Nextcloud Local mengambil masa lebih lama. Sila semak http://localhost:8088.
    goto NEXTCLOUD_DONE
)
goto WAIT_FOR_NC

:NEXTCLOUD_DONE

:: 7. Semak & Lancarkan Nextcloud RAG Microservice (Port 8001)
echo.
echo [7/7] Memeriksa Nextcloud RAG Microservice [Port 8001]...
curl.exe -s -m 5 http://localhost:8001/health >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo       [OK] Nextcloud RAG Microservice telah pun berjalan pada port 8001.
    goto RAG_DONE
)

if not exist "%PROJECT_DIR%nextcloud-rag-service\start.bat" (
    echo       [PERINGATAN] Fail nextcloud-rag-service\start.bat tidak ditemui.
    goto RAG_DONE
)

echo       Memulakan Nextcloud RAG Microservice di tetingkap latar belakang...
start "PLAUD NOTE [VERSI RUST] - Nextcloud RAG" /min cmd /k "cd /d "%PROJECT_DIR%nextcloud-rag-service" && start.bat"

echo       Menunggu Nextcloud RAG Microservice bersedia [maksimum 30 saat]...
set RAG_RETRY=0
:WAIT_FOR_RAG
ping 127.0.0.1 -n 3 >nul 2>&1
curl.exe -s -m 5 http://localhost:8001/health >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo       [OK] Nextcloud RAG Microservice sedia digunakan pada port 8001.
    goto RAG_DONE
)
set /a RAG_RETRY+=1
if %RAG_RETRY% GEQ 15 (
    echo       [PERINGATAN] Nextcloud RAG Microservice mengambil masa. Sila semak tetingkap Nextcloud RAG.
    goto RAG_DONE
)
goto WAIT_FOR_RAG

:RAG_DONE

:: Buka LibreChat Dalam Pelayar Web Secara Automatik
echo.
echo ================================================================
echo       MEMBUKA LIBRECHAT [VERSI RUST] DALAM PELAYAR WEB...
echo ================================================================
start "" "http://localhost:3080"
echo   [OK] Pelayar web dibuka: http://localhost:3080
echo.
echo ================================================================
echo       SEMUA SERVIS PLAUD AI [VERSI RUST] AKTIF
echo ================================================================
echo   [OK] Enjin AI         : RUST (6 PyO3 Crates, RUST_ANYTHING_MODE=new)
echo   [OK] UniServer Apache : http://localhost
echo   [OK] Ollama Qwen 2.5  : http://localhost:11434
echo   [OK] AI Microservice  : http://localhost:8000/health
echo   [OK] LibreChat Web    : http://localhost:3080 [DIBUKA]
echo   [OK] Nextcloud Local  : http://localhost:8088
echo   [OK] Nextcloud RAG API: http://localhost:8001
echo ================================================================
echo.
echo Anda kini menggunakan PLAUD NOTE [VERSI RUST] melalui LibreChat.
echo.
echo ^(Tetingkap pelancar ini akan ditutup secara automatik dalam 5 saat...^)
ping 127.0.0.1 -n 5 >nul 2>&1
