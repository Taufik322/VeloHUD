<div align="center">
  <img src="assets/icons/velohud-logo.png" alt="VeloHUD Logo" width="112" height="112" />
  <h1>VeloHUD</h1>
  <p><strong>Pure OLED Hardware Telemetry HUD, Stream Deck, Control Center, 144Hz Native GPU OSD &amp; Lockscreen Companion</strong><br/>Responsive PWA for any Android, iPhone, Tablet, or Mini HDMI Display on Windows 11</p>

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

### Mobile / Secondary Display (Pure OLED)

| Live Hardware Telemetry HUD | Control Center v5 (Audio, Brightness &amp; System) |
| :---: | :---: |
| ![VeloHUD Mobile HUD](assets/preview/hud-landscape.png) | ![VeloHUD Control Center v5](assets/preview/control-center.png) |
| Real-time CPU, GPU, RAM, SSD, Network, Power Plan &amp; Fan Mode | Media transport, quick system keys, multi-monitor DDC/CI &amp; per-app mixer |

| Stream Deck / App Shortcuts (Ambient Icon Glow) | OLED Standby Lockscreen &amp; 2D Vector Cat |
| :---: | :---: |
| ![VeloHUD Shortcuts Deck](assets/preview/shortcuts-deck.png) | ![VeloHUD Standby Lockscreen with 2D Cat](assets/preview/lockscreen-cat.png) |
| Multi-page swipeable app launcher with color-matched ambient glow | Instant Windows Lock sync, Nike-style clock &amp; interactive 2D vector cat |

### VeloHUD Studio (Desktop Command Center)

| Visual Layout Editor (Universal Device Profiles) | Themes &amp; Lockscreen Studio |
| :---: | :---: |
| ![VeloHUD Studio Layout Editor](assets/preview/studio-layout.png) | ![VeloHUD Studio Themes](assets/preview/studio-themes.png) |
| Drag-and-drop 12×6 / 6×12 grid, inner-card builder &amp; live preview | 5 color palettes, 12 visual templates, 16 lockscreen fonts &amp; 4 cat coats |

| Shortcuts Deck Editor | Command Center &amp; Hardware Overview |
| :---: | :---: |
| ![VeloHUD Studio Shortcuts](assets/preview/studio-shortcuts.png) | ![VeloHUD Studio Overview](assets/preview/studio-overview.png) |
| Drag-and-resize tiles, custom icons, wallpapers &amp; background dim | Hardware toggles, 144Hz WPF GPU OSD styles, thermal thresholds &amp; backups |

---

## Complete Feature List

- **Live Hardware Telemetry HUD**
  - Real-time CPU, GPU, RAM, Disk 0/1 I/O, Network, FPS, Battery, Fan Mode (`Silent` / `Balanced` / `Turbo`), and Windows Power Plan (`Minimal` / `Balanced` / `Ultimate`).
  - **5 color palettes**, **12 visual templates** (Pure Ring, Flat, Tachometer, Minimal, Liquid, Dot Matrix, and more), and OLED burn-in pixel shift.
  - **4 universal device profiles** (`Universal / Android`, `iPhone Dynamic Island`, `iPhone Notch`, `Tablet / Mini Display`) with independent Landscape (`12×6`) and Portrait (`6×12`) layouts.
- **Stream Deck / App Shortcuts Deck**
  - Multi-page swipeable launcher deck with drag-and-resize tiles and separate Landscape &amp; Portrait layouts.
  - Launches Windows apps (`.exe`), `.lnk` shortcuts, folders, scripts, and URLs with automatic native icon extraction (including mapped network drives).
  - Supports custom uploaded icons, custom background wallpapers with adjustable dim level, and color-matched **Ambient Icon Glow**.
- **Control Center v5 (Pure OLED)**
  - Monochrome Volume &amp; Brightness touch pillars supporting multi-monitor **DDC/CI** and native Win32 `\\.\LCD` IOCTL.
  - Spring-animated **Per-App Audio Mixer** with native Windows `.exe` icons and **Audio Output Device Switcher** (Speakers / Headset / Monitor / Bluetooth / `VeloHUD Speaker`).
  - Media Transport (Play/Pause/Prev/Next) with **Now Playing synced lyrics** and **HD / animated cover art**.
  - Global Mic Mute, Windows 11 Night Light, Display Project Mode (`PC Only` / `Duplicate` / `Extend` / `2nd Only`), optional Laptop Keyboard Backlight, plus Lock / Display Off / Snip / Sleep actions.
