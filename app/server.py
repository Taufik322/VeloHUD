"""VeloHUD — Lightweight Windows system telemetry, control deck & webcam HTTP/HTTPS server."""

import base64
import csv
import ctypes
import hashlib
import io
import json
import math
import mmap
import os
import re
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import winreg
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psutil

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

try:
    from osd import OSD
except Exception:
    class _DummyOSD:
        def show(self, *_args, **_kwargs) -> None:
            pass
    OSD = _DummyOSD()

HOST = "0.0.0.0"
PORT = 8780
HTTPS_PORT = 8781
FLT_SENTINEL = 1e30
_LAST_METRICS_REQ: float = time.monotonic()


def _cstr(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace").strip()


def _valid(val: float) -> bool:
    return not (math.isnan(val) or math.isinf(val) or abs(val) >= FLT_SENTINEL)


def read_mahm() -> dict:
    """Read MSI Afterburner MAHMSharedMemory if available."""
    try:
        hdr_map = mmap.mmap(-1, 32, "MAHMSharedMemory", access=mmap.ACCESS_READ)
        hdr_bytes = hdr_map.read(32)
        hdr_map.close()
    except OSError:
        return {"active": False}

    sig, ver, hdr_sz, n_ent, ent_sz, ts, n_gpu, gpu_sz = struct.unpack("<8I", hdr_bytes)
    if sig != 0x4D41484D or n_ent == 0:
        return {"active": False}

    total_size = hdr_sz + n_ent * ent_sz + n_gpu * gpu_sz
    try:
        full_map = mmap.mmap(-1, total_size, "MAHMSharedMemory", access=mmap.ACCESS_READ)
        buf = full_map.read(total_size)
        full_map.close()
    except OSError:
        return {"active": False}

    gpus = {}
    gpu_base = hdr_sz + n_ent * ent_sz
    for g in range(n_gpu):
        off = gpu_base + g * gpu_sz
        if off + gpu_sz > len(buf):
            break
        device = _cstr(buf[off + 520 : off + 780])
        family = _cstr(buf[off + 260 : off + 520])
        mem_kb = struct.unpack("<I", buf[off + 1300 : off + 1304])[0] if gpu_sz >= 1304 else 0
        gpus[g] = {
            "index": g,
            "name": device or family or f"GPU {g + 1}",
            "vram_total_mb": round(mem_kb / 1024.0, 1) if mem_kb > 0 else None,
        }

    cpu_cores: dict[int, dict] = {}
    cpu_summary: dict = {}
    fps_data: dict = {}
    ram_data: dict = {}

    for i in range(n_ent):
        off = hdr_sz + i * ent_sz
        if off + 1324 > len(buf):
            break
        name = _cstr(buf[off : off + 260])
        unit = _cstr(buf[off + 260 : off + 520])
        val, _mn, _mx, _flags, gpu_idx, _src_id = struct.unpack(
            "<3f3I", buf[off + 1300 : off + 1324]
        )
        if not _valid(val):
            continue
        val_r = round(val, 2)
        low = name.lower()

        # GPU metrics (GPU1 -> index 0, GPU2 -> index 1, etc.)
        if low.startswith("gpu") and len(low) > 3 and low[3].isdigit():
            parts = low.split(" ", 1)
            idx = int(parts[0][3:]) - 1
            metric = parts[1] if len(parts) > 1 else ""
            gobj = gpus.setdefault(idx, {"index": idx, "name": f"GPU {idx + 1}"})
            mapping = {
                "temperature": "temperature",
                "usage": "usage",
                "fb usage": "fb_usage",
                "vid usage": "vid_usage",
                "bus usage": "bus_usage",
                "memory usage": "memory_usage_mb",
                "dedicated memory usage": "dedicated_memory_mb",
                "shared memory usage": "shared_memory_mb",
                "core clock": "core_clock_mhz",
                "memory clock": "memory_clock_mhz",
                "power": "power_w",
                "fan speed": "fan_speed_pct",
                "fan tachometer": "fan_rpm",
            }
            if metric in mapping:
                gobj[mapping[metric]] = val_r
            elif metric.startswith("engine ") and metric.endswith(" usage"):
                gobj["engine_max_usage"] = max(gobj.get("engine_max_usage", 0.0), val_r)
            continue

        # CPU total vs per-core
        if low.startswith("cpu"):
            parts = low.split(" ", 1)
            prefix = parts[0]
            metric = parts[1] if len(parts) > 1 else ""
            if prefix == "cpu":
                if metric == "temperature":
                    cpu_summary["temperature"] = val_r
                elif metric == "usage":
                    cpu_summary["usage"] = val_r
                elif metric == "clock":
                    cpu_summary["clock_mhz"] = val_r
                elif metric == "power":
                    cpu_summary["power_w"] = val_r
            elif prefix[3:].isdigit():
                cidx = int(prefix[3:])
                cobj = cpu_cores.setdefault(cidx, {"id": cidx})
                if metric == "temperature":
                    cobj["temperature"] = val_r
                elif metric == "usage":
                    cobj["usage"] = val_r
                elif metric == "clock":
                    cobj["clock_mhz"] = val_r
            continue

        if low == "ram usage":
            ram_data["mahm_usage_mb"] = val_r
        elif low == "commit charge":
            ram_data["commit_mb"] = val_r
        elif low == "framerate":
            fps_data["fps"] = val_r
        elif low == "frametime":
            fps_data["frametime_ms"] = val_r

    core_list = [cpu_cores[k] for k in sorted(cpu_cores.keys())]
    gpu_list = []
    for k in sorted(gpus.keys()):
        g = gpus[k]
        if "engine_max_usage" in g:
            g["usage"] = g["engine_max_usage"]
        gpu_list.append(g)

    def _gpu_rank(g: dict) -> tuple[int, int]:
        nm = str(g.get("name") or "").lower()
        if any(k in nm for k in ("rtx", "gtx", "nvidia", "geforce", "quadro")):
            return (0, int(g.get("index", 0)))
        if any(k in nm for k in ("rx ", "radeon rx", "arc ")):
            return (1, int(g.get("index", 0)))
        return (2, int(g.get("index", 0)))

    gpu_list.sort(key=_gpu_rank)

    return {
        "active": True,
        "timestamp": ts,
        "gpus": gpu_list,
        "cpu": {**cpu_summary, "cores": core_list},
        "fps": fps_data,
        "ram": ram_data,
    }


class TaskMgrGpuWatcher:
    """Streams Windows GPU Engine performance counters (exact Task Manager %)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._luid_usage: dict[str, float] = {}
        t = threading.Thread(target=self._run, daemon=True)
        t.start()

    def get_max_usage(self) -> float | None:
        with self._lock:
            if not self._luid_usage:
                return None
            return max(self._luid_usage.values())

    def _run(self) -> None:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        while True:
            try:
                proc = subprocess.Popen(
                    ["typeperf", r"\GPU Engine(*)\Utilization Percentage", "-si", "2"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    creationflags=flags,
                )
                headers = None
                parsed_cols = []
                nvidia_luids: set[str] = set()
                for line in proc.stdout:
                    line = line.strip()
                    if not line or line.startswith("("):
                        if line.startswith('"(PDH-CSV'):
                            headers = next(csv.reader([line]))
                            parsed_cols = []
                            nvidia_luids = set()
                            for idx_h, h in enumerate(headers[1:], start=1):
                                m = re.search(r"luid_(0x[0-9a-fA-F]+_0x[0-9a-fA-F]+).*?engtype_([^)]*)", h)
                                if not m:
                                    continue
                                luid, eng = m.group(1), (m.group(2) or "Other")
                                if eng == "VR" or eng == "VideoEncode":
                                    nvidia_luids.add(luid)
                                parsed_cols.append((idx_h, luid, eng))
                        continue
                    if not headers:
                        continue
                    vals = next(csv.reader([line]))
                    if len(vals) != len(headers):
                        continue
                    sums: dict[tuple[str, str], float] = {}
                    for idx_h, luid, eng in parsed_cols:
                        try:
                            fv = float(vals[idx_h])
                        except ValueError:
                            continue
                        key = (luid, eng)
                        sums[key] = sums.get(key, 0.0) + fv
                    by_luid: dict[str, float] = {}
                    for (luid, _eng), total in sums.items():
                        if nvidia_luids and luid not in nvidia_luids:
                            continue
                        by_luid[luid] = max(by_luid.get(luid, 0.0), min(100.0, total))
                    with self._lock:
                        self._luid_usage = by_luid
            except Exception:
                time.sleep(2)


GPU_WATCHER = TaskMgrGpuWatcher()


_FPS_IGNORE = {
    "parsecd.exe", "rainmeter.exe", "wallpaper32.exe", "wallpaper64.exe",
    "explorer.exe", "discord.exe", "chrome.exe", "msedge.exe", "spotify.exe",
    "code.exe", "electron.exe", "brave.exe", "firefox.exe", "opera.exe",
}


def read_rtss_fps() -> dict:
    """Read live FPS and frametime directly from RTSSSharedMemoryV2, prioritizing foreground game."""
    try:
        mm0 = mmap.mmap(-1, 64, "RTSSSharedMemoryV2", access=mmap.ACCESS_READ)
        try:
            sig = mm0[:4]
            if sig != b"SSTR":
                return {}
            _sig, _ver, app_sz, app_off, app_cnt = struct.unpack_from("<5I", mm0, 0)
        finally:
            mm0.close()
        if app_cnt == 0 or app_sz < 284 or app_cnt > 512:
            return {}
        total = app_off + app_cnt * app_sz
        fg_pid = 0
        try:
            u32 = ctypes.windll.user32
            u32.GetForegroundWindow.restype = ctypes.c_void_p
            u32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
            fg = u32.GetForegroundWindow()
            if fg:
                p = ctypes.c_ulong(0)
                u32.GetWindowThreadProcessId(fg, ctypes.byref(p))
                fg_pid = int(p.value)
        except Exception:
            pass
        mm = mmap.mmap(-1, total, "RTSSSharedMemoryV2", access=mmap.ACCESS_READ)
        try:
            now_tick = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
            best = None
            best_score = (-1, -1)
            for i in range(app_cnt):
                off = app_off + i * app_sz
                pid = struct.unpack_from("<I", mm, off)[0]
                if not pid:
                    continue
                flags, t0, t1, frames, ft_us = struct.unpack_from("<5I", mm, off + 264)
                if frames == 0 or t1 <= t0:
                    continue
                age = (now_tick - t1) & 0xFFFFFFFF
                if age > 4000:
                    continue
                fps = (frames * 1000.0) / float(t1 - t0)
                if fps <= 0.1 or fps > 2000.0:
                    continue
                raw_name = mm[off + 4 : off + 264].split(b"\x00", 1)[0].decode("latin1", "ignore")
                base = os.path.basename(raw_name)
                if base.lower() in _FPS_IGNORE and pid != fg_pid:
                    continue
                score = (1 if pid == fg_pid else 0, t1)
                if score > best_score:
                    best_score = score
                    best = {
                        "fps": round(fps, 1),
                        "frametime_ms": round(ft_us / 1000.0, 2) if ft_us > 0 else round(1000.0 / fps, 2),
                        "app": base,
                    }
            return best or {}
        finally:
            mm.close()
    except Exception:
        return {}


class TelemetryCollector:
    """Thread-safe collector combining MAHMSharedMemory and psutil."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last_time = time.monotonic()
        self._last_net = psutil.net_io_counters()
        self._last_disk = psutil.disk_io_counters()
        self._last_perdisk = psutil.disk_io_counters(perdisk=True)
        self._cached_disks: list[dict] = []
        self._cached_disks_ts: float = 0.0
        psutil.cpu_percent(interval=None, percpu=True)

    @staticmethod
    def _local_ip() -> str:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"

    def snapshot(self) -> dict:
        now = time.monotonic()
        with self._lock:
            dt = max(now - self._last_time, 0.1)
            net_now = psutil.net_io_counters()
            disk_now = psutil.disk_io_counters()
            perdisk_now = psutil.disk_io_counters(perdisk=True)

            down_kbps = ((net_now.bytes_recv - self._last_net.bytes_recv) / dt) / 1024.0
            up_kbps = ((net_now.bytes_sent - self._last_net.bytes_sent) / dt) / 1024.0

            read_mbs = 0.0
            write_mbs = 0.0
            write_pct = 0.0
            active_pct = 0.0
            if disk_now and self._last_disk:
                read_mbs = ((disk_now.read_bytes - self._last_disk.read_bytes) / dt) / (1024.0 * 1024.0)
                write_mbs = ((disk_now.write_bytes - self._last_disk.write_bytes) / dt) / (1024.0 * 1024.0)
                dt_ms = dt * 1000.0
                w_ms = max(0, getattr(disk_now, "write_time", 0) - getattr(self._last_disk, "write_time", 0))
                r_ms = max(0, getattr(disk_now, "read_time", 0) - getattr(self._last_disk, "read_time", 0))
                write_pct = min(100.0, (w_ms / dt_ms) * 100.0)
                active_pct = min(100.0, ((r_ms + w_ms) / dt_ms) * 100.0)

            phys_disks = []
            for dname, dnow in sorted(perdisk_now.items()):
                dprev = self._last_perdisk.get(dname)
                if dprev:
                    dr = max(0.0, ((dnow.read_bytes - dprev.read_bytes) / dt) / (1024.0 * 1024.0))
                    dw = max(0.0, ((dnow.write_bytes - dprev.write_bytes) / dt) / (1024.0 * 1024.0))
                    dw_ms = max(0, getattr(dnow, "write_time", 0) - getattr(dprev, "write_time", 0))
                    dr_ms = max(0, getattr(dnow, "read_time", 0) - getattr(dprev, "read_time", 0))
                    dwp = min(100.0, (dw_ms / (dt * 1000.0)) * 100.0)
                    drp = min(100.0, (dr_ms / (dt * 1000.0)) * 100.0)
                    dap = min(100.0, ((dr_ms + dw_ms) / (dt * 1000.0)) * 100.0)
                    phys_disks.append({
                        "name": dname.replace("PhysicalDrive", "Disk "),
                        "read_mb_s": round(dr, 2),
                        "write_mb_s": round(dw, 2),
                        "read_pct": round(drp, 1),
                        "write_pct": round(dwp, 1),
                        "active_pct": round(dap, 1),
                    })

            self._last_time = now
            self._last_net = net_now
            self._last_disk = disk_now
            self._last_perdisk = perdisk_now

            per_cpu = psutil.cpu_percent(interval=None, percpu=True)

        mahm = read_mahm()
        tm_gpu = GPU_WATCHER.get_max_usage()
        gpus_list = mahm.get("gpus", [])
        if tm_gpu is not None and gpus_list:
            gpus_list[0]["usage"] = round(tm_gpu, 1)

        # Fallback CPU if Afterburner isn't reporting it
        cpu_info = mahm.get("cpu", {}) if mahm.get("active") else {}
        if "usage" not in cpu_info and per_cpu:
            cpu_info["usage"] = round(sum(per_cpu) / len(per_cpu), 1)
        if not cpu_info.get("cores") and per_cpu:
            cpu_info["cores"] = [{"id": i + 1, "usage": u} for i, u in enumerate(per_cpu)]
        if "clock_mhz" not in cpu_info:
            freq = psutil.cpu_freq()
            if freq:
                cpu_info["clock_mhz"] = round(freq.current, 1)

        vm = psutil.virtual_memory()
        ram_info = {
            "total_mb": round(vm.total / (1024 * 1024), 1),
            "used_mb": round(vm.used / (1024 * 1024), 1),
            "available_mb": round(vm.available / (1024 * 1024), 1),
            "percent": round(vm.percent, 1),
            "commit_mb": mahm.get("ram", {}).get("commit_mb"),
        }

        if now - self._cached_disks_ts >= 10.0 or not self._cached_disks:
            disks = []
            for part in psutil.disk_partitions(all=False):
                if "cdrom" in part.opts or not part.fstype:
                    continue
                try:
                    usage = psutil.disk_usage(part.mountpoint)
                    disks.append(
                        {
                            "mount": part.mountpoint.rstrip("\\"),
                            "total_gb": round(usage.total / (1024**3), 1),
                            "used_gb": round(usage.used / (1024**3), 1),
                            "free_gb": round(usage.free / (1024**3), 1),
                            "percent": round(usage.percent, 1),
                        }
                    )
                except OSError:
                    continue
            self._cached_disks = disks
            self._cached_disks_ts = now
        disks = self._cached_disks

        bat = psutil.sensors_battery()
        battery_info = None
        if bat is not None:
            battery_info = {
                "percent": round(bat.percent, 1),
                "plugged_in": bool(bat.power_plugged),
                "secs_left": bat.secsleft if bat.secsleft >= 0 else None,
            }

        boot = psutil.boot_time()
        fps_info = mahm.get("fps", {})
        if not fps_info or fps_info.get("fps") is None:
            fps_info = read_rtss_fps()
        return {
            "system": {
                "hostname": socket.gethostname(),
                "ip": self._local_ip(),
                "uptime_sec": int(time.time() - boot),
                "afterburner_active": bool(mahm.get("active")),
                "timestamp": int(time.time()),
            },
            "gpus": gpus_list,
            "cpu": cpu_info,
            "ram": ram_info,
            "fps": fps_info,
            "storage": {
                "read_mb_s": round(max(0.0, read_mbs), 2),
                "write_mb_s": round(max(0.0, write_mbs), 2),
                "write_pct": round(write_pct, 1),
                "active_pct": round(active_pct, 1),
                "physical_disks": phys_disks,
                "disks": disks,
            },
            "network": {
                "down_kbps": round(max(0.0, down_kbps), 1),
                "up_kbps": round(max(0.0, up_kbps), 1),
                "total_recv_mb": round(net_now.bytes_recv / (1024 * 1024), 1),
                "total_sent_mb": round(net_now.bytes_sent / (1024 * 1024), 1),
            },
            "ping": PING_WATCHER.snapshot(),
            "fan_mode": FAN_CTRL.get_mode(),
            "power_plan": POWER_CTRL.get_active(),
            "battery": battery_info,
        }


class PowerPlanController:
    """Portable Windows Power Plan auto-detector & switcher (powrprof.dll, zero popup window)."""

    FALLBACK_PLANS = {
        "minimal":  "a1841308-3541-4fab-bc81-f71556f20b4a",  # Windows Power Saver
        "balanced": "381b4222-f694-41f0-9685-ff5bb260df2e",  # Windows Balanced
        "ultimate": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",  # Windows High Performance
    }

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._plans = dict(self.FALLBACK_PLANS)
        self._guid_to_key: dict[str, str] = {}
        self._discover_plans()
        self._active = "balanced"
        self._initialized = False
        self._powrprof = None
        self._k32_localfree = None
        try:
            pp = ctypes.WinDLL("powrprof")
            pp.PowerGetActiveScheme.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
            pp.PowerGetActiveScheme.restype = ctypes.c_uint32
            pp.PowerSetActiveScheme.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            pp.PowerSetActiveScheme.restype = ctypes.c_uint32
            k32 = ctypes.WinDLL("kernel32")
            k32.LocalFree.argtypes = [ctypes.c_void_p]
            k32.LocalFree.restype = ctypes.c_void_p
            self._powrprof = pp
            self._k32_localfree = k32.LocalFree
        except Exception:
            pass
        self._sync_active(emit_osd=False)
        self._initialized = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _discover_plans(self) -> None:
        """Auto-detect available Windows Power Plans via `powercfg /list` once at boot."""
        plans = dict(self.FALLBACK_PLANS)
        found_min = found_bal = found_ult = None
        found_perf_fallback = None
        g2k: dict[str, str] = {
            "a1841308-3541-4fab-bc81-f71556f20b4a": "minimal",
            "381b4222-f694-41f0-9685-ff5bb260df2e": "balanced",
            "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c": "ultimate",
            "e9a42b02-d5df-448d-aa00-03f14749eb61": "ultimate",
        }
        try:
            out = subprocess.check_output(
                ["powercfg", "/list"],
                text=True,
                stderr=subprocess.DEVNULL,
                creationflags=0x08000000,
                timeout=3.0,
            )
            for line in out.splitlines():
                m = re.search(
                    r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\s+\(([^)]+)\)",
                    line,
                )
                if not m:
                    continue
                guid = m.group(1).lower()
                name = m.group(2).strip().lower()
                if any(k in name for k in ("minimal", "power saver", "saver", "eco", "quiet")):
                    found_min = found_min or guid
                    g2k[guid] = "minimal"
                elif "balanced" in name:
                    found_bal = found_bal or guid
                    g2k[guid] = "balanced"
                elif "ultimate" in name:
                    found_ult = guid
                    g2k[guid] = "ultimate"
                elif any(k in name for k in ("high perf", "perf", "turbo", "gaming", "max")):
                    found_perf_fallback = found_perf_fallback or guid
                    g2k[guid] = "ultimate"
        except Exception:
            pass
        if found_min:
            plans["minimal"] = found_min
        if found_bal:
            plans["balanced"] = found_bal
        if found_ult:
            plans["ultimate"] = found_ult
        elif found_perf_fallback:
            plans["ultimate"] = found_perf_fallback
        for k, g in plans.items():
            g2k[g.lower()] = k
        self._plans = plans
        self._guid_to_key = g2k

    def _loop(self) -> None:
        while True:
            time.sleep(0.5)
            self._sync_active(emit_osd=True)

    def _read_active_guid(self) -> str | None:
        if self._powrprof is not None:
            ptr = ctypes.c_void_p()
            try:
                if self._powrprof.PowerGetActiveScheme(None, ctypes.byref(ptr)) == 0 and ptr.value:
                    try:
                        raw = ctypes.string_at(ptr.value, 16)
                        d1, d2, d3 = struct.unpack_from("<IHH", raw, 0)
                        d4 = raw[8:16]
                        return (
                            f"{d1:08x}-{d2:04x}-{d3:04x}-"
                            f"{d4[0]:02x}{d4[1]:02x}-"
                            f"{d4[2]:02x}{d4[3]:02x}{d4[4]:02x}{d4[5]:02x}{d4[6]:02x}{d4[7]:02x}"
                        )
                    finally:
                        if self._k32_localfree:
                            self._k32_localfree(ptr)
            except Exception:
                pass
        try:
            out = subprocess.check_output(
                ["powercfg", "/getactivescheme"],
                text=True,
                stderr=subprocess.DEVNULL,
                creationflags=0x08000000,
                timeout=2.0,
            )
            m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})", out)
            if m:
                return m.group(1).lower()
        except Exception:
            pass
        return None

    def _sync_active(self, emit_osd: bool = False) -> None:
        guid = self._read_active_guid()
        if not guid:
            return
        if guid in self._guid_to_key:
            new_key = self._guid_to_key[guid]
        else:
            new_key = "balanced"
        changed = False
        with self._lock:
            if new_key != self._active:
                self._active = new_key
                changed = True
        if changed and emit_osd and self._initialized:
            OSD.show("power", new_key)

    def get_active(self) -> str:
        with self._lock:
            return self._active

    def set_plan(self, plan: str) -> tuple[bool, str]:
        import uuid
        with self._lock:
            key = (plan or "").strip().lower()
            if key not in self._plans:
                return False, f"Invalid plan: {plan}"
            guid = self._plans[key]
            # Fire OSD immediately (0ms perceived latency) and lock state so _sync_active won't double-fire
            self._active = key
            self._last_sync = time.time()
            OSD.show("power", key)
            # Native Win32 PowerSetActiveScheme (<0.5ms, zero subprocess!)
            applied = False
            if self._powrprof is not None:
                try:
                    raw = uuid.UUID(guid).bytes_le
                    buf = ctypes.create_string_buffer(raw, 16)
                    if self._powrprof.PowerSetActiveScheme(None, buf) == 0:
                        applied = True
                except Exception:
                    pass
            if not applied:
                try:
                    subprocess.check_call(
                        ["powercfg", "/setactive", guid],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=0x08000000,
                        timeout=2.0,
                    )
                except Exception as exc:
                    return False, str(exc)
        return True, key


