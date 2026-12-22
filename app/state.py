"""Shared runtime paths, ports, OSD bridge, and demand-adaptive activity timer."""

import os
import socket
import sys
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

try:
    from osd import OSD
except Exception:
    class _DummyOSD:
        def show(self, *_args, **_kwargs) -> None:
            pass

        def set_style(self, *_args, **_kwargs) -> None:
            pass

    OSD = _DummyOSD()

HOST = "0.0.0.0"
PORT = 8780
HTTPS_PORT = 8781
HTTPS_ACTIVE = False

_LAST_METRICS_REQ: float = time.monotonic()


def touch_metrics_req() -> None:
    global _LAST_METRICS_REQ
    _LAST_METRICS_REQ = time.monotonic()


def is_metrics_active(window_sec: float = 10.0) -> bool:
    return (time.monotonic() - _LAST_METRICS_REQ) < window_sec


def get_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
