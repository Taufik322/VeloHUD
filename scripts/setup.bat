@echo off
title VeloHUD - First-Time PC Setup
setlocal enabledelayedexpansion
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
cd /d "%ROOT%"

:: Auto-elevate to Administrator (required to open Windows Firewall ports 8780 & 8781)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] Requesting Administrator privileges for firewall setup...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo   VeloHUD - First-Time PC Setup
echo ============================================================
echo.

echo [1/6] Checking Python 3...
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo   [!] Python 3 not found. Installing via winget...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    if %errorlevel% neq 0 (
        echo   [ERROR] Automatic install failed. Please install Python 3 manually from https://www.python.org/downloads/
        echo           Make sure "Add python.exe to PATH" is checked, then re-run setup.bat.
        pause
        exit /b 1
    )
    echo   [OK] Python installed. Close this window and re-run setup.bat so PATH refreshes.
    pause
    exit /b 0
)
for /f "delims=" %%v in ('python --version 2^>^&1') do echo   [OK] Found %%v.

echo.
echo [2/6] Installing Python dependencies (psutil, pillow, numpy, pyvirtualcam)...
python -m pip install --upgrade psutil pillow numpy pyvirtualcam pyaudiowpatch winrt-runtime winrt-Windows.Foundation winrt-Windows.Media.Control winrt-Windows.Storage.Streams
if %errorlevel% neq 0 (
    echo   [WARN] pip reported warnings. Verify your internet connection.
) else (
    echo   [OK] Python dependencies ready.
)

echo.
echo [3/6] Opening Windows Firewall ports 8780 (HTTP) ^& 8781 (HTTPS)...
netsh advfirewall firewall delete rule name="MSI Dashboard HTTP (8780)" >nul 2>&1
netsh advfirewall firewall delete rule name="MSI Dashboard HTTPS (8781)" >nul 2>&1
netsh advfirewall firewall delete rule name="VeloHUD HTTP (8780)" >nul 2>&1
netsh advfirewall firewall delete rule name="VeloHUD HTTPS (8781)" >nul 2>&1
netsh advfirewall firewall add rule name="VeloHUD HTTP (8780)" dir=in action=allow protocol=TCP localport=8780 >nul
netsh advfirewall firewall add rule name="VeloHUD HTTPS (8781)" dir=in action=allow protocol=TCP localport=8781 >nul
echo   [OK] Firewall rules added for ports 8780 ^& 8781.

