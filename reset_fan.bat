@echo off
title Reset Fan (No Sleep) - ASUS TUF FX505GD
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo ============================================================
echo  ASUS TUF FX505GD - Reset Fan Trigger (TANPA SLEEP)
echo ============================================================
echo.

echo [1/4] Restart 5 device ACPI Fan (PNP0C0B)...
for %%I in (0 1 2 3 4) do (
    pnputil /restart-device "ACPI\PNP0C0B\%%I" >nul 2>&1
)
pnputil /restart-device "ACPI\ASUS1000\2&DABA3FF&0" >nul 2>&1
echo   - Selesai

echo [2/4] Refresh Power Plan (trigger ACPI thermal policy)...
powercfg /setactive 8aaf1aa6-7a10-4e38-bd8d-194107e5e54c >nul 2>&1
timeout /t 1 /nobreak >nul
powercfg /setactive 381b4222-f694-41f0-9685-ff5bb260df2e >nul 2>&1
echo   - Selesai

echo [3/4] Kirim ATKACPI INIT ^& cycle profil fan (Turbo -^> Balanced -^> Silent)...
python -c "import ctypes, struct, time; k32 = ctypes.WinDLL('kernel32', use_last_error=True); k32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]; k32.CreateFileW.restype = ctypes.c_void_p; k32.DeviceIoControl.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]; k32.DeviceIoControl.restype = ctypes.c_int; k32.CloseHandle.argtypes = [ctypes.c_void_p]; h = k32.CreateFileW(r'\\.\ATKACPI', 0xC0000000, 3, None, 3, 0, None); out = ctypes.create_string_buffer(64); ret = ctypes.c_uint32(0); k32.DeviceIoControl(h, 0x0022240C, struct.pack('<4sII', b'INIT', 4, 0), 12, out, 64, ctypes.byref(ret), None); time.sleep(0.3); [ (k32.DeviceIoControl(h, 0x0022240C, struct.pack('<4sIII', b'DEVS', 8, 0x00110018, m), 16, out, 64, ctypes.byref(ret), None), time.sleep(0.8)) for m in (1, 0, 2) ]; k32.CloseHandle(h)"
echo   - Selesai

echo [4/4] Sinkronkan status Fan Mode di dashboard ke SILENT...
powershell -NoProfile -Command "try { Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8780/api/fan -ContentType 'application/json' -Body '{\"mode\":\"silent\"}' | Out-Null } catch {}"

echo.
echo ============================================================
echo  SELESAI! Tunggu 5-10 detik dan cek suara kipas.
echo ============================================================
timeout /t 3 >nul
