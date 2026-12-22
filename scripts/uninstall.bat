@echo off
title VeloHUD - Full Uninstaller
setlocal enabledelayedexpansion
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
cd /d "%ROOT%"

:: Auto-elevate to Administrator (required to remove Scheduled Tasks, Firewall rules & elevated services)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [UAC] Requesting Administrator privileges to uninstall VeloHUD...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo   VeloHUD - Full Uninstaller
echo ============================================================
echo.
echo This will remove VeloHUD system components on this PC:
echo   1. Stop all running VeloHUD services (server, OSD, tray)
echo   2. Remove Windows Auto-Start Scheduled Task
echo   3. Remove Windows Firewall rules (ports 8780 ^& 8781)
echo   4. Delete generated certs, caches, and compiled .exe helpers
echo   5. (Optional) Remove personal settings ^& uploaded icons
echo   6. (Optional) Uninstall Python pip dependencies
echo.
set /p "CONFIRM=Proceed with uninstall? [Y/N]: "
if /i not "%CONFIRM%"=="Y" (
    echo.
    echo [CANCELLED] Uninstall aborted. Nothing was changed.
    pause
    exit /b 0
)

echo.
echo [1/6] Stopping all VeloHUD services...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name like 'python%' AND CommandLine like '%server.py%'\" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8780 " ^| findstr "LISTENING"') do taskkill /f /t /pid %%P >nul 2>&1
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8781 " ^| findstr "LISTENING"') do taskkill /f /t /pid %%P >nul 2>&1
taskkill /f /im osd_host.exe >nul 2>&1
taskkill /f /im tray_host.exe >nul 2>&1
taskkill /f /im typeperf.exe >nul 2>&1
timeout /t 1 /nobreak >nul
echo   [OK] Background services stopped.

echo.
echo [2/6] Removing Windows Auto-Start Scheduled Tasks...
schtasks /delete /tn "VeloHUDAutoStart" /f >nul 2>&1
schtasks /delete /tn "MSIDashAutoStart" /f >nul 2>&1
echo   [OK] Scheduled Tasks removed.

echo.
echo [3/6] Removing Windows Firewall rules (ports 8780 ^& 8781)...
netsh advfirewall firewall delete rule name="VeloHUD HTTP (8780)" >nul 2>&1
netsh advfirewall firewall delete rule name="VeloHUD HTTPS (8781)" >nul 2>&1
netsh advfirewall firewall delete rule name="MSI Dashboard HTTP (8780)" >nul 2>&1
netsh advfirewall firewall delete rule name="MSI Dashboard HTTPS (8781)" >nul 2>&1
echo   [OK] Firewall rules removed.

echo.
echo [4/6] Cleaning generated runtime files, certs, caches ^& compiled binaries...
if exist "%ROOT%\certs" rmdir /s /q "%ROOT%\certs" >nul 2>&1
if exist "%ROOT%\icon_cache" rmdir /s /q "%ROOT%\icon_cache" >nul 2>&1
if exist "%ROOT%\__pycache__" rmdir /s /q "%ROOT%\__pycache__" >nul 2>&1
if exist "%ROOT%\app\__pycache__" rmdir /s /q "%ROOT%\app\__pycache__" >nul 2>&1
if exist "%ROOT%\osd\__pycache__" rmdir /s /q "%ROOT%\osd\__pycache__" >nul 2>&1
if exist "%ROOT%\osd\osd_host.exe" del /f /q "%ROOT%\osd\osd_host.exe" >nul 2>&1
if exist "%ROOT%\osd\tray_host.exe" del /f /q "%ROOT%\osd\tray_host.exe" >nul 2>&1
if exist "%ROOT%\VeloHUD.exe" del /f /q "%ROOT%\VeloHUD.exe" >nul 2>&1
echo   [OK] Runtime files and compiled helpers cleaned.

echo.
set /p "RM_DATA=[5/6] Also delete personal config (config\settings.json) and uploaded icons? [Y/N]: "
if /i "%RM_DATA%"=="Y" (
    if exist "%ROOT%\config\settings.json" del /f /q "%ROOT%\config\settings.json" >nul 2>&1
    if exist "%ROOT%\settings.json" del /f /q "%ROOT%\settings.json" >nul 2>&1
    if exist "%ROOT%\assets\uploads" rmdir /s /q "%ROOT%\assets\uploads" >nul 2>&1
    echo   [OK] Personal settings and uploads deleted.
) else (
    echo   [SKIP] Kept personal settings and uploads.
)

echo.
set /p "RM_PIP=[6/6] Also uninstall Python packages (psutil, pillow, numpy, pyvirtualcam)? [Y/N]: "
if /i "%RM_PIP%"=="Y" (
    where python >nul 2>&1
    if !errorlevel! equ 0 (
        python -m pip uninstall -y psutil pillow numpy pyvirtualcam
        echo   [OK] Python packages uninstalled.
    ) else (
        echo   [SKIP] Python not found in PATH.
    )
) else (
    echo   [SKIP] Kept Python packages (safe if used by other projects).
)

echo.
echo ============================================================
echo   UNINSTALL COMPLETE!
echo ============================================================
echo   - All VeloHUD background services, Scheduled Tasks,
echo     Firewall rules, local certs, and caches have been removed.
echo   - You can now safely delete this folder if you no longer
echo     need the source files:
echo       %ROOT%
echo   - Optional (Phone): If you installed the local CA profile
echo     on iOS, remove it under Settings ^> General ^> VPN ^& Device Management.
echo ============================================================
echo.
pause