- **Wireless Phone Speaker + 7-Band EQ**
  - Streams Windows audio live to your phone over low-latency WebSocket (`/api/audio/ws`) with a built-in **7-band equalizer**.
  - Optional dedicated **`VeloHUD Speaker`** virtual output (WHQL-signed VB-CABLE, included as a default option in `Setup.exe` and `scripts/setup.bat`) with **2-way real-time sync** between Windows Sound Output (`Win + Ctrl + V`) and the phone **`SPKR`** button — laptop speakers stay completely silent while streaming.
- **Live Process Manager &amp; Remote Task Killer**
  - Live process list sorted by RAM or CPU, grouped or flat view, Pause/Freeze toggle, and 1-tap remote End Task (`/api/procs/kill`).
- **OLED Standby Lockscreen + Interactive 2D Vector Cat**
  - Instant SSE push (`/api/lock_stream`) on Windows Lock/Unlock (`WTSSessionInfoEx`), Sleep, Shutdown, and Restart — automatically blocking remote control, app launch, and task-kill endpoints while the PC is locked.
  - **16 display fonts** with Italic/Normal toggle, live clock scale (`60%–180%`), and OLED burn-in pixel shift.
  - **Interactive 2D Vector Cat (`assets/js/lock_cat.js`)** — 4 coats (Orange Tabby, Tuxedo, OLED Black, Theme Accent); roams, loafs, sleeps, stretches, grooms, kneads, hides &amp; peeks from all 4 screen edges, perches on top of the clock/date with physical bounce/nudge reactions, and responds to petting, pick-up *dangle*, and hold-to-drag laser pointer.
- **Wireless Phone Webcam Bridge**
  - Low-latency binary WebSocket JPEG stream over local HTTPS (`:8781`), live MJPEG feed (`/api/cam/mjpeg`), and direct **OBS Virtual Camera** bridge (`pyvirtualcam`) for Zoom, Meet, and Discord.
- **144Hz Native GPU WPF OSD &amp; Dark Rounded Windows 11 Tray**
  - Zero-delay UDP (`127.0.0.1:8789`) hardware overlay (`osd/osd_host.cs`) with 4 styles (Capsule, ROG, Minimal, Dynamic Island Notch).
  - Custom dark-mode rounded Windows 11 System Tray menu (`osd/tray_host.cs`) for quick Studio/HUD launch, **Connect Phone (QR)** pairing, server restart, and clean exit.
- **VeloHUD Studio (`settings.html`) &amp; Offline QR Pairing**
  - 5-tab desktop command center: **Overview**, **Layout Editor** (12×6 / 6×12 grid + inner-card 6×6 builder + saved presets), **Themes &amp; Lockscreen Studio**, **Shortcuts Deck Editor**, and **Webcam Bridge**, with JSON settings export/import.
  - Built-in **100% offline QR Code Pairing modal** (zero external QR APIs) with instant tabs for HTTP HUD, HTTPS HUD, and iOS Local CA (`/ca.crt`).

---

## Project Structure

| Path | Description |
| :--- | :--- |
| `Setup.exe` | Dark-mode Windows 11 GUI first-time installer (Python, deps, Firewall, `VeloHUD Speaker`, Auto-Start &amp; QR launch) |
| `VeloHUD.exe` | Native silent launcher at root (starts server, OSD, Tray &amp; opens VeloHUD Studio) |
| `Uninstall.exe` | Dark-mode Windows 11 GUI uninstaller at root (or CLI via `scripts/uninstall.bat`) |
| `scripts/` | Maintenance &amp; build scripts (`setup.bat`, `start_dashboard.bat`, `stop_dashboard.bat`, `install_virtual_speaker.bat`, `install_autostart.bat`, `uninstall_autostart.bat`, `uninstall.bat`, `build_release.ps1`) |
| `app/` | Modular Python backend (`server.py`, `telemetry.py`, `hardware.py`, `audio_stream.py`, `media_session.py`, `shortcuts.py`, `webcam.py`, `processes.py`, `lock_watcher.py`, `settings_store.py`) |
| `pages/` | HTML views: `index.html` (HUD, Control Center, Shortcuts, Process Manager &amp; Lockscreen PWA), `settings.html` (VeloHUD Studio), `cam.html`, `cam-view.html` |
| `assets/` | Frontend CSS, JS (`dashboard.js`, `lock_cat.js`, `settings.js`, `qr.js`), PWA icons, README previews &amp; user uploads |
| `config/settings.example.json` | Sample layout &amp; theme configuration (`config/settings.json` is gitignored per machine) |
| `osd/` | Native Windows helpers: launcher (`launcher.cs`), 144Hz WPF GPU OSD (`osd_host.cs`), dark Windows 11 System Tray (`tray_host.cs`), and fan control |

