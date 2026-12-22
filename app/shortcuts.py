"""Windows shortcut launcher, icon extractor, and foreground window helper."""

import base64
import ctypes
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import winreg

import psutil

from app.state import BASE_DIR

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
            if err_out is not None:
                err_out.append("GetShellWindow=0")
            return None
        pid = ctypes.c_uint32(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            if err_out is not None:
                err_out.append("ShellPID=0")
            return None
        h_proc = k32.OpenProcess(0x0400, 0, pid.value)
        if not h_proc:
            if err_out is not None:
                err_out.append(f"OpenProcess err={ctypes.get_last_error()}")
            return None
        h_tok = ctypes.c_void_p()
        h_dup = ctypes.c_void_p()
        try:
            if not adv.OpenProcessToken(h_proc, 0x0002, ctypes.byref(h_tok)):
                if err_out is not None:
                    err_out.append(f"OpenProcessToken err={ctypes.get_last_error()}")
                return None
            if not adv.DuplicateTokenEx(h_tok, 0x018B, None, 2, 1, ctypes.byref(h_dup)):
                if err_out is not None:
                    err_out.append(f"DuplicateTokenEx err={ctypes.get_last_error()}")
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
                if err_out is not None:
                    err_out.append("PS ran but no PNG produced")
            else:
                if err_out is not None:
                    err_out.append(f"CreateProcessWithTokenW err={ctypes.get_last_error()}")
        finally:
            if h_dup.value:
                k32.CloseHandle(h_dup)
            if h_tok.value:
                k32.CloseHandle(h_tok)
            k32.CloseHandle(h_proc)
    except Exception as exc:
        if err_out is not None:
            err_out.append(str(exc))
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
        for hwnd, title, _pid in wins:
            if hwnd not in before_hwnds:
                _force_foreground(hwnd)
                return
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
