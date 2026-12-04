@echo off
title Stop MSI Dashboard Services
cd /d "%~dp0"

:: Auto-elevate ke Administrator agar bisa menghentikan server.py yang berjalan elevated
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [UAC] Meminta izin Administrator untuk menghentikan semua service...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo   Menghentikan Semua Service MSI Dashboard
echo ============================================================
echo.

echo [1/3] Menghentikan MSI Telemetry Server ^(port 8780 / 8781^)...
set "FOUND_SRV=0"
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8780 " ^| findstr "LISTENING"') do (
    set "FOUND_SRV=1"
    echo   - Menghentikan PID %%P ^(port 8780^)...
    taskkill /f /t /pid %%P >nul 2>&1
)
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8781 " ^| findstr "LISTENING"') do (
    set "FOUND_SRV=1"
    echo   - Menghentikan PID %%P ^(port 8781^)...
    taskkill /f /t /pid %%P >nul 2>&1
)
if "%FOUND_SRV%"=="0" (
    echo   - Tidak ada server yang berjalan di port 8780 / 8781.
)

echo [2/3] Menghentikan Native OSD Host ^& System Tray ^(osd_host.exe, tray_host.exe^)...
taskkill /f /im osd_host.exe >nul 2>&1
taskkill /f /im tray_host.exe >nul 2>&1
echo   - osd_host.exe ^& tray_host.exe dihentikan.

echo [3/3] Membersihkan proses GPU monitor ^(typeperf.exe^)...
taskkill /f /im typeperf.exe >nul 2>&1
if %errorlevel%==0 (
    echo   - typeperf.exe dihentikan.
) else (
    echo   - Tidak ada typeperf.exe yang berjalan.
)

timeout /t 1 /nobreak >nul
echo.
netstat -ano | findstr ":8780 " | findstr "LISTENING" >nul
if %errorlevel%==0 (
    echo [!] Peringatan: Port 8780 masih digunakan proses lain.
) else (
    echo [OK] Semua service MSI Dashboard telah berhenti ^(port 8780 ^& 8781 kosong^).
)
echo.
pause
