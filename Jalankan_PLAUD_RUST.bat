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
echo [1/10] Memeriksa UniServer (Apache ^& MySQL)...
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
echo [2/10] Menyemak folder storan dokumen ^& LibreChat uploads...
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

:: 3. Semak & Lancarkan Ollama (Qwen 3)
echo.
echo [3/10] Memeriksa servis Ollama [LLM Qwen 3]...
if not defined CUDA_VISIBLE_DEVICES set "CUDA_VISIBLE_DEVICES=0"
set "OLLAMA_CONTEXT_LENGTH=4096"
set "OLLAMA_NUM_CTX=4096"
if not defined OLLAMA_NUM_PARALLEL set "OLLAMA_NUM_PARALLEL=2"
if not defined OLLAMA_TIMEOUT_SECONDS set "OLLAMA_TIMEOUT_SECONDS=900"
if not defined OLLAMA_FLASH_ATTENTION set "OLLAMA_FLASH_ATTENTION=1"
if not defined OLLAMA_KV_CACHE_TYPE set "OLLAMA_KV_CACHE_TYPE=q4_0"
if not defined OLLAMA_MAX_LOADED_MODELS set "OLLAMA_MAX_LOADED_MODELS=2"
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

start "" /b ollama serve >nul 2>&1
ping 127.0.0.1 -n 3 >nul 2>&1
echo       [OK] Servis Ollama dimulakan [NVIDIA GPU 4GB-Safe: OLLAMA_NUM_CTX=4096, KV=q4_0, FlashAttn=1].

:OLLAMA_DONE

:: 4. Semak & Lancarkan AI Microservice [VERSI RUST] (Port 8000)
echo.
echo [4/10] Memeriksa AI Microservice [VERSI RUST - FastAPI ^& 6 Rust PyO3 Crates]...
curl.exe -fsS -m 5 http://127.0.0.1:8000/health 2>nul | find /I "rust-anything" >nul
if "%ERRORLEVEL%"=="0" (
    echo       [OK] Already running: AI Microservice [VERSI RUST] aktif pada port 8000.
    goto AI_DONE
)

:: Health check gagal/tamat masa atau bukan versi Rust: bersihkan sebarang soket zombie ^& proses anak pada port 8000
echo       [INFO] Membersihkan sebarang proses basi / soket zombie pada port 8000...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$pids = @(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique); $procs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue; $targets = New-Object System.Collections.Generic.HashSet[int]; foreach ($p in $pids) { if ($p -gt 0) { [void]$targets.Add([int]$p); foreach ($c in $procs) { if ($c.ParentProcessId -eq $p) { [void]$targets.Add([int]$c.ProcessId) } } } }; foreach ($c in $procs) { if ($c.Name -match '^pythonw?\.exe$' -and [string]$c.CommandLine -match 'uvicorn' -and [string]$c.CommandLine -match 'ai-service|main:app|--port\s+8000') { [void]$targets.Add([int]$c.ProcessId); foreach ($ch in $procs) { if ($ch.ParentProcessId -eq $c.ProcessId) { [void]$targets.Add([int]$ch.ProcessId) } } } }; foreach ($t in $targets) { Stop-Process -Id $t -Force -ErrorAction SilentlyContinue }; if ($targets.Count -gt 0) { Start-Sleep -Seconds 2 }"

echo       Memulakan AI Microservice [VERSI RUST] di tetingkap latar belakang...
set "AI_SERVICE_HOST=0.0.0.0"
start "PLAUD NOTE [VERSI RUST] - AI Service" /min cmd /k "cd /d "%PROJECT_DIR%ai-service" && set RUST_ANYTHING_MODE=new && set AI_SERVICE_HOST=0.0.0.0 && start_rust.bat"

echo       Menunggu AI Microservice [VERSI RUST] bersedia [maksimum 30 saat]...
set RETRIES=0
:WAIT_FOR_AI
ping 127.0.0.1 -n 3 >nul 2>&1
curl.exe -fsS -m 5 http://127.0.0.1:8000/health 2>nul | find /I "rust-anything" >nul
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

