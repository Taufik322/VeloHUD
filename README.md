<div align="center">
  <img src="assets/icons/velohud-logo.png" alt="VeloHUD Logo" width="112" height="112" />
  <h1>VeloHUD</h1>
  <p><strong>Pure OLED Hardware Telemetry HUD, Control Deck, 144Hz Native GPU OSD &amp; Lockscreen Companion</strong><br/>Designed for iPhone (Landscape &amp; Portrait PWA) and Windows 11</p>

  <p>
    <img src="https://img.shields.io/badge/Windows-11-0078D4?style=flat-square&logo=windows11&logoColor=white" alt="Windows 11" />
    <img src="https://img.shields.io/badge/iOS-Safari%20PWA-000000?style=flat-square&logo=apple&logoColor=white" alt="iOS PWA" />
    <img src="https://img.shields.io/badge/Display-Pure%20OLED-c8ff2e?style=flat-square&labelColor=111111" alt="Pure OLED" />
    <img src="https://img.shields.io/badge/OSD-144Hz%20WPF%20GPU-38bdf8?style=flat-square&labelColor=111111" alt="144Hz WPF OSD" />
    <img src="https://img.shields.io/badge/Frontend-Zero%20Dependencies-22c55e?style=flat-square&labelColor=111111" alt="Zero Dependencies" />
  </p>
</div>

---

## Highlights

- **Live Hardware Telemetry HUD** — Real-time CPU, GPU, RAM, Disk I/O, Network, FPS, Battery, Fan Mode, and Power Plan with **5 color palettes** and **12 visual templates** (Pure Ring, Flat, Tachometer, Minimal, Liquid, Dot Matrix, and more).
- **Control Center v5 (Pure OLED)**
  - Monochrome Volume & Brightness pillars (multi-monitor DDC/CI + native Win32 `\\.\LCD` IOCTL).
  - Spring-animated **Per-App Audio Mixer** with native Windows `.exe` icons and **Audio Output Device Switcher** (Speakers / Headset / Monitor / Bluetooth).
  - Media Transport, Global Mic Mute, Windows 11 Night Light, Display Project Mode (`PC Only` / `Duplicate` / `Extend` / `2nd Only`), optional Laptop Keyboard Backlight, plus Lock / Display Off / Snip / Sleep actions.
- **OLED Standby Lockscreen + Interactive 2D Vector Cat**
  - Instant SSE push (`/api/lock_stream`) on Windows Lock/Unlock (`WTSSessionInfoEx`), Sleep, Shutdown, and Restart.
  - **16 display fonts** with Italic/Normal toggle, live clock scale (`60%–180%`), and OLED burn-in pixel shift.
  - **Interactive 2D Vector Cat Companion (`assets/js/lock_cat.js`)** — roams, loafs, sleeps, stretches, grooms, kneads, hides & peeks from all 4 screen edges, perches on top of the clock/date with physical bounce/nudge reactions, responds to petting, pick-up *dangle*, and hold-to-drag laser pointer.
- **144Hz Native GPU WPF OSD (`osd/osd_host.cs`)** — Zero-delay UDP (`127.0.0.1:8789`) on-screen display with 4 styles (Capsule, ROG, Minimal, Dynamic Island Notch).
- **Wireless iPhone Webcam** — Low-latency binary WebSocket JPEG stream over local HTTPS (`:8781`).
- **VeloHUD Studio (`settings.html`)** — Drag-and-drop 12×6 / 6×12 grid layout editor, inner-card 6×6 builder, live iPhone preview, Themes & Lockscreen Studio, and Stream Deck shortcut manager with Ambient Icon Glow.

---

## Project Structure

| Path | Description |
| :--- | :--- |
| `server.py` | Local HTTP (`:8780`) & HTTPS (`:8781`) telemetry, SSE lock stream, audio mixer & webcam server |
| `index.html` | Pure OLED mobile HUD dashboard & Standby Lockscreen PWA |
| `settings.html` | **VeloHUD Studio** desktop command center & visual layout editor |
| `assets/js/dashboard.js` | Real-time telemetry renderer, Control Center v5 & SSE lock client |
| `assets/js/lock_cat.js` | Zero-dependency 2D vector kawaii lockscreen cat engine |
| `assets/js/settings.js` | Drag-and-drop layout builder, shortcut editor & Themes Studio logic |
| `osd/osd_host.cs` | 144Hz native C# WPF GPU OSD overlay |
| `osd/tray_host.cs` | Windows System Tray host for quick start/restart & Studio shortcut |
| `settings.example.json` | Sample layout & theme configuration (`settings.json` is gitignored per machine) |

---

## Quick Start (Windows)

1. **First-time PC setup** — Run `setup.bat` to install Python dependencies and configure Windows Firewall rules & HTTPS certificates.
2. **Start VeloHUD** — Run `start_dashboard.bat` to launch the HTTP (`:8780`) & HTTPS (`:8781`) servers, native OSD, and System Tray host.
3. **Open VeloHUD Studio (PC):**
   ```text
   http://127.0.0.1:8780/settings.html
   ```
4. **Open VeloHUD (iPhone):**
   ```text
   https://<PC-LAN-IP>:8781/dash
   ```
   *(Tip: Tap Share → **Add to Home Screen** in Safari for full-screen Pure OLED PWA mode.)*

---

## Compiling Native C# Helpers

```powershell
$wpf = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF"
C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:winexe /optimize+ /out:osd\osd_host.exe /r:"$wpf\PresentationCore.dll" /r:"$wpf\PresentationFramework.dll" /r:"$wpf\WindowsBase.dll" /r:"System.Xaml.dll" osd\osd_host.cs
```
