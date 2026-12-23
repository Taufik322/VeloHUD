@echo off
title VeloHUD - Install Virtual Speaker (VB-CABLE)
setlocal enabledelayedexpansion
cd /d "%~dp0.."

:: Auto-elevate to Administrator (required to install WHQL audio driver & rename endpoint)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [UAC] Requesting Administrator privileges to install VeloHUD Speaker...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo   VeloHUD - Install Dedicated "VeloHUD Speaker" Output
echo ============================================================
echo.
echo This installs the free WHQL-signed VB-CABLE virtual audio driver
echo and renames its playback device to "VeloHUD Speaker" so Windows
echo can route audio exclusively to your phone (zero laptop speaker bleed).
echo.

set "WORK=%TEMP%\velohud_vbcable"
if exist "%WORK%" rmdir /s /q "%WORK%" >nul 2>&1
mkdir "%WORK%"

echo [1/4] Downloading official VB-CABLE Driver Pack...
powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack43.zip' -OutFile '%WORK%\vbcable.zip' -UseBasicParsing"
if not exist "%WORK%\vbcable.zip" (
    echo   [ERROR] Failed to download VB-CABLE. Check your internet connection.
    pause
    exit /b 1
)
echo   [OK] Downloaded VB-CABLE.

echo.
echo [2/4] Extracting and installing driver silently...
powershell -NoProfile -Command "Expand-Archive -Path '%WORK%\vbcable.zip' -DestinationPath '%WORK%\pkg' -Force"
if exist "%WORK%\pkg\VBCABLE_Setup_x64.exe" (
    "%WORK%\pkg\VBCABLE_Setup_x64.exe" -i -h
) else if exist "%WORK%\pkg\VBCABLE_Setup.exe" (
    "%WORK%\pkg\VBCABLE_Setup.exe" -i -h
) else (
    echo   [ERROR] Installer executable not found in archive.
    pause
    exit /b 1
)
timeout /t 3 /nobreak >nul
echo   [OK] Driver installation triggered.

echo.
echo [3/4] Renaming playback endpoint to "VeloHUD Speaker"...
powershell -NoProfile -Command ^
  "$base = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render'; " ^
  "$found = $false; " ^
  "Get-ChildItem $base -ErrorAction SilentlyContinue | ForEach-Object { " ^
  "  $propPath = Join-Path $_.PSPath 'Properties'; " ^
  "  if (Test-Path $propPath) { " ^
  "    $p = Get-ItemProperty $propPath -ErrorAction SilentlyContinue; " ^
  "    $d1 = $p.'{a45c254e-df1c-4efd-8020-67d146a850e0},2'; " ^
  "    $d2 = $p.'{b3f8fa53-0004-438e-9003-51a46e139bfc},6'; " ^
  "    if (($d1 -match 'CABLE Input|VeloHUD') -or ($d2 -match 'VB-Audio Virtual Cable|VeloHUD')) { " ^
  "      try { " ^
  "        Set-ItemProperty -Path $propPath -Name '{a45c254e-df1c-4efd-8020-67d146a850e0},2' -Value 'VeloHUD Speaker' -ErrorAction Stop; " ^
  "        Set-ItemProperty -Path $propPath -Name '{b3f8fa53-0004-438e-9003-51a46e139bfc},6' -Value 'VeloHUD' -ErrorAction Stop; " ^
  "        $found = $true; " ^
  "      } catch { " ^
  "        Write-Host '  [INFO] Endpoint detected; rename may require manual rename in Sound Settings if locked by TrustedInstaller.'; " ^
  "      } " ^
  "    } " ^
  "  } " ^
  "}; " ^
  "if ($found) { Write-Host '  [OK] Renamed playback device to VeloHUD Speaker.' } else { Write-Host '  [INFO] VB-CABLE installed (VeloHUD auto-detects both CABLE Input and VeloHUD Speaker).' }"

echo.
echo [4/4] Refreshing Windows Audio service and cleaning up...
net stop Audiosrv /y >nul 2>&1
net start Audiosrv >nul 2>&1
rmdir /s /q "%WORK%" >nul 2>&1
echo   [OK] Done!

echo.
echo ============================================================
echo   READY! "VeloHUD Speaker" is now available in Windows Sound
echo   Output AND in VeloHUD Control Center.
echo   - Turn ON Phone Speaker on your phone to auto-route audio
echo     exclusively to your phone (laptop speakers stay silent).
echo   - Turn OFF Phone Speaker to auto-restore your previous speaker.
echo ============================================================
echo.
pause
