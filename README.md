# VeloHUD

Pure OLED mobile telemetry dashboard, PC/Laptop remote control deck, 144Hz native GPU OSD, per-app Windows audio mixer, and wireless iPhone webcam — designed for iPhone (landscape & portrait) and Windows 11.

## Features

- **Live Hardware Telemetry**: Real-time CPU, GPU, RAM, Disk I/O, Network, FPS, Battery, Fan Mode, and Power Plan with 10+ UI templates and color themes.
- **Control Center v5 (Pure OLED)**:
  - Full-height monochrome white Volume & Brightness pillars (multi-monitor DDC/CI + native Win32 `\\.\LCD` IOCTL).
  - Floating spring-animated **Per-App Audio Mixer** with real Windows `.exe` app icons and **Audio Output Device Switcher** (Speakers / Headset / Monitor / Bluetooth).
  - **ASUS Keyboard Backlight** 4-step dimmer, **Media Transport**, **Global Mic Mute**, **Windows 11 Night Light**, **Display Project Mode** (`PC Only` / `Duplicate` / `Extend` / `2nd Only`), **Lock / Display Off / Snip / Sleep**.
- **144Hz Native GPU WPF OSD (`osd/osd_host.cs`)**: Zero-delay hardware-accelerated on-screen display over UDP (`127.0.0.1:8789`) with 4 selectable styles (Capsule, ROG, Minimal, Dynamic Island Notch) for Volume, Brightness, Fan, Power, KBD, Mic, Audio Output, Night Light, Project, Media, and System actions.
- **OLED Standby Lockscreen**: Instant SSE (`/api/lock_stream`) push lock/unlock + Win32 `WM_POWERBROADCAST` & `WM_ENDSESSION` detection for Sleep, Shutdown, and Restart, with 16 font styles, adjustable clock size, interactive 2D vector cat companion, and burn-in pixel shift.
- **Wireless iPhone Webcam**: Low-latency binary WebSocket JPEG stream over local HTTPS (`:8781`) with background streaming support.
- **VeloHUD Studio (`settings.html`)**: Drag-and-drop 12×6 / 6×12 grid layout editor, inner card layout builder, live preview, theme & lockscreen studio, and Stream Deck shortcut launcher.

## Quick Start (Windows)

1. Run `setup_pc_baru.bat` on a new PC to install Python dependencies and configure firewall/HTTPS certificates.
2. Run `start_dashboard.bat` to start the HTTP (`:8780`) and HTTPS (`:8781`) server + native OSD & System Tray host.
3. Open **VeloHUD Studio** on PC: `http://127.0.0.1:8780/settings.html`
4. Open **Dashboard** on iPhone: `https://<PC-LAN-IP>:8781/dash`

## Compiling Native C# Helpers

```powershell
$wpf = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF"
C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:winexe /optimize+ /out:osd\osd_host.exe /r:"$wpf\PresentationCore.dll" /r:"$wpf\PresentationFramework.dll" /r:"$wpf\WindowsBase.dll" /r:"System.Xaml.dll" osd\osd_host.cs
```
