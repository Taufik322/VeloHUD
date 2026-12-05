@echo off
title Install MSI Dashboard Auto-Start (No UAC)
cd /d "%~dp0"

:: Auto-elevate ke Administrator (cukup 1 kali saat pasang Task Scheduler)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [UAC] Meminta izin Administrator untuk mendaftarkan Auto-Start...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo   MSI Dashboard - Install Auto-Start (Tanpa Popup UAC)
echo ============================================================
echo.

for /f "delims=" %%P in ('where pythonw 2^>nul') do set "PYW=%%P"
if "%PYW%"=="" (
    if exist "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe" (
        set "PYW=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
    ) else (
        set "PYW=pythonw.exe"
    )
)

echo [1/2] Mendaftarkan Task Scheduler "MSIDashAutoStart" (Run Highest)...
powershell -NoProfile -Command ^
  "$action = New-ScheduledTaskAction -Execute '%PYW%' -Argument '\"%~dp0server.py\"' -WorkingDirectory '%~dp0'; " ^
  "$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME; " ^
  "$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest; " ^
  "$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1); " ^
  "Register-ScheduledTask -TaskName 'MSIDashAutoStart' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null; " ^
  "Write-Host '  [OK] Task MSIDashAutoStart berhasil terdaftar!'"

echo.
echo [2/2] Menjalankan server sekarang melalui Task Scheduler...
schtasks /run /tn "MSIDashAutoStart" >nul 2>&1
timeout /t 2 /nobreak >nul

echo.
echo ============================================================
echo   SELESAI! Mulai sekarang setiap kali Windows nyala/login:
echo   - MSI Dashboard otomatis berjalan sebagai Administrator
echo     TANPA popup UAC (NVML Fan RTX 3060 + DDC/CI langsung aktif)
echo   - Ikon MSI Dash muncul di System Tray pojok kanan bawah
echo   - Untuk melepas auto-start: jalankan uninstall_autostart.bat
echo ============================================================
echo.
pause
