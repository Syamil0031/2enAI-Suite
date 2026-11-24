# Helper script to activate the rust-anything + Python venv + MinGW environment
# Usage: . .\rust-anything-env.ps1

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvScripts = Join-Path $ProjectRoot "ai-service\venv\Scripts"
$BasePythonDir = & (Join-Path $VenvScripts "python.exe") -c "import sys; print(sys.base_prefix)"
$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
$MachinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")

$env:PATH = "$VenvScripts;$BasePythonDir;$UserPath;$MachinePath"

Write-Host "rust-anything environment ready:" -ForegroundColor Green
Write-Host "  Project : $ProjectRoot"
Write-Host "  rust-anything : $((Get-Command rust-anything -ErrorAction SilentlyContinue).Source)"
Write-Host "  cargo         : $((Get-Command cargo -ErrorAction SilentlyContinue).Source)"
Write-Host "  python        : $((Get-Command python -ErrorAction SilentlyContinue).Source)"
Write-Host ""
Write-Host "Quick commands:" -ForegroundColor Cyan
Write-Host "  rust-anything diff   .\ai-service\rust\minutes-core-rs"
Write-Host "  rust-anything bench  .\ai-service\rust\minutes-core-rs"
Write-Host "  rust-anything gate   .\ai-service\rust\minutes-core-rs"
Write-Host "  rust-anything report .\ai-service\rust\minutes-core-rs"
Write-Host "  rust-anything disable .\ai-service\rust\minutes-core-rs   # rollback to Python"
Write-Host "  rust-anything enable  .\ai-service\rust\minutes-core-rs   # enable Rust"