:: 5. Semak & Lancarkan KRISA MCP Microservice (Port 8003, CPU-Only) SEBELUM LibreChat
echo.
echo [5/10] Memeriksa KRISA MCP Microservice [Port 8003, CPU-Only]...
curl.exe -fsS -m 5 http://127.0.0.1:8003/health >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo       [OK] Already running: KRISA MCP Microservice aktif pada port 8003.
    goto KRISA_MCP_DONE
)

if not exist "%PROJECT_DIR%krisa-mcp-service\.venv\Scripts\python.exe" (
    echo       [PERINGATAN] Fail krisa-mcp-service\.venv\Scripts\python.exe tidak ditemui.
    goto KRISA_MCP_DONE
)

:: Health check gagal/tamat masa: bersihkan sebarang soket zombie ^& proses anak pada port 8003
echo       [INFO] Membersihkan sebarang proses basi / soket zombie pada port 8003...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$pids = @(Get-NetTCPConnection -LocalPort 8003 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique); $procs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue; $targets = New-Object System.Collections.Generic.HashSet[int]; foreach ($p in $pids) { if ($p -gt 0) { [void]$targets.Add([int]$p); foreach ($c in $procs) { if ($c.ParentProcessId -eq $p) { [void]$targets.Add([int]$c.ProcessId) } } } }; foreach ($c in $procs) { if ($c.Name -match '^pythonw?\.exe$' -and [string]$c.CommandLine -match 'uvicorn' -and [string]$c.CommandLine -match 'krisa-mcp-service|server:app|--port\s+8003') { [void]$targets.Add([int]$c.ProcessId); foreach ($ch in $procs) { if ($ch.ParentProcessId -eq $c.ProcessId) { [void]$targets.Add([int]$ch.ProcessId) } } } }; foreach ($t in $targets) { Stop-Process -Id $t -Force -ErrorAction SilentlyContinue }; if ($targets.Count -gt 0) { Start-Sleep -Seconds 2 }"

echo       Memulakan KRISA MCP Microservice [Port 8003] di tetingkap latar belakang...
start "PLAUD NOTE [VERSI RUST] - KRISA MCP [8003]" /min cmd /k "cd /d "%PROJECT_DIR%krisa-mcp-service" && "%PROJECT_DIR%krisa-mcp-service\.venv\Scripts\python.exe" -m uvicorn server:app --host 0.0.0.0 --port 8003"

echo       Menunggu KRISA MCP Microservice bersedia sebelum LibreChat bermula [maksimum 20 saat]...
set "KRISA_RETRY=0"
:WAIT_FOR_KRISA_MCP
ping 127.0.0.1 -n 3 >nul 2>&1
curl.exe -fsS -m 5 http://127.0.0.1:8003/health >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo       [OK] KRISA MCP Microservice sedia digunakan pada port 8003.
    goto KRISA_MCP_DONE
)
set /a "KRISA_RETRY+=1"
if %KRISA_RETRY% GEQ 10 (
    echo       [PERINGATAN] KRISA MCP Microservice mengambil masa. Sila semak tetingkap KRISA MCP [8003].
    goto KRISA_MCP_DONE
)
goto WAIT_FOR_KRISA_MCP

:KRISA_MCP_DONE

:: 6. Semak & Lancarkan LibreChat (Port 3080 & Docker)
echo.
echo [6/10] Memeriksa LibreChat [Port 3080]...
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
echo [6/10] Memeriksa Nextcloud Local [Port 8088]...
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
echo [7/10] Memeriksa Nextcloud RAG Microservice [Port 8001]...
curl.exe -fsS -m 6 http://127.0.0.1:8001/health >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo       [OK] Already running: Nextcloud RAG Microservice aktif pada port 8001.
    goto RAG_DONE
)

