@echo off
title Uninstall VeloHUD Auto-Start
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
cd /d "%ROOT%"

net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

schtasks /delete /tn "VeloHUDAutoStart" /f >nul 2>&1
schtasks /delete /tn "MSIDashAutoStart" /f >nul 2>&1
echo.
echo [OK] VeloHUD Auto-Start task has been removed.
echo.
pause