echo.
echo [4/6] Checking OpenSSL ^& Native OSD Host...
set "HAS_OPENSSL=0"
where openssl >nul 2>&1 && set "HAS_OPENSSL=1"
if exist "C:\xampp\apache\bin\openssl.exe" set "HAS_OPENSSL=1"
if exist "C:\Program Files\Git\usr\bin\openssl.exe" set "HAS_OPENSSL=1"
if "%HAS_OPENSSL%"=="1" (
    echo   [OK] OpenSSL detected (local HTTPS certificate will auto-generate for this PC's LAN IP).
) else (
    echo   [WARN] OpenSSL not found in PATH / Git / XAMPP.
    echo          Install Git for Windows or OpenSSL to enable automatic local HTTPS certificates.
)

if not exist "%ROOT%\osd\osd_host.exe" (
    if exist "%ROOT%\osd\osd_host.cs" (
        echo   [BUILD] Compiling osd\osd_host.exe...
        set "CSC=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
        set "WPF=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF"
        if exist "!CSC!" (
            "!CSC!" /nologo /target:winexe /optimize+ /out:"%ROOT%\osd\osd_host.exe" /r:"!WPF!\PresentationFramework.dll" /r:"!WPF!\PresentationCore.dll" /r:"!WPF!\WindowsBase.dll" /r:"System.Xaml.dll" "%ROOT%\osd\osd_host.cs"
            echo   [OK] Compiled osd\osd_host.exe.
        )
    )
) else (
    echo   [OK] osd\osd_host.exe ready.
)

if not exist "%ROOT%\osd\tray_host.exe" (
    if exist "%ROOT%\osd\tray_host.cs" (
        echo   [BUILD] Compiling osd\tray_host.exe...
        set "CSC=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
        if exist "!CSC!" (
            "!CSC!" /nologo /target:winexe /optimize+ /out:"%ROOT%\osd\tray_host.exe" /r:System.Windows.Forms.dll /r:System.Drawing.dll "%ROOT%\osd\tray_host.cs"
            echo   [OK] Compiled osd\tray_host.exe.
        )
    )
) else (
    echo   [OK] osd\tray_host.exe ready.
)

if not exist "%ROOT%\VeloHUD.exe" (
    if exist "%ROOT%\osd\launcher.cs" (
        echo   [BUILD] Compiling VeloHUD.exe launcher...
        set "CSC=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
        if exist "!CSC!" (
            if exist "%ROOT%\assets\icons\velohud.ico" (
                "!CSC!" /nologo /target:winexe /optimize+ /out:"%ROOT%\VeloHUD.exe" /win32icon:"%ROOT%\assets\icons\velohud.ico" /r:System.Windows.Forms.dll "%ROOT%\osd\launcher.cs"
            ) else (
                "!CSC!" /nologo /target:winexe /optimize+ /out:"%ROOT%\VeloHUD.exe" /r:System.Windows.Forms.dll "%ROOT%\osd\launcher.cs"
            )
            echo   [OK] Compiled VeloHUD.exe.
        )
    )
) else (
    echo   [OK] VeloHUD.exe ready.
)

if not exist "%ROOT%\Uninstall.exe" (
    if exist "%ROOT%\osd\uninstaller.cs" (
        echo   [BUILD] Compiling Uninstall.exe...
        set "CSC=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
        if exist "!CSC!" (
            if exist "%ROOT%\assets\icons\velohud.ico" (
                "!CSC!" /nologo /target:winexe /optimize+ /out:"%ROOT%\Uninstall.exe" /win32icon:"%ROOT%\assets\icons\velohud.ico" /r:System.Windows.Forms.dll /r:System.Drawing.dll "%ROOT%\osd\uninstaller.cs"
            ) else (
                "!CSC!" /nologo /target:winexe /optimize+ /out:"%ROOT%\Uninstall.exe" /r:System.Windows.Forms.dll /r:System.Drawing.dll "%ROOT%\osd\uninstaller.cs"
            )
            echo   [OK] Compiled Uninstall.exe.
        )
    )
) else (
    echo   [OK] Uninstall.exe ready.
)

echo.
echo [5/6] Setting up Dedicated "VeloHUD Speaker" (VB-CABLE)...
set "HAS_VBCABLE=0"
powershell -NoProfile -Command "if (Get-PnpDevice -Class AudioEndpoint -Status OK -ErrorAction SilentlyContinue | Where-Object { $_.FriendlyName -match 'VB-Audio|CABLE Input|VeloHUD' }) { exit 0 } else { exit 1 }"
if %errorlevel% equ 0 set "HAS_VBCABLE=1"
if "%HAS_VBCABLE%"=="1" (
    echo   [OK] VB-CABLE is already installed.
) else (
    set "VBWORK=%TEMP%\velohud_vbcable"
    if exist "!VBWORK!" rmdir /s /q "!VBWORK!" >nul 2>&1
    mkdir "!VBWORK!"
    echo   [DL] Downloading official VB-CABLE Driver Pack...
    powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack43.zip' -OutFile '!VBWORK!\vbcable.zip' -UseBasicParsing"
    if exist "!VBWORK!\vbcable.zip" (
        powershell -NoProfile -Command "Expand-Archive -Path '!VBWORK!\vbcable.zip' -DestinationPath '!VBWORK!\pkg' -Force"
        if exist "!VBWORK!\pkg\VBCABLE_Setup_x64.exe" (
            "!VBWORK!\pkg\VBCABLE_Setup_x64.exe" -i -h
            timeout /t 3 /nobreak >nul
            echo   [OK] VB-CABLE driver installed.
        ) else if exist "!VBWORK!\pkg\VBCABLE_Setup.exe" (
            "!VBWORK!\pkg\VBCABLE_Setup.exe" -i -h
            timeout /t 3 /nobreak >nul
            echo   [OK] VB-CABLE driver installed.
        ) else (
            echo   [WARN] VB-CABLE installer not found in archive.
        )
    ) else (
        echo   [WARN] Failed to download VB-CABLE. Run scripts\install_virtual_speaker.bat later.
    )
    rmdir /s /q "!VBWORK!" >nul 2>&1
)
python -c "from app.hardware import LaptopControlController; ok, msg = LaptopControlController.rename_virtual_speaker('VeloHUD Speaker'); print('  [OK]' if ok else '  [WARN]', msg)"

echo.
echo [6/6] Starting VeloHUD Server...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name like 'python%' AND CommandLine like '%server.py%'\" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
timeout /t 1 /nobreak >nul
start "" /b pythonw "%ROOT%\app\server.py"
timeout /t 2 /nobreak >nul

echo.
echo ============================================================
echo   SETUP COMPLETE! VeloHUD is ready:
echo ============================================================
powershell -NoProfile -Command "$ip = $null; try { $ip = (Find-NetRoute -RemoteIPAddress '8.8.8.8' -ErrorAction Stop | Select-Object -First 1).IPAddress } catch {}; if (-not $ip) { $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -notmatch 'Loopback|VirtualBox|VMware|vEthernet|WSL|Hyper-V|Bluetooth' -and $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '192.168.56.1' } | Select-Object -First 1).IPAddress }; if (-not $ip) { $ip = '127.0.0.1' }; Write-Host ('  VeloHUD Studio (PC) : http://127.0.0.1:8780/settings.html'); Write-Host ('  HUD HTTPS (Phone)   : https://' + $ip + ':8781/dash'); Write-Host ('  HUD HTTP  (Phone)   : http://' + $ip + ':8780/dash'); Write-Host ('  Local CA Cert       : http://' + $ip + ':8780/ca.crt')"
echo.
echo Optional tips:
echo  - Install MSI Afterburner for detailed CPU/GPU thermal telemetry.
echo  - Install OBS Studio if you want to route the iPhone camera to OBS Virtual Camera.
echo  - Next time, just double-click VeloHUD.exe (or run scripts\install_autostart.bat for logon auto-start).
echo.
pause