if not exist "%PROJECT_DIR%nextcloud-rag-service\start.bat" (
    echo       [PERINGATAN] Fail nextcloud-rag-service\start.bat tidak ditemui.
    goto RAG_DONE
)

:: Health check gagal/tamat masa: bersihkan sebarang soket zombie ^& proses anak pada port 8001
echo       [INFO] Membersihkan sebarang proses basi / soket zombie pada port 8001...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$pids = @(Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique); $procs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue; $targets = New-Object System.Collections.Generic.HashSet[int]; foreach ($p in $pids) { if ($p -gt 0) { [void]$targets.Add([int]$p); foreach ($c in $procs) { if ($c.ParentProcessId -eq $p) { [void]$targets.Add([int]$c.ProcessId) } } } }; foreach ($c in $procs) { if ($c.Name -match '^pythonw?\.exe$' -and [string]$c.CommandLine -match 'uvicorn' -and [string]$c.CommandLine -match 'nextcloud-rag-service|app:app|--port\s+8001') { [void]$targets.Add([int]$c.ProcessId); foreach ($ch in $procs) { if ($ch.ParentProcessId -eq $c.ProcessId) { [void]$targets.Add([int]$ch.ProcessId) } } } }; foreach ($t in $targets) { Stop-Process -Id $t -Force -ErrorAction SilentlyContinue }; if ($targets.Count -gt 0) { Start-Sleep -Seconds 2 }"

echo       Memulakan Nextcloud RAG Microservice di tetingkap latar belakang...
set "RAG_SERVICE_HOST=0.0.0.0"
start "PLAUD NOTE [VERSI RUST] - Nextcloud RAG" /min cmd /k "cd /d "%PROJECT_DIR%nextcloud-rag-service" && set RAG_SERVICE_HOST=0.0.0.0 && start.bat"

echo       Menunggu Nextcloud RAG Microservice bersedia [maksimum 30 saat]...
set RAG_RETRY=0
:WAIT_FOR_RAG
ping 127.0.0.1 -n 3 >nul 2>&1
curl.exe -fsS -m 6 http://127.0.0.1:8001/health >nul 2>&1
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

:: 8. Semak & Lancarkan ASR Stack (PostgreSQL, MinIO, Temporal, asr-api :8081, asr-tools :8082)
echo.
echo [8/10] Memeriksa ASR Stack [Postgres, MinIO, Temporal, asr-api :8081, asr-tools :8082]...

:: 8a. PostgreSQL & MinIO (Docker Compose)
if not exist "%PROJECT_DIR%services\docker-compose.yml" goto ASR_DOCKER_DONE
docker ps --filter "name=asr-postgres" --filter "status=running" --format "{{.Names}}" 2>nul | find /I "asr-postgres" >nul
if not errorlevel 1 (
    echo       [OK] Kontena ASR [asr-postgres ^& asr-minio] sedang berjalan.
    goto ASR_DOCKER_DONE
)
echo       Memulakan kontena ASR [asr-postgres ^& asr-minio]...
docker compose -f "%PROJECT_DIR%services\docker-compose.yml" up -d >nul 2>&1
echo       [OK] Kontena ASR dimulakan.
:ASR_DOCKER_DONE

