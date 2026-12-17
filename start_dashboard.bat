@echo off
title MSI Telemetry Collector
cd /d "%~dp0"

:: Auto-elevate ke Administrator (dibutuhkan untuk NVML kontrol kipas GPU RTX)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [UAC] Meminta izin Administrator...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

netstat -ano | findstr ":8780 " | findstr "LISTENING" >nul
if %errorlevel%==0 (
    echo [RESTART] Menghentikan MSI Telemetry Server lama...
    for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8780 " ^| findstr "LISTENING"') do (
        taskkill /f /t /pid %%P >nul 2>&1
    )
    for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8781 " ^| findstr "LISTENING"') do (
        taskkill /f /t /pid %%P >nul 2>&1
    )
    taskkill /f /im osd_host.exe >nul 2>&1
    timeout /t 1 /nobreak >nul
)
if exist "%~dp0osd\osd_host_new.exe" move /y "%~dp0osd\osd_host_new.exe" "%~dp0osd\osd_host.exe" >nul 2>&1

echo [START] Menjalankan MSI Telemetry Server ^(Administrator^)...
start "" /b pythonw "%~dp0server.py"
timeout /t 2 /nobreak >nul

echo.
echo Buka di browser HP Anda (WiFi yang sama):
powershell -NoProfile -Command "$ip = $null; try { $ip = (Find-NetRoute -RemoteIPAddress '8.8.8.8' -ErrorAction Stop | Select-Object -First 1).IPAddress } catch {}; if (-not $ip) { $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -notmatch 'Loopback|VirtualBox|VMware|vEthernet|WSL|Hyper-V|Bluetooth' -and $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '192.168.56.1' } | Select-Object -First 1).IPAddress }; if (-not $ip) { $ip = '127.0.0.1' }; Write-Host ('  HTTPS (HP/Kamera) : https://' + $ip + ':8781/dash'); Write-Host ('  HTTP  (HP)        : http://' + $ip + ':8780/dash'); Write-Host ('  VeloHUD Studio (PC)   : http://127.0.0.1:8780/settings.html')"
echo.
pause
