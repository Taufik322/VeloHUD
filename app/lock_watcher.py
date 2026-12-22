"""Instant Windows session lock, sleep, and shutdown/restart watcher for SSE clients."""

import ctypes
import os
import threading
import time

_LOCK_COND = threading.Condition()
_LOCK_STATE = False
_LOCK_REASON = "active"  # active | locked | sleep | shutdown
_FORCE_POWER_LOCK = False
_LOCK_SEQ = 0
_LOCK_WATCHER_STARTED = False
_PWR_WNDPROC_REF = None


def is_workstation_locked() -> bool:
    """Query WTSSessionInfoEx (25) to detect Windows lock screen instantaneously."""
    try:
        k32 = ctypes.windll.kernel32
        wts = ctypes.windll.wtsapi32
        sid = k32.WTSGetActiveConsoleSessionId()
        if sid == 0xFFFFFFFF:
            sid = -1
        p = ctypes.c_void_p()
        n = ctypes.c_uint32(0)
        ok = wts.WTSQuerySessionInformationW(0, sid, 25, ctypes.byref(p), ctypes.byref(n))
        if not ok or not p.value:
            return False
        try:
            if n.value >= 20:
                vals = (ctypes.c_uint32 * 5).from_address(p.value)
                if vals[0] == 1:
                    # 64-bit struct has 4-byte padding after Level before Data
                    flags_idx = 4 if ctypes.sizeof(ctypes.c_void_p) == 8 else 3
                    return vals[flags_idx] == 0
            return False
        finally:
            wts.WTSFreeMemory(p)
    except Exception:
        return False


def notify_lock_state(locked: bool, reason: str, force_power: bool | None = None) -> None:
    global _LOCK_STATE, _LOCK_REASON, _FORCE_POWER_LOCK, _LOCK_SEQ
    with _LOCK_COND:
        if force_power is not None:
            _FORCE_POWER_LOCK = force_power
        if locked != _LOCK_STATE or reason != _LOCK_REASON:
            _LOCK_STATE = locked
            _LOCK_REASON = reason
            _LOCK_SEQ += 1
            _LOCK_COND.notify_all()


def get_lock_snapshot() -> tuple[int, bool, str]:
    with _LOCK_COND:
        return _LOCK_SEQ, _LOCK_STATE, _LOCK_REASON


def wait_lock_change(last_seq: int, timeout: float = 15.0) -> tuple[int, bool, str, bool]:
    with _LOCK_COND:
        if _LOCK_SEQ == last_seq:
            _LOCK_COND.wait(timeout=timeout)
        changed = _LOCK_SEQ != last_seq
        return _LOCK_SEQ, _LOCK_STATE, _LOCK_REASON, changed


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
                if msg == 0x0218:  # WM_POWERBROADCAST
                    if wp == 0x0004:  # PBT_APMSUSPEND
                        notify_lock_state(True, "sleep", force_power=True)
                    elif wp in (0x0007, 0x0012):  # Resume
                        locked_now = is_workstation_locked()
                        notify_lock_state(locked_now, "locked" if locked_now else "active", force_power=False)
                elif msg == 0x0011:  # WM_QUERYENDSESSION
                    notify_lock_state(True, "shutdown", force_power=True)
                    return 1
                elif msg == 0x0016:  # WM_ENDSESSION
                    if wp:
                        notify_lock_state(True, "shutdown", force_power=True)
                    else:
                        locked_now = is_workstation_locked()
                        notify_lock_state(locked_now, "locked" if locked_now else "active", force_power=False)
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
            # Top-level hidden window required for WM_POWERBROADCAST & WM_ENDSESSION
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


def ensure_lock_watcher() -> None:
    global _LOCK_WATCHER_STARTED, _LOCK_STATE, _LOCK_REASON
    with _LOCK_COND:
        if _LOCK_WATCHER_STARTED:
            return
        _LOCK_WATCHER_STARTED = True
        _LOCK_STATE = is_workstation_locked()
        _LOCK_REASON = "locked" if _LOCK_STATE else "active"

    _start_power_event_listener()

    def _watch() -> None:
        while True:
            if not _FORCE_POWER_LOCK:
                cur = is_workstation_locked()
                notify_lock_state(cur, "locked" if cur else "active")
            time.sleep(0.06)

    threading.Thread(target=_watch, daemon=True, name="LockWatcher").start()