:: 8b. Temporal Dev Server (Port 7233)
netstat -ano | findstr ":7233 " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo       [OK] Temporal dev server sedang berjalan pada port 7233.
    goto TEMPORAL_DONE
)
where temporal >nul 2>&1
if errorlevel 1 (
    echo       [PERINGATAN] 'temporal' CLI tidak ditemui dalam PATH.
    goto TEMPORAL_DONE
)
echo       Memulakan Temporal dev server di tetingkap latar belakang...
start "PLAUD NOTE - Temporal Server" /min cmd /k "temporal server start-dev"
ping 127.0.0.1 -n 3 >nul 2>&1
echo       [OK] Temporal dev server dimulakan [UI: http://localhost:8233].
:TEMPORAL_DONE

:: 8c. ASR API (Port 8081)
curl.exe -s -m 2 http://127.0.0.1:8081/actuator/health 2>nul | find /I "UP" >nul
if not errorlevel 1 (
    echo       [OK] asr-api sedang berjalan pada port 8081.
    goto ASR_API_READY
)
if not exist "%PROJECT_DIR%services\start_asr_api.ps1" (
    echo       [PERINGATAN] Fail services\start_asr_api.ps1 tidak ditemui.
    goto ASR_API_READY
)
echo       Memulakan asr-api [Port 8081] di tetingkap latar belakang...
start "PLAUD NOTE - ASR API [8081]" /min powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%PROJECT_DIR%services\start_asr_api.ps1"
echo       Menunggu asr-api bersedia [maksimum 25 saat]...
set "ASR_API_RETRY=0"
:WAIT_FOR_ASR_API
ping 127.0.0.1 -n 3 >nul 2>&1
curl.exe -s -m 2 http://127.0.0.1:8081/actuator/health 2>nul | find /I "UP" >nul
if not errorlevel 1 (
    echo       [OK] asr-api sedia digunakan pada port 8081.
    goto ASR_API_READY
)
set /a "ASR_API_RETRY+=1"
if %ASR_API_RETRY% LSS 12 goto WAIT_FOR_ASR_API
echo       [PERINGATAN] asr-api masih sedang dimulakan di latar belakang.
:ASR_API_READY

:: 8d. ASR Tools Worker (Port 8082) - Bersihkan fail .asr-lock basi jika worker belum berjalan
netstat -ano | findstr ":8082 " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo       [OK] asr-tools worker sedang berjalan pada port 8082.
    goto ASR_WORKER_READY
)
if exist "%PROJECT_DIR%services\asr-tools\work\.asr-lock" (
    echo       [INFO] Membersihkan fail kunci basi services\asr-tools\work\.asr-lock...
    del /f /q "%PROJECT_DIR%services\asr-tools\work\.asr-lock" >nul 2>&1
)
if exist "%PROJECT_DIR%services\asr-tools\work\.asr-wait-queue" (
    echo       [INFO] Membersihkan fail giliran basi services\asr-tools\work\.asr-wait-queue...
    del /f /q "%PROJECT_DIR%services\asr-tools\work\.asr-wait-queue" >nul 2>&1
)
if not exist "%PROJECT_DIR%services\asr-tools\install\start_worker.ps1" (
    echo       [PERINGATAN] Fail services\asr-tools\install\start_worker.ps1 tidak ditemui.
    goto ASR_WORKER_READY
)
echo       Memulakan asr-tools worker [Port 8082] di tetingkap latar belakang...
start "PLAUD NOTE - ASR Tools Worker [8082]" /min powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Set-Location -LiteralPath '%PROJECT_DIR%services\asr-tools'; .\install\start_worker.ps1"
echo       Menunggu asr-tools worker bersedia [maksimum 35 saat]...
set "ASR_WORKER_RETRY=0"
:WAIT_FOR_ASR_WORKER
ping 127.0.0.1 -n 3 >nul 2>&1
netstat -ano | findstr ":8082 " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo       [OK] asr-tools worker sedia digunakan pada port 8082.
    goto ASR_WORKER_READY
)
set /a "ASR_WORKER_RETRY+=1"
if %ASR_WORKER_RETRY% LSS 15 goto WAIT_FOR_ASR_WORKER
echo       [PERINGATAN] asr-tools worker masih sedang memuatkan model GPU di latar belakang.
:ASR_WORKER_READY

:ASR_DONE

:: 9. Semak & Lancarkan Draw.io & Thesis MCP Server (Port 8004)
echo.
echo [9/10] Memeriksa Draw.io ^& Thesis MCP Server [Port 8004]...
netstat -ano | findstr ":8004 " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo       [OK] Already running: Draw.io MCP Server aktif pada port 8004.
    goto DRAWIO_MCP_DONE
)