class AsusFanController:
    """Direct kernel ATKACPI fan profile controller for ASUS TUF FX505GD (Fn+F5)."""

    IOCTL = 0x0022240C
    DEVID_FAN_BOOST = 0x00110018
    MODES = {"balanced": 0, "turbo": 1, "silent": 2}
    CYCLE = ["balanced", "turbo", "silent"]

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._mode = "balanced"
        self._supported = self._probe()

    @staticmethod
    def _k32():
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateFileW.argtypes = [
            ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
        ]
        k32.CreateFileW.restype = ctypes.c_void_p
        k32.DeviceIoControl.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32,
            ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p,
        ]
        k32.DeviceIoControl.restype = ctypes.c_int
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.restype = ctypes.c_int
        return k32

    @staticmethod
    def _is_bad_handle(h) -> bool:
        return not h or h in (-1, 0, 0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF)

    def _probe(self) -> bool:
        try:
            k32 = self._k32()
            h = k32.CreateFileW(r"\\.\ATKACPI", 0xC0000000, 3, None, 3, 0, None)
            if self._is_bad_handle(h):
                return False
            k32.CloseHandle(h)
            return True
        except Exception:
            return False

    def get_mode(self) -> str:
        with self._lock:
            return self._mode

    # NVIDIA Desktop GPU Fan Profiles (ControlMode: 0=Auto/Zero-RPM, 1=Manual %)
    NVAPI_MODES = {
        "silent": (0, 0),     # Auto / Zero-RPM quiet BIOS curve
        "balanced": (1, 55),  # Manual 55% steady cooling
        "turbo": (1, 85),     # Manual 85% max airflow
    }
    AB_PROFILES = {"silent": "-Profile1", "balanced": "-Profile2", "turbo": "-Profile3"}

    @classmethod
    def _set_nvml_fan(cls, target: str) -> tuple[bool, str]:
        """Official NVIDIA Management Library (nvml.dll) GPU fan control (works on RTX 3060 / 550+ drivers)."""
        if target not in cls.NVAPI_MODES:
            return False, f"Invalid mode: {target}"
        ctrl_mode, level = cls.NVAPI_MODES[target]
        nvml = None
        inited = False
        try:
            nvml = ctypes.WinDLL("nvml.dll")
            nvml.nvmlInit_v2.restype = ctypes.c_int
            nvml.nvmlShutdown.restype = ctypes.c_int
            nvml.nvmlDeviceGetHandleByIndex_v2.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)]
            nvml.nvmlDeviceGetHandleByIndex_v2.restype = ctypes.c_int
            nvml.nvmlDeviceGetNumFans.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
            nvml.nvmlDeviceGetNumFans.restype = ctypes.c_int
            nvml.nvmlDeviceSetFanSpeed_v2.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
            nvml.nvmlDeviceSetFanSpeed_v2.restype = ctypes.c_int
            nvml.nvmlDeviceSetDefaultFanSpeed_v2.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            nvml.nvmlDeviceSetDefaultFanSpeed_v2.restype = ctypes.c_int

            r = nvml.nvmlInit_v2()
            if r != 0:
                return False, f"nvmlInit_v2 failed ({r})"
            inited = True
            dev = ctypes.c_void_p()
            r = nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev))
            if r != 0:
                return False, f"nvmlDeviceGetHandle failed ({r})"
            nf = ctypes.c_uint(0)
            r = nvml.nvmlDeviceGetNumFans(dev, ctypes.byref(nf))
            if r != 0 or nf.value == 0:
                return False, f"nvmlDeviceGetNumFans failed ({r}, count={nf.value})"
            applied = False
            last_err = 0
            for i in range(nf.value):
                if ctrl_mode == 0:
                    rc = nvml.nvmlDeviceSetDefaultFanSpeed_v2(dev, i)
                else:
                    rc = nvml.nvmlDeviceSetFanSpeed_v2(dev, i, int(level))
                if rc == 0:
                    applied = True
                else:
                    last_err = rc
            if applied:
                return True, f"{target} (NVML {'Auto' if ctrl_mode == 0 else f'{level}%'})"
            return False, f"NVML SetFanSpeed failed (code={last_err})"
        except Exception as exc:
            return False, str(exc)
        finally:
            if inited and nvml is not None:
                try:
                    nvml.nvmlShutdown()
                except Exception:
                    pass

    @classmethod
    def _set_nvapi_fan(cls, target: str) -> tuple[bool, str]:
        """Direct native nvapi64.dll cooler control for NVIDIA desktop GPUs (RTX 3060 etc.)."""
        if target not in cls.NVAPI_MODES:
            return False, f"Invalid mode: {target}"
        ctrl_mode, level = cls.NVAPI_MODES[target]
        try:
            nv = ctypes.CDLL("nvapi64.dll")
            qi = nv.nvapi_QueryInterface
            qi.argtypes = [ctypes.c_uint32]
            qi.restype = ctypes.c_void_p

            p_init = qi(0x0150E828)
            p_enum = qi(0xE5AC921F)
            p_get = qi(0x814B209F)
            p_set = qi(0xA58971A5)
            if not (p_init and p_enum and p_get and p_set):
                return False, "NVAPI fan cooler interface unavailable"

            f_init = ctypes.CFUNCTYPE(ctypes.c_int)(p_init)
            f_enum = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint32))(p_enum)
            f_get = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(p_get)
            f_set = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(p_set)

            if f_init() != 0:
                return False, "NvAPI_Initialize failed"

            gpus = (ctypes.c_void_p * 64)()
            gcnt = ctypes.c_uint32(0)
            if f_enum(gpus, ctypes.byref(gcnt)) != 0 or gcnt.value == 0:
                return False, "No NVIDIA GPU found"

            sz = 1452
            ver = sz | (1 << 16)
            applied = False
            last_err = 0
            for gi in range(gcnt.value):
                buf = ctypes.create_string_buffer(sz)
                struct.pack_into("<I", buf, 0, ver)
                rg = f_get(gpus[gi], buf)
                if rg != 0:
                    last_err = rg
                    continue
                count = struct.unpack_from("<I", buf, 8)[0]
                if count == 0:
                    continue
                for i in range(min(count, 32)):
                    off = 44 + i * 44
                    struct.pack_into("<II", buf, off + 4, level, ctrl_mode)
                rs = f_set(gpus[gi], buf)
                if rs == 0:
                    applied = True
                else:
                    last_err = rs
            if applied:
                return True, f"{target} (NVAPI)"
            if last_err == -137:
                return False, "NVAPI requires Administrator privilege"
            return False, f"NVAPI SetControl failed ({last_err})"
        except Exception as exc:
            return False, str(exc)

    @classmethod
    def _set_cpu_fan_lhm(cls, target: str) -> tuple[bool, str]:
        """Native motherboard CPU/Case fan PWM control via LibreHardwareMonitorLib (cpu_fan_ctl.exe)."""
        exe = os.path.join(BASE_DIR, "osd", "lhm", "rel", "cpu_fan_ctl.exe")
        if not os.path.isfile(exe):
            return False, "cpu_fan_ctl.exe not found"
        try:
            r = subprocess.run(
                [exe, "set", target],
                cwd=os.path.dirname(exe),
                capture_output=True, text=True, timeout=6.0,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            out = (r.stdout or r.stderr or "").strip()
            return (r.returncode == 0), (out or f"exit={r.returncode}")
        except Exception as exc:
            return False, str(exc)

    @classmethod
    def _set_afterburner_profile(cls, target: str) -> tuple[bool, str]:
        """Fallback: switch MSI Afterburner profile (-Profile1/2/3) if installed."""
        flag = cls.AB_PROFILES.get(target)
        if not flag:
            return False, "Invalid profile"
        for exe in (
            r"C:\Program Files (x86)\MSI Afterburner\MSIAfterburner.exe",
            r"C:\Program Files\MSI Afterburner\MSIAfterburner.exe",
        ):
            if os.path.isfile(exe):
                try:
                    subprocess.Popen(
                        [exe, flag],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    return True, f"{target} (Afterburner {flag})"
                except Exception as exc:
                    return False, str(exc)
        return False, "MSI Afterburner not found"

    def set_mode(self, mode: str) -> tuple[bool, str]:
        with self._lock:
            target = (mode or "").strip().lower()
            if target == "cycle":
                idx = (self.CYCLE.index(self._mode) + 1) % len(self.CYCLE)
                target = self.CYCLE[idx]
            if target not in self.MODES:
                return False, f"Invalid mode: {mode}"
            val = self.MODES[target]
            # Fire OSD immediately before EC/NVAPI call for instant visual response
            self._mode = target
            OSD.show("fan", target)
            if self._supported:
                try:
                    k32 = self._k32()
                    h = k32.CreateFileW(r"\\.\ATKACPI", 0xC0000000, 3, None, 3, 0, None)
                    if not self._is_bad_handle(h):
                        try:
                            inp = struct.pack("<4sIII", b"DEVS", 8, self.DEVID_FAN_BOOST, val)
                            out = ctypes.create_string_buffer(64)
                            ret = ctypes.c_uint32(0)
                            ok = k32.DeviceIoControl(h, self.IOCTL, inp, len(inp), out, len(out), ctypes.byref(ret), None)
                            if ok:
                                return True, target
                        finally:
                            k32.CloseHandle(h)
                except Exception:
                    pass
            # Desktop: control BOTH NVIDIA GPU (NVML) and Motherboard CPU/Case fans (LHM) simultaneously!
            ok_nvml, msg_nvml = self._set_nvml_fan(target)
            ok_cpu, msg_cpu = self._set_cpu_fan_lhm(target)
            if ok_nvml or ok_cpu:
                parts = []
                if ok_nvml:
                    parts.append(msg_nvml)
                if ok_cpu:
                    parts.append(f"CPU/MB: {msg_cpu}")
                return True, " + ".join(parts)
            # Fallback to NVAPI direct cooler control
            ok_nv, msg_nv = self._set_nvapi_fan(target)
            if ok_nv:
                return True, msg_nv
            # Fallback to MSI Afterburner CLI profiles
            ok_ab, msg_ab = self._set_afterburner_profile(target)
            if ok_ab:
                return True, msg_ab
            return False, f"{msg_nvml} | {msg_cpu} | {msg_nv}"


class PingWatcher:
    """Lightweight non-blocking background native Win32 ICMP latency monitor (zero subprocesses)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict = {"cf_ms": None, "google_ms": None}
        self._iphlp = None
        try:
            iphlp = ctypes.WinDLL("iphlpapi")
            iphlp.IcmpCreateFile.restype = ctypes.c_void_p
            iphlp.IcmpCloseHandle.argtypes = [ctypes.c_void_p]
            iphlp.IcmpSendEcho.argtypes = [
                ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint16,
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
            ]
            iphlp.IcmpSendEcho.restype = ctypes.c_uint32
            self._iphlp = iphlp
        except Exception:
            self._iphlp = None
        threading.Thread(target=self._loop, daemon=True).start()

    def _icmp_ping(self, host: str, timeout_ms: int = 1500) -> int | None:
        if self._iphlp is not None:
            h = None
            try:
                h = self._iphlp.IcmpCreateFile()
                if h and h not in (-1, 0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
                    addr = struct.unpack("<I", socket.inet_aton(host))[0]
                    buf = ctypes.create_string_buffer(256)
                    n = self._iphlp.IcmpSendEcho(h, addr, b"ping", 4, None, buf, 256, timeout_ms)
                    if n > 0:
                        status, rtt = struct.unpack_from("<II", buf.raw, 4)
                        if status == 0:
                            return int(rtt)
            except Exception:
                pass
            finally:
                if h and h not in (-1, 0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
                    try:
                        self._iphlp.IcmpCloseHandle(h)
                    except Exception:
                        pass
        # Fallback to TCP:443 if ICMP fails
        t0 = time.perf_counter()
        try:
            with socket.create_connection((host, 443), timeout=timeout_ms / 1000.0):
                return int(round((time.perf_counter() - t0) * 1000.0))
        except Exception:
            return None

    def _loop(self) -> None:
        while True:
            cf = self._icmp_ping("1.1.1.1")
            gg = self._icmp_ping("8.8.8.8")
            with self._lock:
                self._data = {"cf_ms": cf, "google_ms": gg}
            active = (time.monotonic() - _LAST_METRICS_REQ) < 15.0
            time.sleep(3.0 if active else 15.0)

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._data)


_ICON_CACHE: dict[str, bytes | str | None] = {}
_ICON_LOCK = threading.Lock()


def _resolve_exe_path(target: str) -> str:
    t = os.path.expandvars(target.strip())
    if len(t) >= 2 and t[0] == '"' and t[-1] == '"' and t.count('"') == 2:
        t = t[1:-1]
    if os.path.exists(t):
        return t
    exe_token = t.split(" ", 1)[0].strip('"')
    if os.path.exists(exe_token):
        return exe_token
    found = shutil.which(exe_token)
    if found:
        return found
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_token}") as k:
                val, _ = winreg.QueryValueEx(k, "")
                val = os.path.expandvars(str(val).strip('"'))
                if os.path.exists(val):
                    return val
        except Exception:
            pass
    return ""


_WIN11_UWP_MAP = {
    "calc.exe": "Microsoft.WindowsCalculator",
    "calc": "Microsoft.WindowsCalculator",
    "notepad.exe": "Microsoft.WindowsNotepad",
    "notepad": "Microsoft.WindowsNotepad",
    "mspaint.exe": "Microsoft.Paint",
    "mspaint": "Microsoft.Paint",
    "wt.exe": "Microsoft.WindowsTerminal",
    "snippingtool.exe": "Microsoft.ScreenSketch",
}


def _find_uwp_png(pkg_name: str) -> bytes | None:
    ps = (
        f"$p = (Get-AppxPackage '{pkg_name}' -ErrorAction SilentlyContinue | Select-Object -First 1).InstallLocation; "
        "if ($p) { "
        "  $f = Get-ChildItem \"$p\\Assets\" -File -Recurse -ErrorAction SilentlyContinue | "
        "    Where-Object { $_.Name -match '(AppList|Square44x44|Logo).*(targetsize-48|targetsize-64|targetsize-256|scale-200)\\.png$' -and $_.Name -notmatch 'contrast|unplated' } | "
        "    Sort-Object Length -Descending | Select-Object -First 1; "
        "  if ($f) { [Convert]::ToBase64String([IO.File]::ReadAllBytes($f.FullName)) } "
        "}"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            stderr=subprocess.DEVNULL,
            creationflags=0x08000000,
            timeout=10.0,
        ).strip()
        if out:
            return base64.b64decode(out)
    except Exception:
        pass
    return None


def get_shortcut_icon(target: str) -> bytes | str | None:
    """Return high-res Windows 11 Fluent PNG bytes for local apps/.lnk, favicon URL for http(s), or None."""
    key = (target or "").strip()
    if not key:
        return None
    with _ICON_LOCK:
        if key in _ICON_CACHE:
            return _ICON_CACHE[key]
    res: bytes | str | None = None
    low = key.strip('"').lower()
    if re.match(r"^https?://", low):
        host = urllib.parse.urlparse(key).netloc
        if host:
            res = f"https://www.google.com/s2/favicons?sz=128&domain={urllib.parse.quote(host)}"
    elif low.startswith("ms-settings:"):
        for cand in (
            r"C:\Windows\ImmersiveControlPanel\images\logo.scale-200.png",
            r"C:\Windows\ImmersiveControlPanel\images\smalllogo.targetsize-48.png",
        ):
            if os.path.exists(cand):
                with open(cand, "rb") as f:
                    res = f.read()
                break
    elif os.path.basename(low.split(" ", 1)[0]) in _WIN11_UWP_MAP:
        res = _find_uwp_png(_WIN11_UWP_MAP[os.path.basename(low.split(" ", 1)[0])])
    if res is None and not re.match(r"^https?://", low):
        path = _resolve_exe_path(key)
        if path and os.path.exists(path):
            ps = (
                "Add-Type -AssemblyName System.Drawing; "
                "Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class WinIcon { "
                "[DllImport(\"user32.dll\", CharSet=CharSet.Unicode)] public static extern uint PrivateExtractIcons(string f, int idx, int cx, int cy, IntPtr[] hIcon, uint[] id, uint n, uint fl); "
                "[DllImport(\"user32.dll\")] public static extern bool DestroyIcon(IntPtr h); }'; "
                "$p = $env:AGY_ICON_TARGET; "
                "if ($p -match '\\.lnk$') { "
                "  $sh = New-Object -ComObject WScript.Shell; "
                "  $l = $sh.CreateShortcut($p); "
                "  $icp = ($l.IconLocation -split ',')[0].Trim(); "
                "  if ($icp -and (Test-Path $icp)) { $p = $icp } elseif ($l.TargetPath -and (Test-Path $l.TargetPath)) { $p = $l.TargetPath } "
                "}; "
                "$ic = $null; "
                "if ($p -match '\\.ico$') { try { $ic = New-Object System.Drawing.Icon($p, 128, 128) } catch {} }; "
                "if (-not $ic) { "
                "  $hi = New-Object IntPtr[] 1; $id = New-Object uint32[] 1; "
                "  if ([WinIcon]::PrivateExtractIcons($p, 0, 128, 128, $hi, $id, 1, 0) -gt 0 -and $hi[0] -ne [IntPtr]::Zero) { "
                "    $ic = [System.Drawing.Icon]::FromHandle($hi[0]).Clone(); [WinIcon]::DestroyIcon($hi[0]) | Out-Null "
                "  } else { $ic = [System.Drawing.Icon]::ExtractAssociatedIcon($p) } "
                "}; "
                "if ($ic) { $ms = New-Object System.IO.MemoryStream; $ic.ToBitmap().Save($ms, [System.Drawing.Imaging.ImageFormat]::Png); [Convert]::ToBase64String($ms.ToArray()) }"
            )
            env = dict(os.environ)
            env["AGY_ICON_TARGET"] = path
            try:
                out = subprocess.check_output(
                    ["powershell", "-NoProfile", "-Command", ps],
                    env=env,
                    text=True,
                    stderr=subprocess.DEVNULL,
                    creationflags=0x08000000,
                    timeout=10.0,
                ).strip()
                if out:
                    res = base64.b64decode(out)
            except Exception:
                res = None
        else:
            clean_p = os.path.expandvars(key.strip().strip('"'))
            if re.match(r"^[a-zA-Z]:[\\/]", clean_p):
                res = _extract_icon_as_desktop_user(clean_p)
    if res is not None:
        with _ICON_LOCK:
            _ICON_CACHE[key] = res
    return res


def _list_visible_windows() -> list[tuple[int, str, int]]:
    """Return list of (hwnd, title, pid) for visible top-level windows."""
    u32 = ctypes.windll.user32
    res: list[tuple[int, str, int]] = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _lp):
        if u32.IsWindowVisible(hwnd):
            n = u32.GetWindowTextLengthW(hwnd)
            if n > 0:
                buf = ctypes.create_unicode_buffer(n + 1)
                u32.GetWindowTextW(hwnd, buf, n + 1)
                pid = ctypes.c_ulong(0)
                u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                res.append((int(hwnd), buf.value, int(pid.value)))
        return True

    u32.EnumWindows(WNDENUMPROC(cb), 0)
    return res


def _force_foreground(hwnd: int) -> None:
    u32 = ctypes.windll.user32
    k32 = ctypes.windll.kernel32
    try:
        if u32.IsIconic(hwnd):
            u32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            u32.ShowWindow(hwnd, 5)  # SW_SHOW
        fg = u32.GetForegroundWindow()
        cur_tid = k32.GetCurrentThreadId()
        fg_tid = u32.GetWindowThreadProcessId(fg, None) if fg else 0
        tgt_tid = u32.GetWindowThreadProcessId(hwnd, None)
        if fg_tid and fg_tid != cur_tid:
            u32.AttachThreadInput(cur_tid, fg_tid, True)
        if tgt_tid and tgt_tid != cur_tid:
            u32.AttachThreadInput(cur_tid, tgt_tid, True)
        u32.AllowSetForegroundWindow(0xFFFFFFFF)
        u32.BringWindowToTop(hwnd)
        u32.SetForegroundWindow(hwnd)
        if tgt_tid and tgt_tid != cur_tid:
            u32.AttachThreadInput(cur_tid, tgt_tid, False)
        if fg_tid and fg_tid != cur_tid:
            u32.AttachThreadInput(cur_tid, fg_tid, False)
    except Exception:
        pass


def _launch_as_desktop_user(target: str) -> bool:
    """Launch target using explorer.exe's non-elevated token so mapped drives (S:, Y:, etc.) work."""
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        adv = ctypes.WinDLL("advapi32", use_last_error=True)

        user32.GetShellWindow.restype = ctypes.c_void_p
        user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        user32.GetWindowThreadProcessId.restype = ctypes.c_uint32

        k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.restype = ctypes.c_int

        adv.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
        adv.OpenProcessToken.restype = ctypes.c_int
        adv.DuplicateTokenEx.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        adv.DuplicateTokenEx.restype = ctypes.c_int

        class _STARTUPINFOW(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_uint32), ("lpReserved", ctypes.c_wchar_p), ("lpDesktop", ctypes.c_wchar_p),
                ("lpTitle", ctypes.c_wchar_p), ("dwX", ctypes.c_uint32), ("dwY", ctypes.c_uint32),
                ("dwXSize", ctypes.c_uint32), ("dwYSize", ctypes.c_uint32),
                ("dwXCountChars", ctypes.c_uint32), ("dwYCountChars", ctypes.c_uint32),
                ("dwFillAttribute", ctypes.c_uint32), ("dwFlags", ctypes.c_uint32),
                ("wShowWindow", ctypes.c_uint16), ("cbReserved2", ctypes.c_uint16),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", ctypes.c_void_p),
                ("hStdOutput", ctypes.c_void_p), ("hStdError", ctypes.c_void_p),
            ]

        class _PROCESS_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("hProcess", ctypes.c_void_p), ("hThread", ctypes.c_void_p),
                ("dwProcessId", ctypes.c_uint32), ("dwThreadId", ctypes.c_uint32),
            ]

        adv.CreateProcessWithTokenW.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p,
            ctypes.c_uint32, ctypes.c_void_p, ctypes.c_wchar_p,
            ctypes.POINTER(_STARTUPINFOW), ctypes.POINTER(_PROCESS_INFORMATION),
        ]
        adv.CreateProcessWithTokenW.restype = ctypes.c_int

        hwnd = user32.GetShellWindow()
        if not hwnd:
            return False
        pid = ctypes.c_uint32(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return False

        h_proc = k32.OpenProcess(0x0400, 0, pid.value)
        if not h_proc:
            return False
        h_tok = ctypes.c_void_p()
        h_dup = ctypes.c_void_p()
        try:
            # TOKEN_DUPLICATE (0x0002) -> DuplicateTokenEx with 0x018B (QUERY|DUPLICATE|ASSIGN_PRIMARY|ADJUST_DEFAULT|ADJUST_SESSIONID)
            if not adv.OpenProcessToken(h_proc, 0x0002, ctypes.byref(h_tok)):
                return False
            if not adv.DuplicateTokenEx(h_tok, 0x018B, None, 2, 1, ctypes.byref(h_dup)):
                return False

            si = _STARTUPINFOW()
            si.cb = ctypes.sizeof(_STARTUPINFOW)
            pi = _PROCESS_INFORMATION()

            low = target.lower()
            if low.endswith(".exe"):
                app_name = None
                cmd_buf = ctypes.create_unicode_buffer(f'"{target}"')
                cwd = os.path.dirname(target) or None
                flags = 0
            else:
                app_name = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
                cmd_buf = ctypes.create_unicode_buffer(f'"{app_name}" /c start "" "{target}"')
                cwd = None
                flags = 0x08000000

            ok = adv.CreateProcessWithTokenW(
                h_dup, 0, app_name, cmd_buf, flags, None, cwd,
                ctypes.byref(si), ctypes.byref(pi),
            )
            if ok:
                if pi.hThread:
                    k32.CloseHandle(pi.hThread)
                if pi.hProcess:
                    k32.CloseHandle(pi.hProcess)
                return True
            return False
        finally:
            if h_dup.value:
                k32.CloseHandle(h_dup)
            if h_tok.value:
                k32.CloseHandle(h_tok)
            k32.CloseHandle(h_proc)
    except Exception:
        return False


def _extract_icon_as_desktop_user(path: str, err_out: list | None = None) -> bytes | None:
    """Extract PNG icon from a mapped network drive path (or .lnk pointing to one) via explorer.exe's desktop token."""
    tmp_dir = os.path.join(BASE_DIR, "assets", "uploads")
    os.makedirs(tmp_dir, exist_ok=True)
    ts_id = f"{os.getpid()}_{int(time.time() * 1000)}"
    tmp_png = os.path.join(tmp_dir, f"_tmp_ico_{ts_id}.png")
    tmp_ps1 = os.path.join(tmp_dir, f"_tmp_ico_{ts_id}.ps1")
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        adv = ctypes.WinDLL("advapi32", use_last_error=True)

        user32.GetShellWindow.restype = ctypes.c_void_p
        user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        user32.GetWindowThreadProcessId.restype = ctypes.c_uint32
        k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k32.WaitForSingleObject.restype = ctypes.c_uint32
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.restype = ctypes.c_int
        adv.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
        adv.OpenProcessToken.restype = ctypes.c_int
        adv.DuplicateTokenEx.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        adv.DuplicateTokenEx.restype = ctypes.c_int

        class _SI(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_uint32), ("lpReserved", ctypes.c_wchar_p), ("lpDesktop", ctypes.c_wchar_p),
                ("lpTitle", ctypes.c_wchar_p), ("dwX", ctypes.c_uint32), ("dwY", ctypes.c_uint32),
                ("dwXSize", ctypes.c_uint32), ("dwYSize", ctypes.c_uint32),
                ("dwXCountChars", ctypes.c_uint32), ("dwYCountChars", ctypes.c_uint32),
                ("dwFillAttribute", ctypes.c_uint32), ("dwFlags", ctypes.c_uint32),
                ("wShowWindow", ctypes.c_uint16), ("cbReserved2", ctypes.c_uint16),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", ctypes.c_void_p),
                ("hStdOutput", ctypes.c_void_p), ("hStdError", ctypes.c_void_p),
            ]

        class _PI(ctypes.Structure):
            _fields_ = [
                ("hProcess", ctypes.c_void_p), ("hThread", ctypes.c_void_p),
                ("dwProcessId", ctypes.c_uint32), ("dwThreadId", ctypes.c_uint32),
            ]

        adv.CreateProcessWithTokenW.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p,
            ctypes.c_uint32, ctypes.c_void_p, ctypes.c_wchar_p,
            ctypes.POINTER(_SI), ctypes.POINTER(_PI),
        ]
        adv.CreateProcessWithTokenW.restype = ctypes.c_int

        hwnd = user32.GetShellWindow()
        if not hwnd:
            if err_out is not None: err_out.append("GetShellWindow=0")
            return None
        pid = ctypes.c_uint32(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            if err_out is not None: err_out.append("ShellPID=0")
            return None
        h_proc = k32.OpenProcess(0x0400, 0, pid.value)
        if not h_proc:
            if err_out is not None: err_out.append(f"OpenProcess err={ctypes.get_last_error()}")
            return None
        h_tok = ctypes.c_void_p()
        h_dup = ctypes.c_void_p()
        try:
            if not adv.OpenProcessToken(h_proc, 0x0002, ctypes.byref(h_tok)):
                if err_out is not None: err_out.append(f"OpenProcessToken err={ctypes.get_last_error()}")
                return None
            if not adv.DuplicateTokenEx(h_tok, 0x018B, None, 2, 1, ctypes.byref(h_dup)):
                if err_out is not None: err_out.append(f"DuplicateTokenEx err={ctypes.get_last_error()}")
                return None

            p_esc = path.replace("'", "''")
            out_esc = tmp_png.replace("'", "''")
            ps_code = (
                "Add-Type -AssemblyName System.Drawing\n"
                f"$p = '{p_esc}'\n"
                "if ($p -match '\\.lnk$') {\n"
                "  $sh = New-Object -ComObject WScript.Shell\n"
                "  $l = $sh.CreateShortcut($p)\n"
                "  $icp = ($l.IconLocation -split ',')[0].Trim()\n"
                "  if ($icp -and (Test-Path $icp)) { $p = $icp } elseif ($l.TargetPath -and (Test-Path $l.TargetPath)) { $p = $l.TargetPath }\n"
                "}\n"
                "if (Test-Path $p) {\n"
                "  $ic = $null\n"
                "  try {\n"
                "    Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class WinIconNet2 { [DllImport(\"user32.dll\", CharSet=CharSet.Unicode)] public static extern uint PrivateExtractIcons(string f, int idx, int cx, int cy, IntPtr[] hIcon, uint[] id, uint n, uint fl); [DllImport(\"user32.dll\")] public static extern bool DestroyIcon(IntPtr h); }'\n"
                "    $hi = New-Object IntPtr[] 1; $id = New-Object uint32[] 1\n"
                "    if ([WinIconNet2]::PrivateExtractIcons($p, 0, 128, 128, $hi, $id, 1, 0) -gt 0 -and $hi[0] -ne [IntPtr]::Zero) {\n"
                "      $ic = [System.Drawing.Icon]::FromHandle($hi[0]).Clone(); [WinIconNet2]::DestroyIcon($hi[0]) | Out-Null\n"
                "    }\n"
                "  } catch {}\n"
                "  if (-not $ic) { $ic = [System.Drawing.Icon]::ExtractAssociatedIcon($p) }\n"
                f"  if ($ic) {{ $ic.ToBitmap().Save('{out_esc}', [System.Drawing.Imaging.ImageFormat]::Png) }}\n"
                "}\n"
            )
            with open(tmp_ps1, "w", encoding="utf-8") as f:
                f.write(ps_code)

            ps_exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
            cmd_buf = ctypes.create_unicode_buffer(f'"{ps_exe}" -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "{tmp_ps1}"')
            si = _SI()
            si.cb = ctypes.sizeof(_SI)
            pi = _PI()
            ok = adv.CreateProcessWithTokenW(
                h_dup, 0, None, cmd_buf, 0x08000000, None, tmp_dir,
                ctypes.byref(si), ctypes.byref(pi),
            )
            if ok:
                if pi.hProcess:
                    k32.WaitForSingleObject(pi.hProcess, 10000)
                    k32.CloseHandle(pi.hProcess)
                if pi.hThread:
                    k32.CloseHandle(pi.hThread)
                if os.path.isfile(tmp_png):
                    with open(tmp_png, "rb") as f:
                        return f.read()
                if err_out is not None: err_out.append("PS ran but no PNG produced")
            else:
                if err_out is not None: err_out.append(f"CreateProcessWithTokenW err={ctypes.get_last_error()}")
        finally:
            if h_dup.value:
                k32.CloseHandle(h_dup)
            if h_tok.value:
                k32.CloseHandle(h_tok)
            k32.CloseHandle(h_proc)
    except Exception as exc:
        if err_out is not None: err_out.append(str(exc))
        return None
    finally:
        for fp in (tmp_png, tmp_ps1):
            try:
                if os.path.isfile(fp):
                    os.remove(fp)
            except Exception:
                pass
    return None


def _focus_after_launch(target: str, name: str, before_hwnds: set[int]) -> None:
    """Wait briefly for the launched app window (or existing window) and bring it to front."""
    hint_words = set()
    for raw in (name, os.path.splitext(os.path.basename(target.strip('"')))[0]):
        w = re.sub(r"[^a-z0-9]+", " ", (raw or "").lower()).strip()
        for tok in w.split():
            if len(tok) >= 3:
                hint_words.add(tok)
    if re.match(r"^https?://", target.strip(), re.I):
        hint_words.update(["chrome", "edge", "firefox", "brave", "opera"])

    deadline = time.time() + 2.8
    matched_existing = None
    while time.time() < deadline:
        time.sleep(0.18)
        wins = _list_visible_windows()
        # 1) Prefer any brand-new top-level window that appeared after launch
        for hwnd, title, _pid in wins:
            if hwnd not in before_hwnds:
                _force_foreground(hwnd)
                return
        # 2) Track an existing matching window (e.g., already-open Discord/Chrome)
        if matched_existing is None and hint_words:
            for hwnd, title, pid in wins:
                tl = title.lower()
                pname = ""
                try:
                    pname = psutil.Process(pid).name().lower()
                except Exception:
                    pass
                if any(h in tl or h in pname for h in hint_words):
                    matched_existing = hwnd
                    break
    if matched_existing:
        _force_foreground(matched_existing)


class LaptopControlController:
    """Native Windows Volume (CoreAudio COM), Brightness (LCD IOCTL + Desktop DDC/CI), ASUS KBD Backlight, Media & System Actions."""

    class _PHYSICAL_MONITOR(ctypes.Structure):
        _fields_ = [
            ("hPhysicalMonitor", ctypes.c_void_p),
            ("szPhysicalMonitorDescription", ctypes.c_wchar * 128),
        ]

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._volume = 50
        self._muted = False
        self._mic_muted = False
        self._night_light = False
        self._brightness = 50
        self._monitors_brightness: list[int] = []
        self._kbd_bl = 1
        self._disp_off = False
        self._bright_lock_until = 0.0
        self._last_ddc_poll = 0.0
        self._ddc_lock = threading.Lock()
        self._ddc_pending: dict[int, int] = {}
        self._ddc_running = False
        self._audio_exe_paths: dict[str, str] = {}
        threading.Thread(target=self._sync_loop, daemon=True).start()

    @staticmethod
    def _audio_endpoint(data_flow: int = 0):
        import uuid
        class _GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8),
            ]
            @classmethod
            def from_str(cls, s: str):
                u = uuid.UUID(s)
                return cls(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))

        def vt(ptr, idx: int):
            return ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))[idx]

        ole32 = ctypes.windll.ole32
        ole32.CoInitialize(None)
        clsid = _GUID.from_str("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
        iid_enum = _GUID.from_str("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        iid_vol = _GUID.from_str("{5CDF2C82-841E-4546-9722-0CF74078229A}")
        enum_ptr = ctypes.c_void_p()
        if ole32.CoCreateInstance(ctypes.byref(clsid), None, 23, ctypes.byref(iid_enum), ctypes.byref(enum_ptr)) != 0:
            return None, None
        dev_ptr = ctypes.c_void_p()
        GetDef = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(vt(enum_ptr, 4))
        role = 0 if data_flow == 1 else 1
        if GetDef(enum_ptr, data_flow, role, ctypes.byref(dev_ptr)) != 0 or not dev_ptr.value:
            return None, None
        vol_ptr = ctypes.c_void_p()
        Activate = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_GUID), ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(vt(dev_ptr, 3))
        if Activate(dev_ptr, ctypes.byref(iid_vol), 23, None, ctypes.byref(vol_ptr)) != 0 or not vol_ptr.value:
            return None, None
        return vol_ptr, vt

    def _read_mic_mute(self) -> bool | None:
        try:
            vol_ptr, vt = self._audio_endpoint(1)
            if not vol_ptr:
                return None
            GetMute = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int))(vt(vol_ptr, 15))
            m = ctypes.c_int()
            GetMute(vol_ptr, ctypes.byref(m))
            return bool(m.value)
        except Exception:
            return None

    _NL_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\CloudStore\Store\DefaultAccount\Current\default$windows.data.bluelightreduction.bluelightreductionstate\windows.data.bluelightreduction.bluelightreductionstate"

    @classmethod
    def _read_night_light(cls) -> bool | None:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cls._NL_REG_PATH, 0, winreg.KEY_READ) as k:
                data, _ = winreg.QueryValueEx(k, "Data")
            if isinstance(data, (bytes, bytearray)) and len(data) >= 25:
                return data[23] == 0x10 and data[24] == 0x00
            return False
        except Exception:
            return None

    def set_night_light(self, val) -> tuple[bool, dict]:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._NL_REG_PATH, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
                raw, rtype = winreg.QueryValueEx(k, "Data")
                data = bytearray(raw)
                cur_on = len(data) >= 25 and data[23] == 0x10 and data[24] == 0x00
                target = (not cur_on) if str(val).lower() == "toggle" else bool(val)
                if target != cur_on and len(data) >= 25:
                    if target:
                        new_data = bytearray(data[:23]) + bytearray([0x10, 0x00]) + bytearray(data[23:])
                        new_data[18] = min(255, new_data[18] + 2)
                    else:
                        new_data = bytearray(data[:23]) + bytearray(data[25:])
                        new_data[18] = max(0, new_data[18] - 2)
                    # Increment CloudStore protobuf timestamp so Windows applies immediately
                    for idx in range(10, 15):
                        if new_data[idx] < 0xFE:
                            new_data[idx] += 1
                            break
                        new_data[idx] = 0x80
                    winreg.SetValueEx(k, "Data", 0, rtype, bytes(new_data))
                with self._lock:
                    self._night_light = target
            OSD.show("night", "on" if target else "off")
            return True, self.snapshot()
        except Exception:
            return False, self.snapshot()

    def set_mic_mute(self, val) -> tuple[bool, dict]:
        try:
            with self._lock:
                target = (not self._mic_muted) if str(val).lower() == "toggle" else bool(val)
            vol_ptr, vt = self._audio_endpoint(1)
            if vol_ptr:
                SetMute = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)(vt(vol_ptr, 14))
                SetMute(vol_ptr, 1 if target else 0, None)
            with self._lock:
                self._mic_muted = target
            OSD.show("mic", "muted" if target else "live")
            return True, self.snapshot()
        except Exception:
            return False, self.snapshot()

    def set_project_mode(self, mode: str) -> tuple[bool, dict]:
        flag_map = {
            "internal": "/internal",
            "pc": "/internal",
            "clone": "/clone",
            "duplicate": "/clone",
            "extend": "/extend",
            "external": "/external",
            "second": "/external",
        }
        flag = flag_map.get((mode or "").lower())
        if not flag:
            return False, self.snapshot()
        try:
            exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "DisplaySwitch.exe")
            subprocess.Popen([exe, flag], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            OSD.show("project", (mode or "").lower())
            return True, self.snapshot()
        except Exception:
            return False, self.snapshot()

    @staticmethod
    def list_audio_outputs() -> list[dict]:
        import uuid
        class _GUID(ctypes.Structure):
            _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]
            @classmethod
            def from_str(cls, s: str):
                u = uuid.UUID(s)
                return cls(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
        class _PKEY(ctypes.Structure):
            _fields_ = [("fmtid", _GUID), ("pid", ctypes.c_uint32)]
        class _PVAR(ctypes.Structure):
            _fields_ = [("vt", ctypes.c_uint16), ("r1", ctypes.c_uint16), ("r2", ctypes.c_uint16), ("r3", ctypes.c_uint16), ("val", ctypes.c_void_p), ("pad", ctypes.c_void_p)]
        def vt(ptr, idx: int):
            return ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))[idx]
        out: list[dict] = []
        try:
            ole32 = ctypes.windll.ole32
            ole32.CoInitialize(None)
            clsid = _GUID.from_str("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
            iid_enum = _GUID.from_str("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
            enum_ptr = ctypes.c_void_p()
            if ole32.CoCreateInstance(ctypes.byref(clsid), None, 23, ctypes.byref(iid_enum), ctypes.byref(enum_ptr)) != 0:
                return out
            def_id = ""
            def_dev = ctypes.c_void_p()
            GetDef = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(vt(enum_ptr, 4))
            if GetDef(enum_ptr, 0, 0, ctypes.byref(def_dev)) == 0 and def_dev.value:
                GetId = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p))(vt(def_dev, 5))
                pid = ctypes.c_wchar_p()
                if GetId(def_dev, ctypes.byref(pid)) == 0 and pid.value:
                    def_id = pid.value
            coll = ctypes.c_void_p()
            EnumEps = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(vt(enum_ptr, 3))
            if EnumEps(enum_ptr, 0, 1, ctypes.byref(coll)) != 0 or not coll.value:
                return out
            cnt = ctypes.c_uint32(0)
            ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32))(vt(coll, 3))(coll, ctypes.byref(cnt))
            Item = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(vt(coll, 4))
            pkey_name = _PKEY(_GUID.from_str("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 14)
            for i in range(cnt.value):
                d = ctypes.c_void_p()
                if Item(coll, i, ctypes.byref(d)) != 0 or not d.value:
                    continue
                pid = ctypes.c_wchar_p()
                if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p))(vt(d, 5))(d, ctypes.byref(pid)) != 0 or not pid.value:
                    continue
                ps = ctypes.c_void_p()
                name = "Output"
                if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(vt(d, 4))(d, 0, ctypes.byref(ps)) == 0 and ps.value:
                    pv = _PVAR()
                    if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_PKEY), ctypes.POINTER(_PVAR))(vt(ps, 5))(ps, ctypes.byref(pkey_name), ctypes.byref(pv)) == 0 and pv.vt == 31 and pv.val:
                        name = ctypes.wstring_at(pv.val)
                is_act = (pid.value == def_id)
                low_full = name.lower()
                # Hide virtual Steam Streaming clutter unless currently selected
                if not is_act and ("steam streaming" in low_full or "vb-audio" in low_full):
                    continue
                short_name = name.split("(")[0].strip() if "(" in name else name
                if short_name.lower() in ("speakers", "headphones", "headset") and "(" in name:
                    inner = name.split("(", 1)[1].rsplit(")", 1)[0].strip()
                    if "realtek" in inner.lower():
                        short_name = "Speakers"
                    elif "usb" in inner.lower():
                        short_name = short_name.title()
                    else:
                        short_name = inner[:16].strip()
                if len(short_name) > 16:
                    short_name = short_name[:15].rstrip() + "…"
                # Detect icon kind
                if any(k in low_full for k in ("bluetooth", "airpods", "buds", "tws", "bth", "hands-free", "stereo")):
                    kind = "bluetooth"
                elif any(k in low_full for k in ("nvidia", "amd high def", "hdmi", "display", "monitor", "dp")):
                    kind = "monitor"
                elif any(k in low_full for k in ("headset", "headphone", "usb audio", "dbe", "hyperx", "razer", "logitech", "steelseries")):
                    kind = "headset"
                else:
                    kind = "speaker"
                out.append({
                    "id": pid.value,
                    "name": short_name or "Output",
                    "full_name": name,
                    "kind": kind,
                    "active": is_act,
                })
        except Exception:
            pass
        out.sort(key=lambda x: (0 if x["active"] else 1, x["name"].lower()))
        return out

    @staticmethod
    def set_audio_output(device_id: str) -> bool:
        if not device_id:
            return False
        import uuid
        class _GUID(ctypes.Structure):
            _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]
            @classmethod
            def from_str(cls, s: str):
                u = uuid.UUID(s)
                return cls(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
        def vt(ptr, idx: int):
            return ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))[idx]
        try:
            ole32 = ctypes.windll.ole32
            ole32.CoInitialize(None)
            clsid = _GUID.from_str("{870af99c-171d-4f9e-af0d-e63df40c2bc9}")
            iid_pc = _GUID.from_str("{f8679f50-850a-41cf-9c72-430f290290c8}")
            pc_ptr = ctypes.c_void_p()
            if ole32.CoCreateInstance(ctypes.byref(clsid), None, 23, ctypes.byref(iid_pc), ctypes.byref(pc_ptr)) != 0 or not pc_ptr.value:
                return False
            SetDef = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int)(vt(pc_ptr, 13))
            ok = False
            for role in (0, 1, 2):
                if SetDef(pc_ptr, device_id, role) == 0:
                    ok = True
            if ok:
                dev_name = "Audio Output"
                for d in LaptopControlController.list_audio_outputs():
                    if d.get("id") == device_id:
                        dev_name = d.get("name") or dev_name
                        break
                OSD.show("output", dev_name)
            return ok
        except Exception:
            return False

    def _read_audio(self) -> tuple[int, bool] | None:
        try:
            vol_ptr, vt = self._audio_endpoint()
            if not vol_ptr:
                return None
            GetVol = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_float))(vt(vol_ptr, 9))
            GetMute = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int))(vt(vol_ptr, 15))
            v, m = ctypes.c_float(), ctypes.c_int()
            GetVol(vol_ptr, ctypes.byref(v))
            GetMute(vol_ptr, ctypes.byref(m))
            return max(0, min(100, int(round(v.value * 100)))), bool(m.value)
        except Exception:
            return None

    @classmethod
    def _ddc_api(cls):
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        dxva2 = ctypes.WinDLL("dxva2", use_last_error=True)
        dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR.restype = ctypes.c_int
        dxva2.GetPhysicalMonitorsFromHMONITOR.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(cls._PHYSICAL_MONITOR)]
        dxva2.GetPhysicalMonitorsFromHMONITOR.restype = ctypes.c_int
        dxva2.GetMonitorBrightness.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32)]
        dxva2.GetMonitorBrightness.restype = ctypes.c_int
        dxva2.SetMonitorBrightness.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        dxva2.SetMonitorBrightness.restype = ctypes.c_int
        dxva2.DestroyPhysicalMonitors.argtypes = [ctypes.c_uint32, ctypes.POINTER(cls._PHYSICAL_MONITOR)]
        dxva2.DestroyPhysicalMonitors.restype = ctypes.c_int
        return user32, dxva2

    @classmethod
    def _ddc_enum_hmonitors(cls, user32) -> list[int]:
        mons: list[int] = []
        cb_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
        def _cb(hmon, hdc, rect, data):
            if hmon:
                mons.append(int(hmon))
            return 1
        user32.EnumDisplayMonitors(None, None, cb_type(_cb), 0)
        return mons

    @classmethod
    def _read_brightness_ddc_all(cls) -> list[int]:
        vals: list[int] = []
        try:
            user32, dxva2 = cls._ddc_api()
            for hmon in cls._ddc_enum_hmonitors(user32):
                cnt = ctypes.c_uint32(0)
                if not dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(cnt)) or cnt.value == 0:
                    continue
                arr = (cls._PHYSICAL_MONITOR * cnt.value)()
                if not dxva2.GetPhysicalMonitorsFromHMONITOR(hmon, cnt.value, arr):
                    continue
                try:
                    for i in range(cnt.value):
                        mn, cur, mx = ctypes.c_uint32(0), ctypes.c_uint32(0), ctypes.c_uint32(0)
                        if dxva2.GetMonitorBrightness(arr[i].hPhysicalMonitor, ctypes.byref(mn), ctypes.byref(cur), ctypes.byref(mx)):
                            span = mx.value - mn.value
                            pct = int(round((cur.value - mn.value) * 100.0 / span)) if span > 0 else int(cur.value)
                            vals.append(max(0, min(100, pct)))
                finally:
                    dxva2.DestroyPhysicalMonitors(cnt.value, arr)
        except Exception:
            pass
        return vals

    @classmethod
    def _set_brightness_ddc(cls, lvl: int, monitor_idx: int = -1) -> bool:
        applied = False
        cur_idx = 0
        try:
            user32, dxva2 = cls._ddc_api()
            for hmon in cls._ddc_enum_hmonitors(user32):
                cnt = ctypes.c_uint32(0)
                if not dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(cnt)) or cnt.value == 0:
                    continue
                arr = (cls._PHYSICAL_MONITOR * cnt.value)()
                if not dxva2.GetPhysicalMonitorsFromHMONITOR(hmon, cnt.value, arr):
                    continue
                try:
                    for i in range(cnt.value):
                        mn, cur, mx = ctypes.c_uint32(0), ctypes.c_uint32(0), ctypes.c_uint32(100)
                        if dxva2.GetMonitorBrightness(arr[i].hPhysicalMonitor, ctypes.byref(mn), ctypes.byref(cur), ctypes.byref(mx)):
                            if monitor_idx < 0 or cur_idx == monitor_idx:
                                target = int(round(mn.value + (mx.value - mn.value) * (lvl / 100.0))) if mx.value > mn.value else lvl
                                if dxva2.SetMonitorBrightness(arr[i].hPhysicalMonitor, target):
                                    applied = True
                            cur_idx += 1
                finally:
                    dxva2.DestroyPhysicalMonitors(cnt.value, arr)
        except Exception:
            pass
        return applied

    def _ddc_worker(self) -> None:
        while True:
            with self._ddc_lock:
                if not self._ddc_pending:
                    self._ddc_running = False
                    return
                items = list(self._ddc_pending.items())
                self._ddc_pending.clear()
            for midx, lvl in items:
                ok = self._set_brightness_ddc(lvl, midx)
                if not ok and midx < 0:
                    try:
                        subprocess.run(
                            ["powershell", "-NoProfile", "-Command",
                             f"(Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods) | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1;Brightness={lvl}}} | Out-Null"],
                            capture_output=True, timeout=3.0,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                    except Exception:
                        pass

    def _read_brightness(self) -> int | None:
        # Native Win32 IOCTL_VIDEO_QUERY_DISPLAY_BRIGHTNESS (0.03ms, laptop internal panel)
        try:
            k32 = AsusFanController._k32()
            h = k32.CreateFileW(r"\\.\LCD", 0xC0000000, 3, None, 3, 0, None)
            if not AsusFanController._is_bad_handle(h):
                try:
                    buf = ctypes.create_string_buffer(3)
                    ret = ctypes.c_uint32(0)
                    if k32.DeviceIoControl(h, 0x230498, None, 0, buf, 3, ctypes.byref(ret), None) and ret.value >= 3:
                        policy, ac_b, dc_b = buf.raw[0], buf.raw[1], buf.raw[2]
                        val = dc_b if policy == 2 else ac_b
                        return max(0, min(100, int(val)))
                finally:
                    k32.CloseHandle(h)
        except Exception:
            pass
        # Desktop external monitor fallback via native DDC/CI (throttled every 10s)
        now = time.monotonic()
        if (now - self._last_ddc_poll) >= 10.0:
            self._last_ddc_poll = now
            vals = self._read_brightness_ddc_all()
            if vals:
                with self._lock:
                    self._monitors_brightness = vals
                return vals[0]
        return None

    def _sync_loop(self) -> None:
        while True:
            aud = self._read_audio()
            if aud is not None:
                with self._lock:
                    self._volume, self._muted = aud
            mic_m = self._read_mic_mute()
            if mic_m is not None:
                with self._lock:
                    self._mic_muted = mic_m
            nl = self._read_night_light()
            if nl is not None:
                with self._lock:
                    self._night_light = nl
            if time.time() >= self._bright_lock_until:
                br = self._read_brightness()
                if br is not None:
                    with self._lock:
                        self._brightness = br
            active = (time.monotonic() - _LAST_METRICS_REQ) < 12.0
            time.sleep(2.5 if active else 8.0)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "volume": self._volume,
                "muted": self._muted,
                "mic_muted": self._mic_muted,
                "night_light": self._night_light,
                "brightness": self._brightness,
                "monitors_brightness": list(self._monitors_brightness),
                "kbd_bl": self._kbd_bl,
                "disp_off": self._disp_off,
            }

    def set_volume(self, level: int) -> tuple[bool, dict]:
        lvl = max(0, min(100, int(level)))
        try:
            vol_ptr, vt = self._audio_endpoint()
            if vol_ptr:
                SetVol = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_float, ctypes.c_void_p)(vt(vol_ptr, 7))
                SetVol(vol_ptr, ctypes.c_float(lvl / 100.0), None)
                if lvl > 0:
                    SetMute = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)(vt(vol_ptr, 14))
                    SetMute(vol_ptr, 0, None)
            with self._lock:
                self._volume = lvl
                if lvl > 0:
                    self._muted = False
            OSD.show("volume", lvl)
            return True, self.snapshot()
        except Exception:
            return False, self.snapshot()

    def set_mute(self, val) -> tuple[bool, dict]:
        try:
            with self._lock:
                target = (not self._muted) if str(val).lower() == "toggle" else bool(val)
            vol_ptr, vt = self._audio_endpoint()
            if vol_ptr:
                SetMute = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)(vt(vol_ptr, 14))
                SetMute(vol_ptr, 1 if target else 0, None)
            with self._lock:
                self._muted = target
                cur_vol = self._volume
            OSD.show("volume", "mute" if target else cur_vol)
            return True, self.snapshot()
        except Exception:
            return False, self.snapshot()

    def set_brightness(self, level: int, monitor_idx: int = -1) -> tuple[bool, dict]:
        lvl = max(0, min(100, int(level)))
        midx = int(monitor_idx) if monitor_idx is not None else -1
        with self._lock:
            if midx < 0:
                self._brightness = lvl
                if self._monitors_brightness:
                    self._monitors_brightness = [lvl] * len(self._monitors_brightness)
            else:
                if midx < len(self._monitors_brightness):
                    self._monitors_brightness[midx] = lvl
                if midx == 0:
                    self._brightness = lvl
            self._bright_lock_until = time.time() + 4.0
        OSD.show("brightness", lvl)
        # Native Win32 IOCTL_VIDEO_SET_DISPLAY_BRIGHTNESS (instant, laptop internal panel)
        ok_native = False
        if midx < 0:
            try:
                k32 = AsusFanController._k32()
                h = k32.CreateFileW(r"\\.\LCD", 0xC0000000, 3, None, 3, 0, None)
                if not AsusFanController._is_bad_handle(h):
                    try:
                        inp = struct.pack("<BBB", 3, lvl, lvl)  # DISPLAYPOLICY_BOTH
                        ret = ctypes.c_uint32(0)
                        if k32.DeviceIoControl(h, 0x23049C, inp, 3, None, 0, ctypes.byref(ret), None):
                            ok_native = True
                    finally:
                        k32.CloseHandle(h)
            except Exception:
                pass
        if not ok_native:
            with self._ddc_lock:
                self._ddc_pending[midx] = lvl
                if not self._ddc_running:
                    self._ddc_running = True
                    threading.Thread(target=self._ddc_worker, daemon=True).start()
        return True, self.snapshot()

    def set_kbd_bl(self, level: int) -> tuple[bool, dict]:
        lvl = max(0, min(3, int(level)))
        with self._lock:
            self._kbd_bl = lvl
        OSD.show("kbd", str(lvl))
        try:
            k32 = AsusFanController._k32()
            h = k32.CreateFileW(r"\\.\ATKACPI", 0xC0000000, 3, None, 3, 0, None)
            if not AsusFanController._is_bad_handle(h):
                try:
                    inp = struct.pack("<4sIII", b"DEVS", 8, 0x00050021, 0x80 | lvl)
                    out = ctypes.create_string_buffer(64)
                    ret = ctypes.c_uint32(0)
                    k32.DeviceIoControl(h, AsusFanController.IOCTL, inp, len(inp), out, len(out), ctypes.byref(ret), None)
                finally:
                    k32.CloseHandle(h)
            return True, self.snapshot()
        except Exception:
            return False, self.snapshot()

    def media_key(self, action: str) -> tuple[bool, dict]:
        vk_map = {"prev": 0xB1, "play": 0xB3, "next": 0xB0, "stop": 0xB2}
        vk = vk_map.get((action or "").lower())
        if not vk:
            return False, self.snapshot()
        u32 = ctypes.windll.user32
        u32.keybd_event(vk, 0, 0, 0)
        u32.keybd_event(vk, 0, 2, 0)
        OSD.show("media", (action or "").lower())
        return True, self.snapshot()

    def sys_action(self, action: str) -> tuple[bool, dict]:
        act = (action or "").lower()
        u32 = ctypes.windll.user32
        if act == "lock":
            OSD.show("sys", "lock")
            u32.LockWorkStation()
            return True, self.snapshot()
        if act == "screen_off":
            with self._lock:
                going_off = not self._disp_off
                self._disp_off = going_off
            OSD.show("sys", "disp_off" if going_off else "disp_on")
            u32.GetForegroundWindow.restype = ctypes.c_void_p
            u32.GetDesktopWindow.restype = ctypes.c_void_p
            u32.SendNotifyMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_size_t, ctypes.c_ssize_t]
            hwnd = u32.GetForegroundWindow() or u32.GetDesktopWindow()
            if going_off:
                # Send to ONE single window (NEVER HWND_BROADCAST 0xFFFF, which spams all windows & locks display!)
                u32.SendNotifyMessageW(hwnd, 0x0112, 0xF170, 2)
            else:
                # Wake display reliably on Windows 11 via ES_DISPLAY_REQUIRED + SendInput
                ctypes.windll.kernel32.SetThreadExecutionState(0x00000003)  # ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
                u32.SendNotifyMessageW(hwnd, 0x0112, 0xF170, -1)
                class _KEYBDINPUT(ctypes.Structure):
                    _fields_ = [("wVk", ctypes.c_uint16), ("wScan", ctypes.c_uint16), ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]
                class _MOUSEINPUT(ctypes.Structure):
                    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_uint32), ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]
                class _INPUTUNION(ctypes.Union):
                    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT)]
                class _INPUT(ctypes.Structure):
                    _fields_ = [("type", ctypes.c_uint32), ("u", _INPUTUNION)]
                inps = (_INPUT * 4)()
                # Harmless Shift press/release + 1px mouse nudge back-and-forth
                inps[0].type = 1; inps[0].u.ki.wVk = 0x10; inps[0].u.ki.dwFlags = 0
                inps[1].type = 1; inps[1].u.ki.wVk = 0x10; inps[1].u.ki.dwFlags = 2
                inps[2].type = 0; inps[2].u.mi.dx = 1; inps[2].u.mi.dy = 0; inps[2].u.mi.dwFlags = 0x0001
                inps[3].type = 0; inps[3].u.mi.dx = -1; inps[3].u.mi.dy = 0; inps[3].u.mi.dwFlags = 0x0001
                u32.SendInput(4, ctypes.byref(inps), ctypes.sizeof(_INPUT))
            return True, self.snapshot()
        if act == "sleep":
            OSD.show("sys", "sleep")
            _notify_lock_state(True, "sleep", force_power=True)
            threading.Thread(target=lambda: (time.sleep(0.15), ctypes.windll.powrprof.SetSuspendState(0, 1, 0)), daemon=True).start()
            return True, self.snapshot()
        if act == "snip":
            OSD.show("sys", "snip")
            for vk in (0x5B, 0x10, 0x53):
                u32.keybd_event(vk, 0, 0, 0)
            for vk in (0x53, 0x10, 0x5B):
                u32.keybd_event(vk, 0, 2, 0)
            return True, self.snapshot()
        return False, self.snapshot()

    def dispatch(self, payload: dict) -> tuple[bool, dict]:
        ctype = str(payload.get("type") or "").lower()
        if ctype == "volume":
            return self.set_volume(payload.get("value", 50))
        if ctype == "mute":
            return self.set_mute(payload.get("value", "toggle"))
        if ctype == "mic_mute":
            return self.set_mic_mute(payload.get("value", "toggle"))
        if ctype == "night_light":
            return self.set_night_light(payload.get("value", "toggle"))
        if ctype == "project":
            return self.set_project_mode(str(payload.get("action") or payload.get("value") or ""))
        if ctype == "brightness":
            return self.set_brightness(payload.get("value", 50), payload.get("monitor", -1))
        if ctype == "kbd_bl":
            return self.set_kbd_bl(payload.get("value", 1))
        if ctype == "media":
            return self.media_key(str(payload.get("action") or payload.get("value") or ""))
        if ctype == "sys":
            return self.sys_action(str(payload.get("action") or payload.get("value") or ""))
        return False, self.snapshot()

    @staticmethod
    def _audio_session_manager():
        import uuid
        class _GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8),
            ]
            @classmethod
            def from_str(cls, s: str):
                u = uuid.UUID(s)
                return cls(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))

        def vt(ptr, idx: int):
            return ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))[idx]

        def rel(ptr):
            if ptr and ptr.value:
                try:
                    ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vt(ptr, 2))(ptr)
                except Exception:
                    pass

        ole32 = ctypes.windll.ole32
        ole32.CoInitialize(None)
        clsid = _GUID.from_str("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
        iid_enum = _GUID.from_str("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        iid_mgr2 = _GUID.from_str("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
        enum_ptr = ctypes.c_void_p()
        if ole32.CoCreateInstance(ctypes.byref(clsid), None, 23, ctypes.byref(iid_enum), ctypes.byref(enum_ptr)) != 0:
            return None, None, None, None, _GUID, vt, rel
        dev_ptr = ctypes.c_void_p()
        if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(vt(enum_ptr, 4))(enum_ptr, 0, 1, ctypes.byref(dev_ptr)) != 0 or not dev_ptr.value:
            rel(enum_ptr)
            return None, None, None, None, _GUID, vt, rel
        mgr_ptr = ctypes.c_void_p()
        if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_GUID), ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(vt(dev_ptr, 3))(dev_ptr, ctypes.byref(iid_mgr2), 23, None, ctypes.byref(mgr_ptr)) != 0 or not mgr_ptr.value:
            rel(dev_ptr); rel(enum_ptr)
            return None, None, None, None, _GUID, vt, rel
        senum_ptr = ctypes.c_void_p()
        if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(vt(mgr_ptr, 5))(mgr_ptr, ctypes.byref(senum_ptr)) != 0 or not senum_ptr.value:
            rel(mgr_ptr); rel(dev_ptr); rel(enum_ptr)
            return None, None, None, None, _GUID, vt, rel
        return enum_ptr, dev_ptr, mgr_ptr, senum_ptr, _GUID, vt, rel

    @staticmethod
    def _pretty_app_name(exe: str) -> str:
        if not exe or exe == "System Sounds":
            return "System Sounds"
        low = exe.lower()
        known = {
            "chrome.exe": "Chrome", "msedge.exe": "Edge", "firefox.exe": "Firefox",
            "brave.exe": "Brave", "opera.exe": "Opera", "spotify.exe": "Spotify",
            "discord.exe": "Discord", "steam.exe": "Steam", "steamwebhelper.exe": "Steam",
            "vlc.exe": "VLC", "obs64.exe": "OBS Studio", "zoom.exe": "Zoom",
            "whatsapp.exe": "WhatsApp", "telegram.exe": "Telegram", "code.exe": "VS Code",
        }
        if low in known:
            return known[low]
        base = os.path.splitext(exe)[0]
        return base[:1].upper() + base[1:] if base else exe

    def list_audio_sessions(self) -> list[dict]:
        enum_ptr, dev_ptr, mgr_ptr, senum_ptr, _GUID, vt, rel = self._audio_session_manager()
        if not senum_ptr:
            return []
        iid_ctl2 = _GUID.from_str("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")
        iid_svol = _GUID.from_str("{87CE5498-68D6-44E5-9215-6DA47EF883D8}")
        grouped: dict[str, dict] = {}
        try:
            cnt = ctypes.c_int(0)
            ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int))(vt(senum_ptr, 3))(senum_ptr, ctypes.byref(cnt))
            GetSess = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(vt(senum_ptr, 4))
            for i in range(cnt.value):
                ctl = ctypes.c_void_p()
                if GetSess(senum_ptr, i, ctypes.byref(ctl)) != 0 or not ctl.value:
                    continue
                ctl2 = ctypes.c_void_p()
                svol = ctypes.c_void_p()
                try:
                    QI = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(vt(ctl, 0))
                    if QI(ctl, ctypes.byref(iid_ctl2), ctypes.byref(ctl2)) != 0 or QI(ctl, ctypes.byref(iid_svol), ctypes.byref(svol)) != 0:
                        continue
                    pid = ctypes.c_uint32(0)
                    ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32))(vt(ctl2, 14))(ctl2, ctypes.byref(pid))
                    vol = ctypes.c_float(0)
                    mut = ctypes.c_int(0)
                    ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_float))(vt(svol, 4))(svol, ctypes.byref(vol))
                    ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int))(vt(svol, 6))(svol, ctypes.byref(mut))
                    exe = "System Sounds"
                    exe_path = ""
                    if pid.value > 0:
                        try:
                            proc = psutil.Process(pid.value)
                            exe = proc.name()
                            try:
                                exe_path = proc.exe() or ""
                            except Exception:
                                exe_path = ""
                        except Exception:
                            continue
                    key = exe.lower()
                    if exe_path:
                        self._audio_exe_paths[key] = exe_path
                    v_pct = max(0, min(100, int(round(vol.value * 100))))
                    m_bool = bool(mut.value)
                    if key not in grouped:
                        grouped[key] = {
                            "exe": exe,
                            "name": self._pretty_app_name(exe),
                            "volume": v_pct,
                            "muted": m_bool,
                            "is_system": exe == "System Sounds",
                            "has_icon": bool(exe_path),
                        }
                finally:
                    rel(svol); rel(ctl2); rel(ctl)
        finally:
            rel(senum_ptr); rel(mgr_ptr); rel(dev_ptr); rel(enum_ptr)
        items = list(grouped.values())
        items.sort(key=lambda x: (1 if x["is_system"] else 0, x["name"].lower()))
        return items

    def set_audio_session(self, target_exe: str, volume: int | None = None, muted: bool | None = None) -> bool:
        tgt = (target_exe or "").strip().lower()
        if not tgt:
            return False
        enum_ptr, dev_ptr, mgr_ptr, senum_ptr, _GUID, vt, rel = self._audio_session_manager()
        if not senum_ptr:
            return False
        iid_ctl2 = _GUID.from_str("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")
        iid_svol = _GUID.from_str("{87CE5498-68D6-44E5-9215-6DA47EF883D8}")
        changed = False
        try:
            cnt = ctypes.c_int(0)
            ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int))(vt(senum_ptr, 3))(senum_ptr, ctypes.byref(cnt))
            GetSess = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(vt(senum_ptr, 4))
            for i in range(cnt.value):
                ctl = ctypes.c_void_p()
                if GetSess(senum_ptr, i, ctypes.byref(ctl)) != 0 or not ctl.value:
                    continue
                ctl2 = ctypes.c_void_p()
                svol = ctypes.c_void_p()
                try:
                    QI = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(vt(ctl, 0))
                    if QI(ctl, ctypes.byref(iid_ctl2), ctypes.byref(ctl2)) != 0 or QI(ctl, ctypes.byref(iid_svol), ctypes.byref(svol)) != 0:
                        continue
                    pid = ctypes.c_uint32(0)
                    ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32))(vt(ctl2, 14))(ctl2, ctypes.byref(pid))
                    exe = "System Sounds"
                    if pid.value > 0:
                        try:
                            exe = psutil.Process(pid.value).name()
                        except Exception:
                            continue
                    if exe.lower() != tgt:
                        continue
                    if volume is not None:
                        lvl = max(0, min(100, int(volume)))
                        ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_float, ctypes.c_void_p)(vt(svol, 3))(svol, ctypes.c_float(lvl / 100.0), None)
                        if lvl > 0 and muted is None:
                            ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)(vt(svol, 5))(svol, 0, None)
                        changed = True
                    if muted is not None:
                        ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)(vt(svol, 5))(svol, 1 if muted else 0, None)
                        changed = True
                finally:
                    rel(svol); rel(ctl2); rel(ctl)
        finally:
            rel(senum_ptr); rel(mgr_ptr); rel(dev_ptr); rel(enum_ptr)
        return changed


