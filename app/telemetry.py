"""Live hardware telemetry collector (MAHMSharedMemory, RTSS FPS, GPU Engine, ICMP ping, psutil)."""

import csv
import ctypes
import math
import mmap
import os
import re
import socket
import struct
import subprocess
import threading
import time

import psutil

from app.state import get_local_ip, is_metrics_active

FLT_SENTINEL = 1e30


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
        val, _mn, _mx, _flags, _gpu_idx, _src_id = struct.unpack(
            "<3f3I", buf[off + 1300 : off + 1324]
        )
        if not _valid(val):
            continue
        val_r = round(val, 2)
        low = name.lower()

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
        threading.Thread(target=self._run, daemon=True).start()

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
            if mm0[:4] != b"SSTR":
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
                _flags, t0, t1, frames, ft_us = struct.unpack_from("<5I", mm, off + 264)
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


class PingWatcher:
    """Lightweight non-blocking background native Win32 ICMP latency monitor."""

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
            time.sleep(3.0 if is_metrics_active(15.0) else 15.0)

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._data)


class TelemetryCollector:
    """Thread-safe collector combining MAHMSharedMemory and psutil."""

    def __init__(self, gpu_watcher: TaskMgrGpuWatcher, ping_watcher: PingWatcher, fan_ctrl, power_ctrl) -> None:
        self._lock = threading.Lock()
        self._gpu_watcher = gpu_watcher
        self._ping_watcher = ping_watcher
        self._fan_ctrl = fan_ctrl
        self._power_ctrl = power_ctrl
        self._last_time = time.monotonic()
        self._last_net = psutil.net_io_counters()
        self._last_disk = psutil.disk_io_counters()
        self._last_perdisk = psutil.disk_io_counters(perdisk=True)
        self._cached_disks: list[dict] = []
        self._cached_disks_ts: float = 0.0
        psutil.cpu_percent(interval=None, percpu=True)

    @staticmethod
    def _local_ip() -> str:
        return get_local_ip()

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
        tm_gpu = self._gpu_watcher.get_max_usage()
        gpus_list = mahm.get("gpus", [])
        if tm_gpu is not None and gpus_list:
            gpus_list[0]["usage"] = round(tm_gpu, 1)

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
                    disks.append({
                        "mount": part.mountpoint.rstrip("\\"),
                        "total_gb": round(usage.total / (1024**3), 1),
                        "used_gb": round(usage.used / (1024**3), 1),
                        "free_gb": round(usage.free / (1024**3), 1),
                        "percent": round(usage.percent, 1),
                    })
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
            "ping": self._ping_watcher.snapshot(),
            "fan_mode": self._fan_ctrl.get_mode(),
            "power_plan": self._power_ctrl.get_active(),
            "battery": battery_info,
        }
