@echo off
title Install VeloHUD Auto-Start (No UAC)
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
cd /d "%ROOT%"

:: Auto-elevate once to register the Windows Scheduled Task
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [UAC] Requesting Administrator privileges to register Auto-Start...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo   VeloHUD - Install Auto-Start (No UAC Prompt)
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

echo [1/2] Registering Scheduled Task "VeloHUDAutoStart" (Run Highest)...
powershell -NoProfile -Command ^
  "$action = New-ScheduledTaskAction -Execute '%PYW%' -Argument '\"%ROOT%\app\server.py\"' -WorkingDirectory '%ROOT%'; " ^
  "$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME; " ^
  "$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest; " ^
  "$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1); " ^
  "Register-ScheduledTask -TaskName 'VeloHUDAutoStart' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null; " ^
  "Write-Host '  [OK] Task VeloHUDAutoStart registered.'"

echo.
echo [2/2] Starting server via Task Scheduler...
schtasks /run /tn "VeloHUDAutoStart" >nul 2>&1
timeout /t 2 /nobreak >nul

echo.
echo ============================================================
echo   DONE! On every Windows sign-in:
echo   - VeloHUD starts automatically with Administrator privileges
echo     without a UAC prompt (GPU fan control + DDC/CI ready).
echo   - The VeloHUD icon appears in the Windows System Tray.
echo   - To remove auto-start later, run scripts\uninstall_autostart.bat.
echo ============================================================
echo.
pause