PING_WATCHER = PingWatcher()
FAN_CTRL = AsusFanController()
POWER_CTRL = PowerPlanController()
LAPTOP_CTRL = LaptopControlController()
COLLECTOR = TelemetryCollector()

_SNAP_LOCK = threading.Lock()
_CACHED_SNAP: dict = {}


def _snapshot_worker() -> None:
    """Demand-adaptive background telemetry sampler: 0.75s when dashboard active, 3.0s when idle."""
    global _CACHED_SNAP
    while True:
        try:
            snap = COLLECTOR.snapshot()
            with _SNAP_LOCK:
                _CACHED_SNAP = snap
        except Exception:
            pass
        active = (time.monotonic() - _LAST_METRICS_REQ) < 10.0
        time.sleep(0.75 if active else 3.0)


def get_fast_snapshot() -> dict:
    global _CACHED_SNAP
    with _SNAP_LOCK:
        if _CACHED_SNAP:
            return dict(_CACHED_SNAP)
    snap = COLLECTOR.snapshot()
    with _SNAP_LOCK:
        _CACHED_SNAP = snap
    return dict(snap)


threading.Thread(target=_snapshot_worker, daemon=True).start()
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
    "device_model": "iphone16",
    "layouts_by_template": {},
    "saved_grid_presets": [],
    "card_inner_order": {},
    "card_inner_layout": {},
    "refresh_ms": 1000,
    "warn_temp": 72,
    "hot_temp": 85,
    "shortcuts": [
        {"id": "chrome",   "name": "Chrome",       "target": "chrome.exe",        "icon": "auto",     "color": "#00e5ff"},
        {"id": "explorer", "name": "Files",        "target": "explorer.exe",      "icon": "auto",     "color": "#ffb300"},
        {"id": "taskmgr",  "name": "Task Mgr",     "target": "taskmgr.exe",       "icon": "auto",     "color": "#34d399"},
        {"id": "calc",     "name": "Calculator",   "target": "calc.exe",          "icon": "auto",     "color": "#a855f7"},
        {"id": "notepad",  "name": "Notepad",      "target": "notepad.exe",       "icon": "auto",     "color": "#60a5fa"},
        {"id": "youtube",  "name": "YouTube",      "target": "https://youtube.com","icon": "auto",    "color": "#ff3b4e"},
        {"id": "spotify",  "name": "Spotify",      "target": "https://open.spotify.com", "icon": "auto", "color": "#10b981"},
        {"id": "settings", "name": "Win Settings", "target": "ms-settings:",      "icon": "app",      "color": "#94a3b8"},
    ],
}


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