---

## Quick Start (Windows)

1. **Download or Clone** — Download the latest **Portable Release ZIP** from [GitHub Releases](https://github.com/Taufik322/VeloHUD/releases) (pre-compiled OSD &amp; Tray included) or clone this repo.
2. **First-time PC setup** — Double-click **`Setup.exe`** (or run `scripts\setup.bat`) to install Python dependencies (`psutil`, `pillow`, `numpy`, `pyvirtualcam`, `pyaudiowpatch`, `winrt-*`), open Windows Firewall ports (`8780` &amp; `8781`), optionally install the dedicated **`VeloHUD Speaker`** virtual audio output (checked by default), register optional Auto-Start, and launch QR Phone Pairing.
3. **Start VeloHUD** — Double-click **`VeloHUD.exe`** (or run `scripts\start_dashboard.bat`) to silently launch the HTTP (`:8780`) &amp; HTTPS (`:8781`) servers, native OSD, System Tray, and open VeloHUD Studio.
4. **Connect Phone / Tablet** — Click **Connect Phone** in VeloHUD Studio (`http://127.0.0.1:8780/settings.html`) or right-click the System Tray icon → **Connect Phone (QR)**, then scan the QR code on the same Wi-Fi network.
   *(Tip: Tap **Add to Home Screen** in Safari / Chrome for full-screen Pure OLED PWA mode. For trusted HTTPS / Wireless Webcam on iOS, scan the **iOS Local CA** tab once and enable trust under **Settings → General → About → Certificate Trust Settings**.)*
5. **Auto-start on Windows logon (optional):** Run `scripts\install_autostart.bat` to launch VeloHUD silently with Administrator privileges on sign-in (no UAC prompt).

---

## Uninstall

To cleanly remove VeloHUD from your PC, double-click **`Uninstall.exe`** (dark-mode GUI) or run **`scripts\uninstall.bat`** (as Administrator):

- Stops all running VeloHUD background services (`app/server.py`, `osd_host.exe`, `tray_host.exe`, and `typeperf.exe`).
- Deletes Windows Auto-Start Scheduled Tasks (`VeloHUDAutoStart`) and Windows Firewall rules (ports `8780` &amp; `8781`).
- Cleans up auto-generated local HTTPS certificates (`certs/`), icon caches (`icon_cache/`), and `__pycache__/`.
- Prompts interactively whether to also remove personal settings (`config/settings.json` &amp; `assets/uploads/`) and Python `pip` packages (`psutil`, `pillow`, `numpy`, `pyvirtualcam`, `pyaudiowpatch`).
- After completion, you can safely delete the project folder (and optionally remove the local CA profile on iOS under **Settings → General → VPN &amp; Device Management**).

---

## Optional Add-ons (Unlock Full Potential)

VeloHUD works out of the box after running `setup.bat`, and you can install these optional tools to unlock extra hardware capabilities:

| Software | Purpose | Without It |
| :--- | :--- | :--- |
| **[MSI Afterburner](https://www.msi.com/Landing/afterburner/graphics-cards)** | Detailed CPU/GPU temperature, clock, wattage &amp; FPS telemetry (`MAHMSharedMemory`) | Falls back automatically to `nvidia-smi` &amp; Windows WMI |
| **[OBS Studio](https://obsproject.com/)** | Routes the **Wireless Phone Webcam** (`/cam`) into OBS Virtual Camera for Zoom, Meet &amp; Discord | All HUD, Control Center, Shortcuts &amp; Lockscreen features still work |
| **Dedicated `VeloHUD Speaker`** *(included in `Setup.exe` / `scripts/install_virtual_speaker.bat`)* | Installs the free WHQL-signed **VB-CABLE** virtual audio driver and renames it to **`VeloHUD Speaker`** so Windows routes audio exclusively to your phone with **2-way sync** (zero laptop speaker bleed) | Wireless Phone Speaker mirrors your active Windows output via WASAPI Loopback |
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
