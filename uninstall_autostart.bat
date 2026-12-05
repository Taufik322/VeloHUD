@echo off
title Uninstall MSI Dashboard Auto-Start
cd /d "%~dp0"

net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

schtasks /delete /tn "MSIDashAutoStart" /f
echo.
echo [OK] Auto-Start MSIDashAutoStart telah dihapus.
echo.
pause
