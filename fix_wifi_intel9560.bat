@echo off
title Fix Permanen Intel AC 9560 (Anti Drop 1 Mbps)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Meminta izin Administrator...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo  Fix Permanen Intel Wireless-AC 9560 (Anti Drop 1 Mbps)
echo ============================================================
echo.

echo [1/4] Mematikan Device Manager Power Management (PnPCapabilities = 24)...
powershell -NoProfile -Command ^
  "$dev = Get-CimInstance Win32_NetworkAdapter | Where-Object { $_.Name -match 'Wireless-AC 9560' } | Select-Object -First 1; " ^
  "if ($dev) { $idx = '{0:D4}' -f [int]$dev.DeviceID; Set-ItemProperty -Path ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e972-e325-11ce-bfc1-08002be10318}\' + $idx) -Name PnPCapabilities -Value 24 -Type DWord -EA 0; Write-Host ('  - PnPCapabilities = 24 di index ' + $idx) }"

echo [2/4] Menyetel parameter kecepatan maksimal + anti-drop Intel AC 9560 (-NoRestart)...
powershell -NoProfile -Command ^
  "Disable-NetAdapterLso -Name 'Wi-Fi' -IPv4 -IPv6 -NoRestart -Confirm:$false -EA 0; " ^
  "Enable-NetAdapterRsc -Name 'Wi-Fi' -IPv4 -IPv6 -NoRestart -Confirm:$false -EA 0; " ^
  "Set-NetAdapterAdvancedProperty -Name 'Wi-Fi' -DisplayName 'MIMO Power Save Mode' -DisplayValue 'No SMPS' -NoRestart -EA 0; " ^
  "Set-NetAdapterAdvancedProperty -Name 'Wi-Fi' -DisplayName 'Channel Width for 2.4GHz' -DisplayValue 'Auto' -NoRestart -EA 0; " ^
  "Set-NetAdapterAdvancedProperty -Name 'Wi-Fi' -DisplayName 'Mixed Mode Protection' -DisplayValue 'CTS-to-self Enabled' -NoRestart -EA 0; " ^
  "Set-NetAdapterAdvancedProperty -Name 'Wi-Fi' -DisplayName 'Throughput Booster' -DisplayValue 'Enabled' -NoRestart -EA 0; " ^
  "Set-NetAdapterAdvancedProperty -Name 'Wi-Fi' -DisplayName 'Packet Coalescing' -DisplayValue 'Disabled' -NoRestart -EA 0; " ^
  "Set-NetAdapterAdvancedProperty -Name 'Wi-Fi' -DisplayName 'Roaming Aggressiveness' -DisplayValue '1. Lowest' -NoRestart -EA 0; " ^
  "Set-NetAdapterAdvancedProperty -Name 'Wi-Fi' -DisplayName 'Transmit Power' -DisplayValue '5. Highest' -NoRestart -EA 0"
echo   - Selesai

echo [3/4] Restart adapter Wi-Fi 1x saja ^& reconnect...
ipconfig /flushdns >nul 2>&1
powershell -NoProfile -Command "Restart-NetAdapter -Name 'Wi-Fi' -Confirm:$false -EA 0"
timeout /t 5 /nobreak >nul
netsh wlan connect name="Athifa Repeater 2" >nul 2>&1
timeout /t 4 /nobreak >nul

echo [4/4] Verifikasi hasil Link Speed ^& Ping sekarang:
echo.
netsh wlan show interfaces | findstr /I "SSID Channel Receive Transmit Signal"
echo.
ping -n 4 192.168.100.1 | findstr /I "Reply Minimum Lost"
echo.
ping -n 4 1.1.1.1 | findstr /I "Reply Minimum Lost"
echo.
echo ============================================================
echo  SELESAI!
echo ============================================================
pause
