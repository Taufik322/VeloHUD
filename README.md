<div align="center">
  <img src="assets/icons/velohud-logo.png" alt="VeloHUD Logo" width="112" height="112" />
  <h1>VeloHUD</h1>
  <p><strong>Pure OLED Hardware Telemetry HUD, Control Deck, 144Hz Native GPU OSD &amp; Lockscreen Companion</strong><br/>Responsive PWA for any Android, iPhone, Tablet, or Mini HDMI Display on Windows 11</p>

  <p>
    <img src="https://img.shields.io/badge/Windows-11-0078D4?style=flat-square&logo=windows11&logoColor=white" alt="Windows 11" />
    <img src="https://img.shields.io/badge/Client-Android%20%7C%20iOS%20%7C%20Tablet%20PWA-000000?style=flat-square" alt="Universal PWA" />
    <img src="https://img.shields.io/badge/Display-Pure%20OLED-c8ff2e?style=flat-square&labelColor=111111" alt="Pure OLED" />
    <img src="https://img.shields.io/badge/OSD-144Hz%20WPF%20GPU-38bdf8?style=flat-square&labelColor=111111" alt="144Hz WPF OSD" />
    <img src="https://img.shields.io/badge/Frontend-Zero%20Dependencies-22c55e?style=flat-square&labelColor=111111" alt="Zero Dependencies" />
  </p>
</div>

---

## Preview

| Pure OLED Mobile HUD (Landscape) | OLED Standby Lockscreen &amp; 2D Cat |
| :---: | :---: |
| ![VeloHUD Mobile HUD](assets/preview/hud-landscape.png) | ![VeloHUD Standby Lockscreen with 2D Cat](assets/preview/lockscreen-cat.png) |
| Real-time CPU, GPU, RAM, SSD, Network, Power Plan &amp; Fan Mode | Instant PC Lock sync with Nike-style clock &amp; interactive 2D vector cat |

| VeloHUD Studio — Visual Layout Editor | VeloHUD Studio — Command Center |
| :---: | :---: |
| ![VeloHUD Studio Layout Editor](assets/preview/studio-layout.png) | ![VeloHUD Studio Overview](assets/preview/studio-overview.png) |
| Drag-and-drop 12×6 grid editor with live iPhone preview | Hardware controls, 144Hz GPU OSD styles &amp; backup presets |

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
| `*.bat` | Root launcher scripts (`setup`, `start_dashboard`, `stop_dashboard`, `install_autostart`, `uninstall_autostart`) |
| `app/server.py` | Local HTTP (`:8780`) & HTTPS (`:8781`) telemetry, SSE lock stream, audio mixer & webcam server |
| `pages/` | HTML views: `index.html` (HUD & Lockscreen PWA), `settings.html` (VeloHUD Studio), `cam.html`, `cam-view.html` |
| `assets/` | Frontend CSS, JS (`dashboard.js`, `lock_cat.js`, `settings.js`), PWA icons & user uploads |
| `config/settings.example.json` | Sample layout & theme configuration (`config/settings.json` is gitignored per machine) |
| `osd/` | Native Windows helpers: 144Hz WPF GPU OSD (`osd_host.cs`), System Tray (`tray_host.cs`), and fan control |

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
   *(Tip: Tap Share → **Add to Home Screen** in Safari for full-screen Pure OLED PWA mode. For trusted HTTPS / Wireless Webcam on iOS, install the auto-generated local CA once from `http://<PC-LAN-IP>:8780/ca.crt` and enable it under **Settings → General → About → Certificate Trust Settings**.)*
5. **Auto-start on Windows logon (optional):** Run `install_autostart.bat` to launch VeloHUD silently with Administrator privileges on sign-in (no UAC prompt).

---

## Optional Add-ons (Unlock Full Potential)

VeloHUD works out of the box after running `setup.bat`, and you can install these optional tools to unlock extra hardware capabilities:

| Software | Purpose | Without It |
| :--- | :--- | :--- |
| **[MSI Afterburner](https://www.msi.com/Landing/afterburner/graphics-cards)** | Detailed CPU/GPU temperature, clock, wattage &amp; FPS telemetry (`MAHMSharedMemory`) | Falls back automatically to `nvidia-smi` &amp; Windows WMI |
| **[OBS Studio](https://obsproject.com/)** | Routes the **Wireless iPhone Webcam** (`/cam`) into OBS Virtual Camera for Zoom, Meet &amp; Discord | All HUD, Control Center &amp; Lockscreen features still work |
| **[Git for Windows](https://git-scm.com/downloads/win)** *(or OpenSSL)* | Auto-generates local HTTPS certificates (`:8781`) for trusted iOS PWA &amp; Webcam | Runs over local HTTP (`:8780`) |

---

## Compiling Native C# Helpers *(For Developers)*

> `setup.bat` compiles `osd_host.exe` and `tray_host.exe` automatically during first-time setup. You only need these commands if you modify the `.cs` source files manually.

```powershell
$wpf = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF"
$csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"

# 144Hz GPU WPF OSD
& $csc /nologo /target:winexe /optimize+ /out:osd\osd_host.exe /r:"$wpf\PresentationCore.dll" /r:"$wpf\PresentationFramework.dll" /r:"$wpf\WindowsBase.dll" /r:"System.Xaml.dll" osd\osd_host.cs

# Dark Rounded System Tray Host
& $csc /nologo /target:winexe /optimize+ /out:osd\tray_host.exe /r:System.Windows.Forms.dll /r:System.Drawing.dll osd\tray_host.cs
```
