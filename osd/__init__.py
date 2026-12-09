"""Ultra-low-latency UDP controller for the native 144Hz GPU-accelerated WPF OSD (osd_host.exe)."""

from __future__ import annotations

import os
import socket
import subprocess
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OSD_EXE = os.path.join(BASE_DIR, "osd_host.exe")
UDP_ADDR = ("127.0.0.1", 8789)


class NativeOSD:
    """Zero-latency client for the native DirectX/WPF OSD daemon."""

    def __init__(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._ensure_running()

    def _ensure_running(self) -> None:
        if not os.path.isfile(OSD_EXE):
            return
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return
            try:
                self._proc = subprocess.Popen(
                    [OSD_EXE],
                    cwd=BASE_DIR,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                )
            except Exception:
                self._proc = None

    def set_style(self, style: str) -> None:
        st = str(style or "capsule").strip().lower()
        try:
            self._sock.sendto(f"style:{st}".encode("utf-8"), UDP_ADDR)
        except Exception:
            pass

    def show(self, category: str, value: str | int, style: str | None = None) -> None:
        """Trigger OSD in <0.1ms via localhost UDP."""
        cat = str(category).strip().lower()
        val = str(value).strip().lower()
        msg_str = f"{cat}:{val}:{style.strip().lower()}" if style else f"{cat}:{val}"
        try:
            self._sock.sendto(msg_str.encode("utf-8"), UDP_ADDR)
        except Exception:
            pass
        if self._proc is None or self._proc.poll() is not None:
            threading.Thread(target=self._ensure_running, daemon=True).start()


OSD = NativeOSD()