class VirtualCamManager:
    """Receives JPEG frames from iPhone browser and streams to MJPEG + OBS Virtual Camera."""

    VCAM_W = 1280
    VCAM_H = 720
    VCAM_FPS = 30

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._frame: bytes | None = None
        self._frame_seq: int = 0
        self._last_ts: float = 0.0
        self._fps_times: list[float] = []
        self._src_w: int = 0
        self._src_h: int = 0
        self._vcam_enabled: bool = True
        self._mirror: bool = False
        self._vcam_active: bool = False
        self._vcam_device: str = ""
        self._vcam_error: str = ""
        threading.Thread(target=self._vcam_loop, daemon=True).start()

    def push_frame(self, jpg: bytes) -> None:
        now = time.monotonic()
        with self._cond:
            self._frame = jpg
            self._frame_seq += 1
            self._last_ts = now
            self._fps_times.append(now)
            cutoff = now - 2.0
            while self._fps_times and self._fps_times[0] < cutoff:
                self._fps_times.pop(0)
            self._cond.notify_all()

    def stop_stream(self) -> None:
        with self._cond:
            self._frame = None
            self._last_ts = 0.0
            self._fps_times.clear()
            self._frame_seq += 1
            self._cond.notify_all()

    def set_config(self, vcam_enabled: bool | None = None, mirror: bool | None = None) -> dict:
        with self._cond:
            if vcam_enabled is not None:
                self._vcam_enabled = bool(vcam_enabled)
            if mirror is not None:
                self._mirror = bool(mirror)
            self._cond.notify_all()
        return self.status()

    def wait_frame(self, last_seq: int, timeout: float = 2.0) -> tuple[bytes | None, int]:
        with self._cond:
            if self._frame_seq == last_seq:
                self._cond.wait(timeout=timeout)
            return self._frame, self._frame_seq

    def status(self) -> dict:
        now = time.monotonic()
        with self._cond:
            streaming = bool(self._frame and (now - self._last_ts) < 3.0)
            fps = 0.0
            if streaming and len(self._fps_times) >= 2:
                span = self._fps_times[-1] - self._fps_times[0]
                if span > 0.05:
                    fps = round((len(self._fps_times) - 1) / span, 1)
            return {
                "streaming": streaming,
                "fps": fps,
                "width": self._src_w,
                "height": self._src_h,
                "vcam_enabled": self._vcam_enabled,
                "vcam_active": self._vcam_active,
                "vcam_device": self._vcam_device,
                "vcam_error": self._vcam_error,
                "mirror": self._mirror,
                "ip": COLLECTOR._local_ip(),
                "http_port": PORT,
                "https_port": HTTPS_PORT,
            }

    def _vcam_loop(self) -> None:
        cam = None
        last_seq = 0
        try:
            import numpy as np
            from PIL import Image
            import pyvirtualcam
        except Exception as exc:
            with self._cond:
                self._vcam_error = str(exc)
            return

        out_buf = np.zeros((self.VCAM_H, self.VCAM_W, 3), dtype=np.uint8)
        last_box = (0, 0, self.VCAM_W, self.VCAM_H)
        while True:
            jpg = None
            want_vcam = False
            mirror = False
            with self._cond:
                now = time.monotonic()
                alive = bool(self._frame and (now - self._last_ts) < 6.0)
                if self._frame_seq == last_seq or not (alive and self._vcam_enabled):
                    # Sleep 0% CPU until a new frame arrives (or check 6s timeout if vcam is open)
                    self._cond.wait(timeout=2.0 if cam is not None else 10.0)
                    now = time.monotonic()
                    alive = bool(self._frame and (now - self._last_ts) < 6.0)
                want_vcam = alive and self._vcam_enabled
                if want_vcam and self._frame_seq != last_seq:
                    jpg = self._frame
                    last_seq = self._frame_seq
                    mirror = self._mirror
                elif not want_vcam:
                    last_seq = self._frame_seq

            if not want_vcam:
                if cam is not None:
                    try:
                        cam.close()
                    except Exception:
                        pass
                    cam = None
                    with self._cond:
                        self._vcam_active = False
                continue

            if jpg is None:
                continue

            try:
                img = Image.open(io.BytesIO(jpg))
                if img.mode != "RGB":
                    img = img.convert("RGB")
                sw, sh = img.size

                if (sw, sh) != (self.VCAM_W, self.VCAM_H):
                    scale = min(self.VCAM_W / sw, self.VCAM_H / sh)
                    nw = max(1, int(round(sw * scale)))
                    nh = max(1, int(round(sh * scale)))
                    if (nw, nh) != (sw, sh):
                        img = img.resize((nw, nh), Image.BILINEAR)
                    arr = np.asarray(img, dtype=np.uint8)
                    if mirror:
                        arr = arr[:, ::-1, :]
                    ox = (self.VCAM_W - nw) // 2
                    oy = (self.VCAM_H - nh) // 2
                    box = (ox, oy, nw, nh)
                    if box != last_box:
                        out_buf.fill(0)
                        last_box = box
                    out_buf[oy : oy + nh, ox : ox + nw] = arr
                    frame_to_send = out_buf
                else:
                    arr = np.asarray(img, dtype=np.uint8)
                    frame_to_send = np.ascontiguousarray(arr[:, ::-1, :]) if mirror else arr

                if cam is None:
                    try:
                        cam = pyvirtualcam.Camera(width=self.VCAM_W, height=self.VCAM_H, fps=self.VCAM_FPS, backend="obs")
                    except Exception:
                        cam = pyvirtualcam.Camera(width=self.VCAM_W, height=self.VCAM_H, fps=self.VCAM_FPS)
                    with self._cond:
                        self._vcam_active = True
                        self._vcam_device = getattr(cam, "device", "OBS Virtual Camera")
                        self._vcam_error = ""

                with self._cond:
                    self._src_w = sw
                    self._src_h = sh

                cam.send(frame_to_send)
            except Exception as exc:
                with self._cond:
                    self._vcam_error = str(exc)
                    self._vcam_active = False
                if cam is not None:
                    try:
                        cam.close()
                    except Exception:
                        pass
                    cam = None
                time.sleep(0.5)


