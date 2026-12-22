@echo off
title VeloHUD Server
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
cd /d "%ROOT%"

:: Auto-elevate to Administrator (required for GPU fan control and DDC/CI)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [UAC] Requesting Administrator privileges...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

netstat -ano | findstr ":8780 " | findstr "LISTENING" >nul
if %errorlevel%==0 (
    echo [RESTART] Stopping existing VeloHUD Server...
    for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8780 " ^| findstr "LISTENING"') do (
        taskkill /f /t /pid %%P >nul 2>&1
    )
    for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8781 " ^| findstr "LISTENING"') do (
        taskkill /f /t /pid %%P >nul 2>&1
    )
    taskkill /f /im osd_host.exe >nul 2>&1
    taskkill /f /im tray_host.exe >nul 2>&1
    timeout /t 1 /nobreak >nul
)
if exist "%ROOT%\osd\osd_host_new.exe" move /y "%ROOT%\osd\osd_host_new.exe" "%ROOT%\osd\osd_host.exe" >nul 2>&1
if exist "%ROOT%\osd\tray_host_new.exe" move /y "%ROOT%\osd\tray_host_new.exe" "%ROOT%\osd\tray_host.exe" >nul 2>&1

echo [START] Starting VeloHUD Server (Administrator)...
start "" /b pythonw "%ROOT%\app\server.py"
timeout /t 2 /nobreak >nul

echo.
echo Open on your phone browser (same Wi-Fi network):
powershell -NoProfile -Command "$ip = $null; try { $ip = (Find-NetRoute -RemoteIPAddress '8.8.8.8' -ErrorAction Stop | Select-Object -First 1).IPAddress } catch {}; if (-not $ip) { $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -notmatch 'Loopback|VirtualBox|VMware|vEthernet|WSL|Hyper-V|Bluetooth' -and $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '192.168.56.1' } | Select-Object -First 1).IPAddress }; if (-not $ip) { $ip = '127.0.0.1' }; Write-Host ('  HTTPS (Phone/Cam) : https://' + $ip + ':8781/dash'); Write-Host ('  HTTP  (Phone)     : http://' + $ip + ':8780/dash'); Write-Host ('  VeloHUD Studio    : http://127.0.0.1:8780/settings.html')"
echo.
pause
