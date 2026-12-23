@echo off
title VeloHUD - Install Virtual Speaker (VB-CABLE)
setlocal enabledelayedexpansion
cd /d "%~dp0.."

:: Auto-elevate to Administrator (required to install WHQL audio driver & rename endpoint)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [UAC] Requesting Administrator privileges to configure VeloHUD Speaker...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo   VeloHUD - Dedicated "VeloHUD Speaker" Setup
echo ============================================================
echo.

:: Check if VB-CABLE is already installed
set "HAS_VBCABLE=0"
powershell -NoProfile -Command "if (Get-PnpDevice -Class AudioEndpoint -Status OK -ErrorAction SilentlyContinue | Where-Object { $_.FriendlyName -match 'VB-Audio|CABLE Input|VeloHUD' }) { exit 0 } else { exit 1 }"
if %errorlevel% equ 0 set "HAS_VBCABLE=1"

if "%HAS_VBCABLE%"=="1" (
    echo [1/3] VB-CABLE virtual audio driver is already installed. Skipping download.
) else (
    set "WORK=%TEMP%\velohud_vbcable"
    if exist "!WORK!" rmdir /s /q "!WORK!" >nul 2>&1
    mkdir "!WORK!"

    echo [1/3] Downloading official VB-CABLE Driver Pack...
    powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack43.zip' -OutFile '!WORK!\vbcable.zip' -UseBasicParsing"
    if not exist "!WORK!\vbcable.zip" (
        echo   [ERROR] Failed to download VB-CABLE. Check your internet connection.
        pause
        exit /b 1
    )
    echo   [OK] Downloaded VB-CABLE.

    echo [2/3] Extracting and installing driver silently...
    powershell -NoProfile -Command "Expand-Archive -Path '!WORK!\vbcable.zip' -DestinationPath '!WORK!\pkg' -Force"
    if exist "!WORK!\pkg\VBCABLE_Setup_x64.exe" (
        "!WORK!\pkg\VBCABLE_Setup_x64.exe" -i -h
    ) else if exist "!WORK!\pkg\VBCABLE_Setup.exe" (
        "!WORK!\pkg\VBCABLE_Setup.exe" -i -h
    ) else (
        echo   [ERROR] Installer executable not found in archive.
        pause
        exit /b 1
    )
    timeout /t 3 /nobreak >nul
    rmdir /s /q "!WORK!" >nul 2>&1
    echo   [OK] Driver installed.
)

echo.
echo [3/3] Renaming playback endpoint to "VeloHUD Speaker" via Windows CoreAudio API...
python -c "from app.hardware import LaptopControlController; ok, msg = LaptopControlController.rename_virtual_speaker('VeloHUD Speaker'); print('  [OK]' if ok else '  [WARN]', msg)"

echo.
echo ============================================================
echo   DONE! Check Windows Sound Output (Win + Ctrl + V):
echo   You should now see "VeloHUD Speaker (VB-Audio Virtual Cable)".
echo ============================================================
echo.
pause