CAM_MGR = VirtualCamManager()


_PROTECTED_PROCS = {
    "system", "system idle process", "idle", "registry", "memory compression",
    "smss.exe", "csrss.exe", "wininit.exe", "services.exe", "lsass.exe",
    "winlogon.exe", "dwm.exe", "svchost.exe", "fontdrvhost.exe",
}
_PROC_CACHE_LOCK = threading.Lock()
_PROC_CPU_MAP: dict[int, float] = {}
_PROC_LAST_TS: float = 0.0
_PROC_LAST_LIST: list[dict] = []


def get_top_processes(sort_by: str = "ram", grouped: bool = True, limit: int = 16) -> dict:
    """Return rich top apps/processes with window titles, thread counts, RAM%, CPU%, and summary."""
    global _PROC_LAST_TS, _PROC_LAST_LIST
    now = time.monotonic()
    with _PROC_CACHE_LOCK:
        if (now - _PROC_LAST_TS) >= 2.0 or not _PROC_LAST_LIST:
            ncpu = max(1, psutil.cpu_count(logical=True) or 1)
            my_pid = os.getpid()
            # Map pid -> visible window title for instant app identification
            win_by_pid: dict[int, str] = {}
            try:
                for _hwnd, wtitle, wpid in _list_visible_windows():
                    if wpid and wtitle and wpid not in win_by_pid:
                        win_by_pid[wpid] = wtitle
            except Exception:
                pass
            vm = psutil.virtual_memory()
            total_ram_mb = max(1.0, vm.total / (1024.0 * 1024.0))
            rows: list[dict] = []
            for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info", "num_threads", "status"]):
                try:
                    info = p.info
                    pid = int(info.get("pid") or 0)
                    name = str(info.get("name") or "")
                    low = name.lower()
                    if pid <= 4 or low in ("system idle process", "idle", "system", "registry", "memory compression"):
                        continue
                    raw_cpu = float(info.get("cpu_percent") or 0.0)
                    cpu_pct = round(min(100.0, raw_cpu / ncpu), 1)
                    mi = info.get("memory_info")
                    ram_mb = round((mi.rss / (1024.0 * 1024.0)), 1) if mi else 0.0
                    ram_pct = round(min(100.0, (ram_mb / total_ram_mb) * 100.0), 1)
                    rows.append({
                        "pid": pid,
                        "name": name,
                        "title": win_by_pid.get(pid, ""),
                        "cpu": cpu_pct,
                        "ram_mb": ram_mb,
                        "ram_pct": ram_pct,
                        "threads": int(info.get("num_threads") or 0),
                        "status": str(info.get("status") or "running"),
                        "count": 1,
                        "protected": (pid == my_pid) or (low in _PROTECTED_PROCS),
                    })
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue
            _PROC_LAST_LIST = rows
            _PROC_LAST_TS = now
        snapshot = list(_PROC_LAST_LIST)

    total_procs = len(snapshot)
    vm = psutil.virtual_memory()
    summary = {
        "total_procs": total_procs,
        "ram_used_gb": round((vm.total - vm.available) / (1024.0 ** 3), 1),
        "ram_total_gb": round(vm.total / (1024.0 ** 3), 1),
        "ram_pct": round(vm.percent, 0),
    }

    if grouped:
        by_name: dict[str, dict] = {}
        for r in snapshot:
            key = r["name"].lower()
            g = by_name.get(key)
            if g is None:
                by_name[key] = dict(r)
            else:
                g["cpu"] = round(min(100.0, g["cpu"] + r["cpu"]), 1)
                g["ram_mb"] = round(g["ram_mb"] + r["ram_mb"], 1)
                g["ram_pct"] = round(min(100.0, g["ram_pct"] + r["ram_pct"]), 1)
                g["threads"] += r["threads"]
                g["count"] += 1
                g["protected"] = g["protected"] or r["protected"]
                if not g["title"] and r["title"]:
                    g["title"] = r["title"]
                    g["pid"] = r["pid"]
        out_list = list(by_name.values())
    else:
        out_list = snapshot

    if sort_by == "cpu":
        out_list.sort(key=lambda r: (r["cpu"], r["ram_mb"]), reverse=True)
    elif sort_by == "name":
        out_list.sort(key=lambda r: (0 if r["title"] else 1, r["name"].lower()))
    else:
        out_list.sort(key=lambda r: (r["ram_mb"], r["cpu"]), reverse=True)

    return {
        "summary": summary,
        "procs": out_list[: max(1, min(30, int(limit)))],
    }


