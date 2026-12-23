"""Persistent per-machine settings store (config/settings.json)."""

import json
import os
import time

from app.state import BASE_DIR, OSD

CONFIG_DIR = os.path.join(BASE_DIR, "config")
os.makedirs(CONFIG_DIR, exist_ok=True)
SETTINGS_PATH = os.path.join(CONFIG_DIR, "settings.json")

_LEGACY_SETTINGS_PATH = os.path.join(BASE_DIR, "settings.json")
if os.path.isfile(_LEGACY_SETTINGS_PATH) and not os.path.isfile(SETTINGS_PATH):
    try:
        os.replace(_LEGACY_SETTINGS_PATH, SETTINGS_PATH)
    except OSError:
        pass

_SETTINGS_CACHE: dict | None = None
_SETTINGS_REV: int = int(time.time())

DEFAULT_SETTINGS = {
    "show_gpu": True,
    "show_cpu": True,
    "show_ram": True,
    "show_network": True,
    "show_fan": True,
    "show_power": True,
    "show_ctrl_volume": True,
    "show_ctrl_brightness": True,
    "show_ctrl_media": True,
    "show_ctrl_kbd": False,
    "show_ctrl_sys": True,
    "ctrl_layout": {
        "media": {"x": 0, "y": 0, "w": 5, "h": 4},
        "sys": {"x": 0, "y": 4, "w": 5, "h": 2},
        "kbd": {"x": 5, "y": 0, "w": 3, "h": 6},
        "brightness": {"x": 8, "y": 0, "w": 2, "h": 6},
        "volume": {"x": 10, "y": 0, "w": 2, "h": 6},
    },
    "ctrl_layout_portrait": {
        "media": {"x": 0, "y": 0, "w": 6, "h": 3},
        "kbd": {"x": 0, "y": 3, "w": 2, "h": 6},
        "brightness": {"x": 2, "y": 3, "w": 2, "h": 6},
        "volume": {"x": 4, "y": 3, "w": 2, "h": 6},
        "sys": {"x": 0, "y": 9, "w": 6, "h": 3},
    },
    "show_gpu_name": True,
    "show_gpu_temp": True,
    "show_gpu_load": True,
    "show_gpu_clock": True,
    "show_gpu_vram": True,
    "show_gpu_power": True,
    "show_cpu_temp": True,
    "show_cpu_load": True,
    "show_cpu_clock": True,
    "show_cpu_power": True,
    "show_fps": True,
    "show_ram_total": True,
    "show_ram_used": True,
    "show_ram_free": True,
    "show_net_down": True,
    "show_net_up": True,
    "show_battery": True,
    "show_graphs": True,
    "show_gpu_graph": True,
    "show_cpu_graph": True,
    "show_net_graph": True,
    "show_corner_accents": True,
    "oled_pixel_shift": True,
    "show_cpu_cores": False,
    "show_igpu": False,
    "show_gpu_memclk": False,
    "show_gpu_fan": False,
    "show_frametime": False,
    "show_ram_commit": False,
    "show_storage": False,
    "show_disk0": True,
    "show_disk1": True,
    "show_system_info": False,
    "card_order": ["cpu", "gpu", "ram", "net", "disk0", "disk1", "fan", "power", "fps"],
    "layout": {
        "cpu": {"x": 0, "y": 0, "w": 4, "h": 6},
        "gpu": {"x": 4, "y": 0, "w": 4, "h": 6},
        "ram": {"x": 8, "y": 0, "w": 4, "h": 2},
        "net": {"x": 8, "y": 2, "w": 4, "h": 2},
        "fan": {"x": 8, "y": 4, "w": 2, "h": 2},
        "power": {"x": 10, "y": 4, "w": 2, "h": 2},
        "fps": {"x": 6, "y": 0, "w": 2, "h": 1, "z": 10},
        "disk0": {"x": 8, "y": 4, "w": 2, "h": 2},
        "disk1": {"x": 10, "y": 4, "w": 2, "h": 2},
    },
    "layout_portrait": {
        "cpu": {"x": 0, "y": 0, "w": 3, "h": 5},
        "gpu": {"x": 3, "y": 0, "w": 3, "h": 5},
        "ram": {"x": 0, "y": 5, "w": 6, "h": 3},
        "net": {"x": 0, "y": 8, "w": 6, "h": 2},
        "fan": {"x": 0, "y": 10, "w": 3, "h": 2},
        "power": {"x": 3, "y": 10, "w": 3, "h": 2},
        "fps": {"x": 4, "y": 0, "w": 2, "h": 1, "z": 10},
        "disk0": {"x": 0, "y": 10, "w": 3, "h": 2},
        "disk1": {"x": 3, "y": 10, "w": 3, "h": 2},
    },
    "ram_style": "pie",
    "gpu_style": "arc",
    "cpu_style": "arc",
    "net_style": "chart",
    "disk_style": "chart",
    "color_theme": "msi",
    "osd_style": "capsule",
    "lock_font": "saira",
    "lock_italic": True,
    "lock_scale": 100,
    "lock_cat": True,
    "lock_cat_skin": "classic",
    "ui_template": "pure",
    "device_model": "auto",
    "layouts_by_template": {},
    "saved_grid_presets": [],
    "card_inner_order": {},
    "card_inner_layout": {},
    "refresh_ms": 1000,
    "warn_temp": 72,
    "hot_temp": 85,
    "speaker_eq": {
        "enabled": True,
        "preset": "flat",
        "gain": 0,
        "bands": [0, 0, 0, 0, 0, 0, 0],
    },
    "shortcuts": [
        {"id": "chrome",   "name": "Chrome",       "target": "chrome.exe",             "icon": "auto", "color": "#00e5ff"},
        {"id": "explorer", "name": "Files",        "target": "explorer.exe",           "icon": "auto", "color": "#ffb300"},
        {"id": "taskmgr",  "name": "Task Mgr",     "target": "taskmgr.exe",            "icon": "auto", "color": "#34d399"},
        {"id": "calc",     "name": "Calculator",   "target": "calc.exe",               "icon": "auto", "color": "#a855f7"},
        {"id": "notepad",  "name": "Notepad",      "target": "notepad.exe",            "icon": "auto", "color": "#60a5fa"},
        {"id": "youtube",  "name": "YouTube",      "target": "https://youtube.com",    "icon": "auto", "color": "#ff3b4e"},
        {"id": "spotify",  "name": "Spotify",      "target": "https://open.spotify.com", "icon": "auto", "color": "#10b981"},
        {"id": "settings", "name": "Win Settings", "target": "ms-settings:",           "icon": "app",  "color": "#94a3b8"},
    ],
}


def get_settings_rev() -> int:
    return _SETTINGS_REV


def load_settings() -> dict:
    global _SETTINGS_CACHE
    if _SETTINGS_CACHE is not None:
        return _SETTINGS_CACHE
    cfg = dict(DEFAULT_SETTINGS)
    try:
        if os.path.exists(SETTINGS_PATH):
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg.update(data)
    except Exception:
        pass
    _SETTINGS_CACHE = cfg
    return cfg


def save_settings(new_cfg: dict) -> dict:
    global _SETTINGS_CACHE, _SETTINGS_REV
    cfg = dict(load_settings())
    for k in DEFAULT_SETTINGS:
        if k in new_cfg:
            cfg[k] = new_cfg[k]
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    _SETTINGS_CACHE = cfg
    _SETTINGS_REV += 1
    try:
        if "osd_style" in cfg:
            OSD.set_style(str(cfg["osd_style"]))
    except Exception:
        pass
    return cfg
