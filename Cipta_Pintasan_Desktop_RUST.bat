@echo off
title Cipta Pintasan Desktop - PLAUD NOTE [RUST]
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ws = New-Object -ComObject WScript.Shell; $desk = [Environment]::GetFolderPath('Desktop'); $lnk = $ws.CreateShortcut((Join-Path $desk 'PLAUD NOTE [RUST].lnk')); $lnk.TargetPath = '%~dp0Jalankan_PLAUD_RUST.bat'; $lnk.WorkingDirectory = '%~dp0'; $lnk.Description = 'PLAUD NOTE AI - Versi Rust (rust-anything PyO3, 6 crate Rust aktif)'; $lnk.IconLocation = 'shell32.dll,21'; $lnk.Save(); Write-Host 'Pintasan Desktop berjaya dicipta: PLAUD NOTE [RUST].lnk' -ForegroundColor Green"
pause