def kill_process_target(pid: int | None = None, name: str | None = None) -> tuple[bool, str]:
    """Instantly terminate a process by PID or entire app group by exe name (blocks critical processes)."""
    global _PROC_LAST_TS
    my_pid = os.getpid()
    if name:
        low = str(name).strip().lower()
        if not low or low in _PROTECTED_PROCS:
            return False, f"Protected system app ({low})"
        killed = 0
        for p in psutil.process_iter(["pid", "name"]):
            try:
                if (p.info.get("name") or "").lower() == low and int(p.info.get("pid") or 0) != my_pid:
                    p.kill()
                    killed += 1
            except Exception:
                pass
        if killed == 0:
            try:
                r = subprocess.run(
                    ["taskkill", "/f", "/im", str(name).strip()],
                    capture_output=True, timeout=3.0,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if r.returncode == 0:
                    killed = 1
            except Exception:
                pass
        with _PROC_CACHE_LOCK:
            _PROC_LAST_TS = 0.0
        return (killed > 0), (f"Killed {name} ({killed} proc)" if killed > 0 else f"Failed to terminate {name}")

    try:
        pid_i = int(pid)
    except Exception:
        return False, "Invalid PID"
    if pid_i <= 4 or pid_i == my_pid:
        return False, "Protected process"
    try:
        p = psutil.Process(pid_i)
        pname = (p.name() or "").lower()
        if pname in _PROTECTED_PROCS:
            return False, f"Protected system process ({pname})"
        p.kill()
        try:
            p.wait(timeout=1.5)
        except Exception:
            pass
        with _PROC_CACHE_LOCK:
            _PROC_LAST_TS = 0.0
        return True, f"Killed {pname} (PID {pid_i})"
    except psutil.NoSuchProcess:
        with _PROC_CACHE_LOCK:
            _PROC_LAST_TS = 0.0
        return True, f"PID {pid_i} already closed"
    except Exception as exc:
        try:
            subprocess.run(
                ["taskkill", "/f", "/pid", str(pid_i)],
                capture_output=True, timeout=3.0,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            with _PROC_CACHE_LOCK:
                _PROC_LAST_TS = 0.0
            return True, f"Force killed PID {pid_i}"
        except Exception:
            return False, str(exc)


_LOCK_COND = threading.Condition()
_LOCK_STATE = False
_LOCK_REASON = "active"  # active | locked | sleep | shutdown
_FORCE_POWER_LOCK = False
_LOCK_SEQ = 0
_LOCK_WATCHER_STARTED = False
_PWR_WNDPROC_REF = None


def _notify_lock_state(locked: bool, reason: str, force_power: bool | None = None) -> None:
    global _LOCK_STATE, _LOCK_REASON, _FORCE_POWER_LOCK, _LOCK_SEQ
    with _LOCK_COND:
        if force_power is not None:
            _FORCE_POWER_LOCK = force_power
        if locked != _LOCK_STATE or reason != _LOCK_REASON:
            _LOCK_STATE = locked
            _LOCK_REASON = reason
            _LOCK_SEQ += 1
            _LOCK_COND.notify_all()


def _start_power_event_listener() -> None:
    """Zero-CPU hidden Win32 window listening for WM_POWERBROADCAST (Sleep) & WM_ENDSESSION (Shutdown/Restart)."""
    def _run() -> None:
        global _PWR_WNDPROC_REF
        try:
            u32 = ctypes.windll.user32
            k32 = ctypes.windll.kernel32
            LRESULT = ctypes.c_ssize_t
            WPARAM = ctypes.c_size_t
            LPARAM = ctypes.c_ssize_t
            WNDPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_void_p, ctypes.c_uint, WPARAM, LPARAM)

            class _WNDCLASSEXW(ctypes.Structure):
                _fields_ = [
                    ("cbSize", ctypes.c_uint), ("style", ctypes.c_uint), ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", ctypes.c_void_p),
                    ("hIcon", ctypes.c_void_p), ("hCursor", ctypes.c_void_p), ("hbrBackground", ctypes.c_void_p),
                    ("lpszMenuName", ctypes.c_wchar_p), ("lpszClassName", ctypes.c_wchar_p), ("hIconSm", ctypes.c_void_p),
                ]

            class _POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            class _MSG(ctypes.Structure):
                _fields_ = [
                    ("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint), ("wParam", WPARAM),
                    ("lParam", LPARAM), ("time", ctypes.c_uint32), ("pt", _POINT),
                ]

            k32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
            k32.GetModuleHandleW.restype = ctypes.c_void_p
            u32.DefWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_uint, WPARAM, LPARAM]
            u32.DefWindowProcW.restype = LRESULT
            u32.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
            u32.RegisterClassExW.restype = ctypes.c_uint16
            u32.CreateWindowExW.argtypes = [
                ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            ]
            u32.CreateWindowExW.restype = ctypes.c_void_p
            u32.GetMessageW.argtypes = [ctypes.POINTER(_MSG), ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
            u32.GetMessageW.restype = ctypes.c_int
            u32.TranslateMessage.argtypes = [ctypes.POINTER(_MSG)]
            u32.DispatchMessageW.argtypes = [ctypes.POINTER(_MSG)]

            def _wndproc(hwnd, msg, wp, lp):
                # WM_POWERBROADCAST (0x0218)
                if msg == 0x0218:
                    if wp == 0x0004:  # PBT_APMSUSPEND (going to Sleep/Hibernate)
                        _notify_lock_state(True, "sleep", force_power=True)
                    elif wp in (0x0007, 0x0012):  # PBT_APMRESUMESUSPEND / PBT_APMRESUMEAUTOMATIC
                        locked_now = DashboardHandler._is_workstation_locked()
                        _notify_lock_state(locked_now, "locked" if locked_now else "active", force_power=False)
                # WM_QUERYENDSESSION (0x0011) -> Shutdown or Restart initiated (never block Windows!)
                elif msg == 0x0011:
                    _notify_lock_state(True, "shutdown", force_power=True)
                    return 1
                # WM_ENDSESSION (0x0016)
                elif msg == 0x0016:
                    if wp:
                        _notify_lock_state(True, "shutdown", force_power=True)
                    else:
                        # Shutdown was cancelled by user
                        locked_now = DashboardHandler._is_workstation_locked()
                        _notify_lock_state(locked_now, "locked" if locked_now else "active", force_power=False)
                    return 0
                return u32.DefWindowProcW(hwnd, msg, wp, lp)

            _PWR_WNDPROC_REF = WNDPROC(_wndproc)
            hinst = k32.GetModuleHandleW(None)
            cls_name = f"VeloHUDPwrHook_{os.getpid()}"
            wc = _WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
            wc.lpfnWndProc = _PWR_WNDPROC_REF
            wc.hInstance = hinst
            wc.lpszClassName = cls_name
            u32.RegisterClassExW(ctypes.byref(wc))
            # Top-level hidden window (NOT HWND_MESSAGE, because WM_POWERBROADCAST & WM_ENDSESSION require top-level)
            hwnd = u32.CreateWindowExW(0, cls_name, "VeloHUDPwrHook", 0, 0, 0, 0, 0, None, None, hinst, None)
            if not hwnd:
                return
            m = _MSG()
            while u32.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
                u32.TranslateMessage(ctypes.byref(m))
                u32.DispatchMessageW(ctypes.byref(m))
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True, name="PowerEventWatcher").start()


def _ensure_lock_watcher() -> None:
    global _LOCK_WATCHER_STARTED, _LOCK_STATE, _LOCK_REASON, _LOCK_SEQ
    with _LOCK_COND:
        if _LOCK_WATCHER_STARTED:
            return
        _LOCK_WATCHER_STARTED = True
        _LOCK_STATE = DashboardHandler._is_workstation_locked()
        _LOCK_REASON = "locked" if _LOCK_STATE else "active"

    _start_power_event_listener()

    def _watch() -> None:
        while True:
            if not _FORCE_POWER_LOCK:
                cur = DashboardHandler._is_workstation_locked()
                _notify_lock_state(cur, "locked" if cur else "active")
            time.sleep(0.06)

    threading.Thread(target=_watch, daemon=True, name="LockWatcher").start()


class DashboardHandler(BaseHTTPRequestHandler):
    """HTTP handler serving live JSON metrics and standalone index.html."""

    def setup(self) -> None:
        try:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        super().setup()

    def _handle_cam_ws(self) -> None:
        """Zero-dependency RFC 6455 binary WebSocket receiver for ultra-low-latency camera frames."""
        ws_key = self.headers.get("Sec-WebSocket-Key", "").strip()
        if not ws_key:
            self.send_error(400, "Missing Sec-WebSocket-Key")
            return
        accept = base64.b64encode(
            hashlib.sha1((ws_key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
        ).decode("ascii")
        self.wfile.write(
            (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            ).encode("ascii")
        )
        self.wfile.flush()
        self.close_connection = True

        def _read_exact(n: int) -> bytes:
            chunks = []
            rem = n
            while rem > 0:
                chunk = self.rfile.read(rem)
                if not chunk:
                    raise EOFError("WS closed")
                chunks.append(chunk)
                rem -= len(chunk)
            return b"".join(chunks)

        try:
            import numpy as _np
        except Exception:
            _np = None

        try:
            while True:
                hdr = _read_exact(2)
                opcode = hdr[0] & 0x0F
                masked = (hdr[1] & 0x80) != 0
                length = hdr[1] & 0x7F
                if length == 126:
                    length = struct.unpack("!H", _read_exact(2))[0]
                elif length == 127:
                    length = struct.unpack("!Q", _read_exact(8))[0]
                if length > 6 * 1024 * 1024:
                    break
                mask_key = _read_exact(4) if masked else b""
                payload = _read_exact(length) if length > 0 else b""
                if masked and payload:
                    if _np is not None:
                        n_len = len(payload)
                        n4 = n_len & ~3
                        arr = _np.frombuffer(payload, dtype=_np.uint8).copy()
                        if n4:
                            mask_u32 = struct.unpack("<I", mask_key)[0]
                            arr[:n4].view(_np.uint32)[:] ^= mask_u32
                        for i in range(n4, n_len):
                            arr[i] ^= mask_key[i & 3]
                        payload = arr.tobytes()
                    else:
                        payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))

                if opcode == 0x8:  # Close
                    break
                if opcode == 0x9:  # Ping -> Pong
                    self.wfile.write(bytes([0x8A, len(payload)]) + payload)
                    self.wfile.flush()
                    continue
                if opcode == 0x2 and payload:  # Binary JPEG frame
                    CAM_MGR.push_frame(payload)
                elif opcode == 0x1 and payload == b"stop":
                    CAM_MGR.stop_stream()
        except Exception:
            pass

    def log_message(self, format: str, *args) -> None:
        return  # Keep console quiet for 1s polling

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    @staticmethod
    def _is_workstation_locked() -> bool:
        try:
            k32 = ctypes.windll.kernel32
            wts = ctypes.windll.wtsapi32
            sid = k32.WTSGetActiveConsoleSessionId()
            if sid == 0xFFFFFFFF:
                sid = -1
            p = ctypes.c_void_p()
            n = ctypes.c_uint32(0)
            # WTSSessionInfoEx = 25 -> WTSINFOEXW (on x64: Level[0], pad[1], SessionId[2], SessionState[3], SessionFlags[4])
            # WTS_SESSIONSTATE_LOCK = 0, WTS_SESSIONSTATE_UNLOCK = 1
            ok = wts.WTSQuerySessionInformationW(0, sid, 25, ctypes.byref(p), ctypes.byref(n))
            if not ok or not p.value:
                return False
            try:
                if n.value >= 20:
                    vals = (ctypes.c_uint32 * 5).from_address(p.value)
                    level = vals[0]
                    if level == 1:
                        # 64-bit struct has 4-byte padding after Level before Data; 32-bit has none
                        flags_idx = 4 if ctypes.sizeof(ctypes.c_void_p) == 8 else 3
                        return vals[flags_idx] == 0
                return False
            finally:
                wts.WTSFreeMemory(p)
        except Exception:
            return False

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in ("/api/procs/kill", "/api/launch", "/api/control", "/api/fan", "/api/power") and self._is_workstation_locked():
            self._send_json(423, {"ok": False, "locked": True, "error": "PC terkunci"})
            return
        if path == "/api/procs/kill":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                pid = payload.get("pid") if isinstance(payload, dict) else None
                pname = payload.get("name") if isinstance(payload, dict) else None
                sort_by = str(payload.get("sort", "ram")) if isinstance(payload, dict) else "ram"
                grouped = bool(payload.get("grouped", True)) if isinstance(payload, dict) else True
                ok, detail = kill_process_target(pid=pid, name=pname)
                res_data = get_top_processes(sort_by=sort_by, grouped=grouped, limit=16)
                self._send_json(200 if ok else 400, {
                    "ok": ok,
                    "detail": detail,
                    "summary": res_data["summary"],
                    "procs": res_data["procs"],
                })
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/extract_icon":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                sid = re.sub(r"[^a-zA-Z0-9_-]", "", str(payload.get("id", "sc"))) or "sc"
                target = str(payload.get("target", "")).strip()
                if not target:
                    self._send_json(400, {"ok": False, "error": "Target kosong"})
                    return
                # Clear cached icon for this target so we force a fresh extraction
                with _ICON_LOCK:
                    _ICON_CACHE.pop(target, None)
                # Try desktop-user token extraction FIRST for mapped network drives or .lnk shortcuts
                # (so S:\..., Z:\..., and .lnk pointing to S:/Z: work WITHOUT EnableLinkedConnections!)
                clean_t = os.path.expandvars(target.strip().strip('"'))
                dbg: list[str] = []
                icon_data = None
                if re.match(r"^[a-zA-Z]:[\\/]", clean_t) and (not os.path.exists(clean_t) or clean_t.lower().endswith(".lnk")):
                    icon_data = _extract_icon_as_desktop_user(clean_t, dbg)
                if not icon_data:
                    icon_data = get_shortcut_icon(target)
                if isinstance(icon_data, str) and icon_data.startswith("http"):
                    try:
                        req = urllib.request.Request(icon_data, headers={"User-Agent": "Mozilla/5.0"})
                        with urllib.request.urlopen(req, timeout=6) as resp:
                            icon_data = resp.read()
                    except Exception:
                        icon_data = None
                if isinstance(icon_data, bytes) and len(icon_data) > 0:
                    up_dir = os.path.join(BASE_DIR, "assets", "uploads")
                    os.makedirs(up_dir, exist_ok=True)
                    fname = f"ico_{sid}_{int(time.time())}.png"
                    with open(os.path.join(up_dir, fname), "wb") as f:
                        f.write(icon_data)
                    self._send_json(200, {"ok": True, "url": f"assets/uploads/{fname}", "size": len(icon_data)})
                    return
                self._send_json(404, {"ok": False, "error": "Icon not found" + (f" ({'; '.join(dbg)})" if dbg else "")})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
            return
        if path == "/api/cam/frame":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 6 * 1024 * 1024:
                    self._send_json(400, {"ok": False, "error": "Invalid frame size"})
                    return
                raw = self.rfile.read(length)
                CAM_MGR.push_frame(raw)
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
            return
        if path == "/api/cam/stop":
            CAM_MGR.stop_stream()
            self._send_json(200, {"ok": True, "cam": CAM_MGR.status()})
            return
        if path == "/api/cam/config":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                st = CAM_MGR.set_config(
                    vcam_enabled=payload.get("vcam_enabled") if isinstance(payload, dict) else None,
                    mirror=payload.get("mirror") if isinstance(payload, dict) else None,
                )
                self._send_json(200, {"ok": True, "cam": st})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/upload_bg":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                sid = re.sub(r"[^a-zA-Z0-9_-]", "", str(payload.get("id", "sc"))) or "sc"
                data_url = str(payload.get("data_url", ""))
                m = re.match(r"^data:image/(png|jpeg|jpg|webp|gif);base64,(.+)$", data_url, re.I | re.S)
                if not m:
                    self._send_json(400, {"ok": False, "error": "Invalid image data"})
                    return
                ext = m.group(1).lower().replace("jpeg", "jpg")
                img_bytes = base64.b64decode(m.group(2))
                up_dir = os.path.join(BASE_DIR, "assets", "uploads")
                os.makedirs(up_dir, exist_ok=True)
                fname = f"{sid}_{int(time.time())}.{ext}"
                with open(os.path.join(up_dir, fname), "wb") as f:
                    f.write(img_bytes)
                self._send_json(200, {"ok": True, "url": f"assets/uploads/{fname}"})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
            return
        if path == "/api/launch":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                sid = str(payload.get("id", "")) if isinstance(payload, dict) else ""
                cfg = load_settings()
                item = next((s for s in cfg.get("shortcuts", []) if str(s.get("id")) == sid), None)
                if not item or not item.get("target"):
                    self._send_json(404, {"ok": False, "error": "Shortcut not found"})
                    return
                target = os.path.expandvars(str(item["target"]).strip())
                if len(target) >= 2 and target[0] == '"' and target[-1] == '"' and target.count('"') == 2:
                    target = target[1:-1]
                before_hwnds = {h for h, _t, _p in _list_visible_windows()}
                # Smart launch: mapped network drives (e.g. S:\...) not visible in elevated Admin session
                # -> launch directly via explorer.exe's non-elevated desktop user token!
                if re.match(r"^[a-zA-Z]:[\\/]", target) and not os.path.exists(target):
                    if not _launch_as_desktop_user(target):
                        raise FileNotFoundError(f"Cannot launch network path: {target}")
                elif (
                    os.path.exists(target)
                    or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target)
                    or (" " not in target)
                ):
                    try:
                        os.startfile(target)
                    except OSError:
                        if not _launch_as_desktop_user(target):
                            raise
                else:
                    subprocess.Popen(target, shell=True, creationflags=0x08000000)
                threading.Thread(
                    target=_focus_after_launch,
                    args=(target, str(item.get("name", "")), before_hwnds),
                    daemon=True,
                ).start()
                self._send_json(200, {"ok": True, "launched": item.get("name", sid)})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
            return
        if path == "/api/audio/sessions":
            self._send_json(200, {
                "ok": True,
                "master": LAPTOP_CTRL.snapshot(),
                "outputs": LAPTOP_CTRL.list_audio_outputs(),
                "sessions": LAPTOP_CTRL.list_audio_sessions(),
            })
            return
        if path == "/api/audio/output":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                did = str(payload.get("id") or "")
                ok = LAPTOP_CTRL.set_audio_output(did)
                self._send_json(200 if ok else 400, {"ok": ok, "outputs": LAPTOP_CTRL.list_audio_outputs()})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/power":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                plan = payload.get("plan", "balanced") if isinstance(payload, dict) else "balanced"
                ok, res = POWER_CTRL.set_plan(str(plan))
                self._send_json(200 if ok else 500, {"ok": ok, "power_plan": POWER_CTRL.get_active(), "detail": res})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/audio/session":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                exe = str(payload.get("exe") or "")
                vol = payload.get("volume") if "volume" in payload and payload.get("volume") is not None else None
                mut = bool(payload.get("muted")) if "muted" in payload and payload.get("muted") is not None else None
                ok = LAPTOP_CTRL.set_audio_session(exe, volume=vol, muted=mut)
                self._send_json(200 if ok else 404, {"ok": ok})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/control":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                ok, snap = LAPTOP_CTRL.dispatch(payload if isinstance(payload, dict) else {})
                self._send_json(200 if ok else 400, {"ok": ok, "controls": snap})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/fan":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                mode = payload.get("mode", "cycle") if isinstance(payload, dict) else "cycle"
                ok, res = FAN_CTRL.set_mode(str(mode))
                self._send_json(200 if ok else 500, {"ok": ok, "fan_mode": FAN_CTRL.get_mode(), "detail": res})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/settings":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                saved = save_settings(payload if isinstance(payload, dict) else {})
                self._send_json(200, {"ok": True, "settings": saved})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        self.send_error(404, "Not Found")

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/api/procs":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            sort_by = (qs.get("sort") or ["ram"])[0].lower()
            if sort_by not in ("cpu", "ram", "name"):
                sort_by = "ram"
            grouped = (qs.get("grouped") or ["1"])[0] != "0"
            res_data = get_top_processes(sort_by=sort_by, grouped=grouped, limit=16)
            self._send_json(200, {"ok": True, "sort": sort_by, "grouped": grouped, "summary": res_data["summary"], "procs": res_data["procs"]})
            return
        if path == "/api/lock_stream":
            _ensure_lock_watcher()
            try:
                self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except Exception:
                pass
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Connection", "keep-alive")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            try:
                with _LOCK_COND:
                    last_seq = _LOCK_SEQ
                    cur_locked = _LOCK_STATE
                    cur_reason = _LOCK_REASON
                self.wfile.write(f'data: {{"locked":{str(cur_locked).lower()},"reason":"{cur_reason}"}}\n\n'.encode("utf-8"))
                self.wfile.flush()
                while True:
                    with _LOCK_COND:
                        if _LOCK_SEQ == last_seq:
                            _LOCK_COND.wait(timeout=15.0)
                        if _LOCK_SEQ != last_seq:
                            last_seq = _LOCK_SEQ
                            cur_locked = _LOCK_STATE
                            cur_reason = _LOCK_REASON
                            msg = f'data: {{"locked":{str(cur_locked).lower()},"reason":"{cur_reason}"}}\n\n'
                        else:
                            msg = ": keepalive\n\n"
                    self.wfile.write(msg.encode("utf-8"))
                    self.wfile.flush()
            except Exception:
                pass
            return
        if path == "/api/metrics":
            global _LAST_METRICS_REQ
            _LAST_METRICS_REQ = time.monotonic()
            snap = get_fast_snapshot()
            snap["settings_rev"] = _SETTINGS_REV
            snap["fan_mode"] = FAN_CTRL.get_mode()
            snap["power_plan"] = POWER_CTRL.get_active()
            snap["controls"] = LAPTOP_CTRL.snapshot()
            snap["pc_locked"] = True if _FORCE_POWER_LOCK else self._is_workstation_locked()
            snap["pc_lock_reason"] = _LOCK_REASON
            self._send_json(200, snap)
            return
        if path == "/api/icon":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            sid = (qs.get("id") or [""])[0]
            exe_q = (qs.get("exe") or [""])[0].strip().lower()
            target = ""
            if exe_q:
                target = LAPTOP_CTRL._audio_exe_paths.get(exe_q, "")
            elif sid:
                cfg = load_settings()
                item = next((s for s in cfg.get("shortcuts", []) if str(s.get("id")) == sid), None)
                if item:
                    target = str(item.get("target") or "")
            icon_data = get_shortcut_icon(target) if target else None
            if isinstance(icon_data, str):
                self.send_response(302)
                self.send_header("Location", icon_data)
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                return
            if isinstance(icon_data, bytes):
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("Content-Length", str(len(icon_data)))
                self.end_headers()
                self.wfile.write(icon_data)
                return
            self.send_error(404, "No Icon")
            return
        if path == "/api/audio/sessions":
            self._send_json(200, {
                "ok": True,
                "master": LAPTOP_CTRL.snapshot(),
                "outputs": LAPTOP_CTRL.list_audio_outputs(),
                "sessions": LAPTOP_CTRL.list_audio_sessions(),
            })
            return
        if path == "/api/audio/output":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                did = str(payload.get("id") or "")
                ok = LAPTOP_CTRL.set_audio_output(did)
                self._send_json(200 if ok else 400, {"ok": ok, "outputs": LAPTOP_CTRL.list_audio_outputs()})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/power":
            self._send_json(200, {"power_plan": POWER_CTRL.get_active()})
            return
        if path == "/api/audio/session":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                exe = str(payload.get("exe") or "")
                vol = payload.get("volume") if "volume" in payload and payload.get("volume") is not None else None
                mut = bool(payload.get("muted")) if "muted" in payload and payload.get("muted") is not None else None
                ok = LAPTOP_CTRL.set_audio_session(exe, volume=vol, muted=mut)
                self._send_json(200 if ok else 404, {"ok": ok})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/control":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                ok, snap = LAPTOP_CTRL.dispatch(payload if isinstance(payload, dict) else {})
                self._send_json(200 if ok else 400, {"ok": ok, "controls": snap})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/fan":
            self._send_json(200, {"fan_mode": FAN_CTRL.get_mode()})
            return
        if path == "/api/settings":
            self._send_json(200, load_settings())
            return
        if path == "/api/cam/ws":
            self._handle_cam_ws()
            return
        if path == "/api/cam/status":
            self._send_json(200, CAM_MGR.status())
            return
        if path == "/api/cam/mjpeg":
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            seq = -1
            try:
                while True:
                    jpg, seq = CAM_MGR.wait_frame(seq, timeout=2.0)
                    if not jpg:
                        continue
                    hdr = (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        + f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii")
                    )
                    self.wfile.write(hdr + jpg + b"\r\n")
                    self.wfile.flush()
            except Exception:
                pass
            return
        if path == "/ca.crt":
            ca_path = os.path.join(BASE_DIR, "certs", "ca.crt")
            if os.path.isfile(ca_path):
                with open(ca_path, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "application/x-x509-ca-cert")
                self.send_header("Content-Disposition", 'attachment; filename="VeloHUD-CA.crt"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_error(404, "CA Not Found")
            return
        if path == "/api/osd/test":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            otype = (qs.get("type") or ["fan"])[0]
            oval = (qs.get("value") or ["turbo"])[0]
            ostyle = (qs.get("style") or [""])[0]
            if ostyle:
                OSD.show(otype, oval, style=ostyle)
            else:
                OSD.show(otype, oval)
            self._send_json(200, {"ok": True, "type": otype, "value": oval, "style": ostyle or "current"})
            return
        if path == "/health":
            self._send_json(200, {"ok": True})
            return
        if path in ("/apple-touch-icon.png", "/apple-touch-icon-precomposed.png", "/apple-touch-icon-180x180.png", "/favicon.ico", "/manifest.json"):
            if path == "/manifest.json":
                icon_file = os.path.join(BASE_DIR, "assets", "icons", "manifest.json")
                ctype = "application/manifest+json; charset=utf-8"
            else:
                icon_file = os.path.join(BASE_DIR, "assets", "icons", "apple-touch-icon.png")
                ctype = "image/png"
            if os.path.isfile(icon_file):
                with open(icon_file, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
        if path.startswith("/assets/") or path.startswith("/dash/assets/"):
            rel = path.split("/assets/", 1)[1].replace("..", "").lstrip("/")
            asset_path = os.path.join(BASE_DIR, "assets", rel)
            if os.path.isfile(asset_path):
                low_rel = rel.lower()
                if low_rel.endswith(".css"):
                    ctype = "text/css; charset=utf-8"
                elif low_rel.endswith(".js"):
                    ctype = "application/javascript; charset=utf-8"
                elif low_rel.endswith(".json"):
                    ctype = "application/manifest+json; charset=utf-8" if low_rel.endswith("manifest.json") else "application/json; charset=utf-8"
                elif low_rel.endswith(".png"):
                    ctype = "image/png"
                elif low_rel.endswith((".jpg", ".jpeg")):
                    ctype = "image/jpeg"
                elif low_rel.endswith(".webp"):
                    ctype = "image/webp"
                elif low_rel.endswith(".gif"):
                    ctype = "image/gif"
                elif low_rel.endswith(".ico"):
                    ctype = "image/x-icon"
                else:
                    ctype = "application/octet-stream"
                with open(asset_path, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "public, max-age=86400" if low_rel.startswith(("uploads/", "icons/")) else "no-store")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
        if path in ("/", "/dash", "/dash/", "/index.html", "/settings", "/settings.html", "/cam", "/cam.html", "/cam-view", "/cam-view.html"):
            if path in ("/settings", "/settings.html"):
                fname = os.path.join("pages", "settings.html")
            elif path in ("/cam", "/cam.html"):
                fname = os.path.join("pages", "cam.html")
            elif path in ("/cam-view", "/cam-view.html"):
                fname = os.path.join("pages", "cam-view.html")
            elif path in ("/", "/dash", "/dash/", "/index.html"):
                fname = os.path.join("pages", "index.html")
            else:
                fname = os.path.join("pages", path.lstrip("/"))
            file_path = os.path.join(BASE_DIR, fname)
            if os.path.exists(file_path):
                with open(file_path, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
        self.send_error(404, "Not Found")


class ResilientHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 32

    def handle_error(self, request, client_address) -> None:
        # Silently ignore transient mobile WiFi disconnects / broken pipes
        pass


if __name__ == "__main__":
    # Single-instance mutex so duplicate server.py processes can never pile up
    _k32_mtx = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32_mtx.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    _k32_mtx.CreateMutexW.restype = ctypes.c_void_p
    _k32_mtx.CloseHandle.argtypes = [ctypes.c_void_p]
    _instance_mutex = _k32_mtx.CreateMutexW(None, 0, "Local\\MSIDashTelemetryServer")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        sys.exit(0)
    try:
        # ABOVE_NORMAL_PRIORITY_CLASS (0x8000): prevents heavy games from starving this tiny <0.5% CPU server
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k32.SetPriorityClass(k32.GetCurrentProcess(), 0x00008000)
    except Exception:
        pass
    server = ResilientHTTPServer((HOST, PORT), DashboardHandler)
    print(f"VeloHUD Server listening on http://{HOST}:{PORT}")
    try:
        # Sync persisted OSD style to osd_host.exe & launch native System Tray icon
        def _sync_osd_style():
            time.sleep(0.8)
            OSD.set_style(str(load_settings().get("osd_style", "capsule")))
            tray_exe = os.path.join(BASE_DIR, "osd", "tray_host.exe")
            if os.path.isfile(tray_exe):
                try:
                    subprocess.Popen(
                        [tray_exe],
                        cwd=os.path.join(BASE_DIR, "osd"),
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                    )
                except Exception:
                    pass
        threading.Thread(target=_sync_osd_style, daemon=True).start()
    except Exception:
        pass

    https_server = None
    certs_dir = os.path.join(BASE_DIR, "certs")
    cert_file = os.path.join(certs_dir, "cert.pem")
    key_file = os.path.join(certs_dir, "key.pem")
    ca_crt = os.path.join(certs_dir, "ca.crt")
    ca_key = os.path.join(certs_dir, "ca.key")
    cert_ip_file = os.path.join(certs_dir, "cert_ip.txt")

    def _find_openssl() -> str | None:
        found = shutil.which("openssl")
        if found:
            return found
        for candidate in (
            r"C:\Program Files\Git\usr\bin\openssl.exe",
            r"C:\Program Files (x86)\Git\usr\bin\openssl.exe",
            r"C:\xampp\apache\bin\openssl.exe",
        ):
            if os.path.isfile(candidate):
                return candidate
        return None

    # Bootstrap Local CA on fresh installs and re-sign server cert when LAN IP changes
    try:
        os.makedirs(certs_dir, exist_ok=True)
        openssl_bin = _find_openssl()
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if openssl_bin and (not os.path.isfile(ca_crt) or not os.path.isfile(ca_key)):
            ca_cfg = os.path.join(certs_dir, "ca.cnf")
            with open(ca_cfg, "w", encoding="utf-8") as f:
                f.write(
                    "[req]\n"
                    "distinguished_name=dn\n"
                    "x509_extensions=v3_ca\n"
                    "prompt=no\n"
                    "[dn]\n"
                    "CN=VeloHUD Local CA\n"
                    "[v3_ca]\n"
                    "basicConstraints=critical,CA:TRUE\n"
                    "keyUsage=critical,keyCertSign,cRLSign\n"
                    "subjectKeyIdentifier=hash\n"
                )
            subprocess.check_call(
                [openssl_bin, "req", "-x509", "-new", "-newkey", "rsa:2048", "-nodes",
                 "-keyout", ca_key, "-out", ca_crt, "-days", "3650", "-sha256", "-config", ca_cfg],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, timeout=15,
            )
            try:
                os.remove(ca_cfg)
            except OSError:
                pass

        cur_ip = COLLECTOR._local_ip()
        saved_ip = ""
        if os.path.isfile(cert_ip_file):
            with open(cert_ip_file, "r", encoding="utf-8") as f:
                saved_ip = f.read().strip()
        need_regen = (
            cur_ip not in ("", "127.0.0.1")
            and os.path.isfile(ca_crt)
            and os.path.isfile(ca_key)
            and ((not os.path.isfile(cert_file)) or (saved_ip and saved_ip != cur_ip))
        )
        if need_regen and openssl_bin:
            csr_file = os.path.join(certs_dir, "server.csr")
            ext_file = os.path.join(certs_dir, "san.ext")
            req_cfg = os.path.join(certs_dir, "req.cnf")
            with open(req_cfg, "w", encoding="utf-8") as f:
                f.write(f"[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN={cur_ip}\n")
            with open(ext_file, "w", encoding="utf-8") as f:
                f.write(
                    "basicConstraints=CA:FALSE\n"
                    "keyUsage=digitalSignature,keyEncipherment\n"
                    "extendedKeyUsage=serverAuth\n"
                    f"subjectAltName=IP:{cur_ip},IP:127.0.0.1,DNS:localhost\n"
                )
            subprocess.check_call(
                [openssl_bin, "req", "-new", "-newkey", "rsa:2048", "-nodes",
                 "-keyout", key_file, "-out", csr_file, "-config", req_cfg],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, timeout=10,
            )
            subprocess.check_call(
                [openssl_bin, "x509", "-req", "-in", csr_file, "-CA", ca_crt, "-CAkey", ca_key,
                 "-CAcreateserial", "-out", cert_file, "-days", "800", "-sha256", "-extfile", ext_file],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, timeout=10,
            )
            for tmp in (csr_file, ext_file, req_cfg):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            with open(cert_ip_file, "w", encoding="utf-8") as f:
                f.write(cur_ip)
        elif cur_ip not in ("", "127.0.0.1") and os.path.isfile(cert_file) and not os.path.isfile(cert_ip_file):
            with open(cert_ip_file, "w", encoding="utf-8") as f:
                f.write(cur_ip)
    except Exception:
        pass

    if os.path.isfile(cert_file) and os.path.isfile(key_file):
        try:
            https_server = ResilientHTTPServer((HOST, HTTPS_PORT), DashboardHandler)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(certfile=cert_file, keyfile=key_file)
            https_server.socket = ctx.wrap_socket(https_server.socket, server_side=True)
            threading.Thread(target=https_server.serve_forever, daemon=True).start()
            print(f"VeloHUD HTTPS Server listening on https://{HOST}:{HTTPS_PORT}")
        except Exception as exc:
            print(f"HTTPS disabled: {exc}")
            https_server = None

    def _auto_reload_watcher() -> None:
        script_path = os.path.abspath(__file__)
        try:
            last_mtime = os.path.getmtime(script_path)
        except Exception:
            return
        while True:
            time.sleep(2.0)
            try:
                cur_mtime = os.path.getmtime(script_path)
                if cur_mtime != last_mtime:
                    time.sleep(0.3)
                    server.server_close()
                    if https_server is not None:
                        https_server.server_close()
                    if _instance_mutex:
                        _k32_mtx.CloseHandle(_instance_mutex)
                    os.execv(sys.executable, [sys.executable, script_path])
            except Exception:
                pass

    threading.Thread(target=_auto_reload_watcher, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if https_server is not None:
            https_server.server_close()
