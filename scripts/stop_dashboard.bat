@echo off
title Stop VeloHUD Services
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
cd /d "%ROOT%"

:: Auto-elevate to Administrator to stop elevated background processes
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [UAC] Requesting Administrator privileges to stop all services...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo   Stopping All VeloHUD Services
echo ============================================================
echo.

echo [1/3] Stopping VeloHUD Server (ports 8780 / 8781)...
set "FOUND_SRV=0"
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8780 " ^| findstr "LISTENING"') do (
    set "FOUND_SRV=1"
    echo   - Stopping PID %%P (port 8780)...
    taskkill /f /t /pid %%P >nul 2>&1
)
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8781 " ^| findstr "LISTENING"') do (
    set "FOUND_SRV=1"
    echo   - Stopping PID %%P (port 8781)...
    taskkill /f /t /pid %%P >nul 2>&1
)
if "%FOUND_SRV%"=="0" (
    echo   - No server listening on ports 8780 / 8781.
)

echo [2/3] Stopping Native OSD Host ^& System Tray (osd_host.exe, tray_host.exe)...
taskkill /f /im osd_host.exe >nul 2>&1
taskkill /f /im tray_host.exe >nul 2>&1
echo   - Stopped osd_host.exe ^& tray_host.exe.

echo [3/3] Cleaning up GPU telemetry helper (typeperf.exe)...
taskkill /f /im typeperf.exe >nul 2>&1
if %errorlevel%==0 (
    echo   - Stopped typeperf.exe.
) else (
    echo   - No typeperf.exe process running.
)

timeout /t 1 /nobreak >nul
echo.
netstat -ano | findstr ":8780 " | findstr "LISTENING" >nul
if %errorlevel%==0 (
    echo [WARN] Port 8780 is still in use by another process.
) else (
    echo [OK] All VeloHUD services stopped (ports 8780 ^& 8781 are free).
)
echo.
pause