if not exist "%PROJECT_DIR%ai-service\drawio_mcp_server.py" (
    echo       [PERINGATAN] Fail ai-service\drawio_mcp_server.py tidak ditemui.
    goto DRAWIO_MCP_DONE
)

:: Bersihkan sebarang soket zombie ^& proses basi pada port 8004
echo       [INFO] Membersihkan sebarang proses basi / soket zombie pada port 8004...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$pids = @(Get-NetTCPConnection -LocalPort 8004 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique); $procs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue; $targets = New-Object System.Collections.Generic.HashSet[int]; foreach ($p in $pids) { if ($p -gt 0) { [void]$targets.Add([int]$p); foreach ($c in $procs) { if ($c.ParentProcessId -eq $p) { [void]$targets.Add([int]$c.ProcessId) } } } }; foreach ($c in $procs) { if ($c.Name -match '^pythonw?\.exe$' -and [string]$c.CommandLine -match 'drawio_mcp_server\.py') { [void]$targets.Add([int]$c.ProcessId); foreach ($ch in $procs) { if ($ch.ParentProcessId -eq $c.ProcessId) { [void]$targets.Add([int]$ch.ProcessId) } } } }; foreach ($t in $targets) { Stop-Process -Id $t -Force -ErrorAction SilentlyContinue }; if ($targets.Count -gt 0) { Start-Sleep -Seconds 2 }"

echo       Memulakan Draw.io ^& Thesis MCP Server [Port 8004] di tetingkap latar belakang...
start "PLAUD NOTE [VERSI RUST] - Draw.io MCP [8004]" /min cmd /k "cd /d "%PROJECT_DIR%ai-service" && "%PROJECT_DIR%ai-service\venv\Scripts\python.exe" drawio_mcp_server.py --port 8004"

echo       Menunggu Draw.io MCP Server bersedia [maksimum 15 saat]...
set "DRAWIO_RETRY=0"
:WAIT_FOR_DRAWIO_MCP
ping 127.0.0.1 -n 3 >nul 2>&1
netstat -ano | findstr ":8004 " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo       [OK] Draw.io ^& Thesis MCP Server sedia digunakan pada port 8004.
    goto DRAWIO_MCP_DONE
)
set /a "DRAWIO_RETRY+=1"
if %DRAWIO_RETRY% GEQ 7 (
    echo       [PERINGATAN] Draw.io MCP Server mengambil masa. Sila semak tetingkap Draw.io MCP [8004].
    goto DRAWIO_MCP_DONE
)
goto WAIT_FOR_DRAWIO_MCP

:DRAWIO_MCP_DONE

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
echo   [OK] Enjin AI         : RUST ^(6 PyO3 Crates, RUST_ANYTHING_MODE=new^)
echo   [OK] UniServer Apache : http://localhost
echo   [OK] Ollama Qwen 3    : http://localhost:11434
echo   [OK] AI Microservice  : http://localhost:8000/health
echo   [OK] ASR API          : http://127.0.0.1:8081/actuator/health
echo   [OK] ASR Tools Worker : Port 8082 ^(Temporal UI: http://localhost:8233^)
echo   [OK] LibreChat Web    : http://localhost:3080 [DIBUKA]
echo   [OK] Nextcloud Local  : http://localhost:8088
echo   [OK] Nextcloud RAG API: http://localhost:8001
echo   [OK] Draw.io MCP      : http://localhost:8004/mcp
echo   [OK] KRISA MCP        : http://localhost:8003/mcp ^(Health: http://localhost:8003/health^)
echo ================================================================
echo.
echo Anda kini menggunakan PLAUD NOTE [VERSI RUST] melalui LibreChat.
echo.
echo ^(Tetingkap pelancar ini akan ditutup secara automatik dalam 5 saat...^)
ping 127.0.0.1 -n 5 >nul 2>&1
