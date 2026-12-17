@echo off
title VeloHUD - Setup Komputer Baru
setlocal enabledelayedexpansion
cd /d "%~dp0"

:: Auto-elevate ke Administrator (dibutuhkan untuk membuka Windows Firewall port 8780 & 8781)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] Meminta izin Administrator untuk setup Firewall...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo   VeloHUD & Webcam - Setup Pertama Kali (PC Baru)
echo ============================================================
echo.

:: [1/5] Cek Python 3
echo [1/5] Memeriksa Python 3...
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo   [!] Python 3 belum terinstall. Mencoba install otomatis via winget...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    if %errorlevel% neq 0 (
        echo   [ERROR] Gagal install Python otomatis. Install manual dari https://www.python.org/downloads/
        echo           Pastikan centang "Add python.exe to PATH", lalu jalankan ulang script ini.
        pause
        exit /b 1
    )
    echo   [OK] Python terinstall. Tutup jendela ini lalu jalankan ulang setup_pc_baru.bat agar PATH terbaca.
    pause
    exit /b 0
)
for /f "delims=" %%v in ('python --version 2^>^&1') do echo   [OK] %%v ditemukan.

:: [2/5] Install library Python yang dibutuhkan
echo.
echo [2/5] Menginstall library Python (psutil, pillow, numpy, pyvirtualcam)...
python -m pip install --upgrade psutil pillow numpy pyvirtualcam
if %errorlevel% neq 0 (
    echo   [!] Ada peringatan saat pip install. Pastikan koneksi internet aktif.
) else (
    echo   [OK] Semua library Python siap.
)

:: [3/5] Buka Windows Firewall port 8780 (HTTP) & 8781 (HTTPS)
echo.
echo [3/5] Membuka Windows Firewall untuk port 8780 (HTTP) ^& 8781 (HTTPS)...
netsh advfirewall firewall delete rule name="MSI Dashboard HTTP (8780)" >nul 2>&1
netsh advfirewall firewall delete rule name="MSI Dashboard HTTPS (8781)" >nul 2>&1
netsh advfirewall firewall delete rule name="VeloHUD HTTP (8780)" >nul 2>&1
netsh advfirewall firewall delete rule name="VeloHUD HTTPS (8781)" >nul 2>&1
netsh advfirewall firewall add rule name="VeloHUD HTTP (8780)" dir=in action=allow protocol=TCP localport=8780 >nul
netsh advfirewall firewall add rule name="VeloHUD HTTPS (8781)" dir=in action=allow protocol=TCP localport=8781 >nul
echo   [OK] Firewall port 8780 ^& 8781 dibuka.

:: [4/5] Cek OpenSSL (untuk auto-generate sertifikat HTTPS sesuai IP PC baru) & OSD Host
echo.
echo [4/5] Memeriksa komponen HTTPS ^& Custom OSD...
set "HAS_OPENSSL=0"
where openssl >nul 2>&1 && set "HAS_OPENSSL=1"
if exist "C:\xampp\apache\bin\openssl.exe" set "HAS_OPENSSL=1"
if exist "C:\Program Files\Git\usr\bin\openssl.exe" set "HAS_OPENSSL=1"
if "%HAS_OPENSSL%"=="1" (
    echo   [OK] OpenSSL ditemukan ^(sertifikat HTTPS otomatis menyesuaikan IP PC ini^).
) else (
    echo   [!] OpenSSL tidak ditemukan di PATH / XAMPP / Git.
    echo       Jika ingin HTTPS otomatis menyesuaikan IP PC ini, install Git/XAMPP/OpenSSL.
)

if not exist "%~dp0osd\osd_host.exe" (
    if exist "%~dp0osd\osd_host.cs" (
        echo   [BUILD] Mengompilasi osd\osd_host.exe...
        set "CSC=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
        set "WPF=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF"
        if exist "!CSC!" (
            "!CSC!" /nologo /target:winexe /optimize+ /out:"%~dp0osd\osd_host.exe" /r:"!WPF!\PresentationFramework.dll" /r:"!WPF!\PresentationCore.dll" /r:"!WPF!\WindowsBase.dll" /r:"System.Xaml.dll" "%~dp0osd\osd_host.cs"
            echo   [OK] osd\osd_host.exe berhasil dibuat.
        )
    )
) else (
    echo   [OK] osd\osd_host.exe siap.
)

:: [5/5] Jalankan Server & tampilkan alamat akses
echo.
echo [5/5] Menjalankan VeloHUD Server ^(auto-detect Power Plan ^& IP HTTPS^)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name like 'python%' AND CommandLine like '%server.py%'\" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
timeout /t 1 /nobreak >nul
start "" /b pythonw "%~dp0server.py"
timeout /t 2 /nobreak >nul

echo.
echo ============================================================
echo   SETUP SELESAI! Dashboard siap digunakan di PC ini:
echo ============================================================
powershell -NoProfile -Command "$ip = $null; try { $ip = (Find-NetRoute -RemoteIPAddress '8.8.8.8' -ErrorAction Stop | Select-Object -First 1).IPAddress } catch {}; if (-not $ip) { $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -notmatch 'Loopback|VirtualBox|VMware|vEthernet|WSL|Hyper-V|Bluetooth' -and $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '192.168.56.1' } | Select-Object -First 1).IPAddress }; if (-not $ip) { $ip = '127.0.0.1' }; Write-Host ('  VeloHUD Studio (PC)      : http://127.0.0.1:8780/settings.html'); Write-Host ('  Dashboard HTTPS (HP) : https://' + $ip + ':8781/dash'); Write-Host ('  Dashboard HTTP  (HP) : http://' + $ip + ':8780/dash'); Write-Host ('  Cert CA (HP baru)    : http://' + $ip + ':8780/ca.crt')"
echo.
echo Tips opsional di PC baru:
echo  - Install MSI Afterburner jika ingin baca suhu CPU/GPU detail.
echo  - Install OBS Studio jika ingin pakai iPhone sebagai Virtual Camera.
echo  - Untuk selanjutnya cukup jalankan start_dashboard.bat.
echo.
pause
