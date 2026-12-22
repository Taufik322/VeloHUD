"""Live Windows process manager and safe remote task termination."""

import os
import subprocess
import threading
import time

import psutil

from app.shortcuts import _list_visible_windows

_PROTECTED_PROCS = {
    "system", "system idle process", "idle", "registry", "memory compression",
    "smss.exe", "csrss.exe", "wininit.exe", "services.exe", "lsass.exe",
    "winlogon.exe", "dwm.exe", "svchost.exe", "fontdrvhost.exe",
}
_PROC_CACHE_LOCK = threading.Lock()
_PROC_LAST_TS: float = 0.0
_PROC_LAST_LIST: list[dict] = []


def get_top_processes(sort_by: str = "ram", grouped: bool = True, limit: int = 16) -> dict:
    """Return top apps/processes with window titles, thread counts, RAM%, CPU%, and summary."""
    global _PROC_LAST_TS, _PROC_LAST_LIST
    now = time.monotonic()
    with _PROC_CACHE_LOCK:
        if (now - _PROC_LAST_TS) >= 2.0 or not _PROC_LAST_LIST:
            ncpu = max(1, psutil.cpu_count(logical=True) or 1)
            my_pid = os.getpid()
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
    """Terminate a process by PID or app group by exe name (blocks critical processes)."""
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
