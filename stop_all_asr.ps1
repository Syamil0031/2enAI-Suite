# Cleanly stop the full ASR stack (asr-api :8081, asr-tools :8082, Temporal :7233, Postgres & MinIO)
$ErrorActionPreference = "Continue"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "================================================================" -ForegroundColor Cyan
Write-Host "  Stopping PLAUD NOTE ASR Stack..." -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan

function Stop-ByPort {
    param([int]$Port, [string]$Label)
    $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($conns) {
        $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique
        foreach ($procId in $pids) {
            try {
                $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
                Write-Host "  [STOP] $Label (Port $Port, PID $procId - $($proc.ProcessName))" -ForegroundColor Yellow
                Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
            } catch {}
        }
    } else {
        Write-Host "  [OK]   $Label (Port $Port) is already stopped." -ForegroundColor Green
    }
}

Stop-ByPort -Port 8082 -Label "asr-tools worker"
Stop-ByPort -Port 8081 -Label "asr-api"
Stop-ByPort -Port 7233 -Label "Temporal dev server"

$composeFile = Join-Path $scriptDir "services\docker-compose.yml"
if (Test-Path $composeFile) {
    Write-Host "  [STOP] Stopping Docker containers (asr-postgres & asr-minio)..." -ForegroundColor Yellow
    docker compose -f $composeFile down
}

Write-Host "================================================================" -ForegroundColor Green
Write-Host "  ASR Stack stopped cleanly." -ForegroundColor Green
Write-Host "================================================================" -ForegroundColor Green
