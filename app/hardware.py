"""Windows hardware & system controllers (Power Plan, GPU/CPU Fans, CoreAudio, DDC/CI, Night Light, Media)."""

import ctypes
import os
import re
import struct
import subprocess
import threading
import time
import uuid
import winreg

import psutil

from app.lock_watcher import notify_lock_state
from app.state import BASE_DIR, OSD, is_metrics_active


class PowerPlanController:
    """Portable Windows Power Plan auto-detector & switcher (powrprof.dll, zero popup window)."""

    FALLBACK_PLANS = {
        "minimal":  "a1841308-3541-4fab-bc81-f71556f20b4a",
        "balanced": "381b4222-f694-41f0-9685-ff5bb260df2e",
        "ultimate": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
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
        new_key = self._guid_to_key.get(guid, "balanced")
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
        with self._lock:
            key = (plan or "").strip().lower()
            if key not in self._plans:
                return False, f"Invalid plan: {plan}"
            guid = self._plans[key]
            self._active = key
            self._last_sync = time.time()
            OSD.show("power", key)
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
    """Fan controller supporting ASUS ATKACPI, NVIDIA NVML/NVAPI, LHM CPU/Case PWM, and Afterburner profiles."""

    IOCTL = 0x0022240C
    DEVID_FAN_BOOST = 0x00110018
    MODES = {"balanced": 0, "turbo": 1, "silent": 2}
    CYCLE = ["balanced", "turbo", "silent"]
    NVAPI_MODES = {
        "silent": (0, 0),
        "balanced": (1, 55),
        "turbo": (1, 85),
    }
    AB_PROFILES = {"silent": "-Profile1", "balanced": "-Profile2", "turbo": "-Profile3"}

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

    @classmethod
    def _set_nvml_fan(cls, target: str) -> tuple[bool, str]:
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
                rc = (
                    nvml.nvmlDeviceSetDefaultFanSpeed_v2(dev, i)
                    if ctrl_mode == 0
                    else nvml.nvmlDeviceSetFanSpeed_v2(dev, i, int(level))
                )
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
            ok_nvml, msg_nvml = self._set_nvml_fan(target)
            ok_cpu, msg_cpu = self._set_cpu_fan_lhm(target)
            if ok_nvml or ok_cpu:
                parts = []
                if ok_nvml:
                    parts.append(msg_nvml)
                if ok_cpu:
                    parts.append(f"CPU/MB: {msg_cpu}")
                return True, " + ".join(parts)
            ok_nv, msg_nv = self._set_nvapi_fan(target)
            if ok_nv:
                return True, msg_nv
            ok_ab, msg_ab = self._set_afterburner_profile(target)
            if ok_ab:
                return True, msg_ab
            return False, f"{msg_nvml} | {msg_cpu} | {msg_nv}"


class LaptopControlController:
    """Native Windows Volume (CoreAudio COM), Brightness (LCD IOCTL + Desktop DDC/CI), KBD Backlight, Media & System Actions."""

    class _PHYSICAL_MONITOR(ctypes.Structure):
        _fields_ = [
            ("hPhysicalMonitor", ctypes.c_void_p),
            ("szPhysicalMonitorDescription", ctypes.c_wchar * 128),
        ]

    _NL_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\CloudStore\Store\DefaultAccount\Current\default$windows.data.bluelightreduction.bluelightreductionstate\windows.data.bluelightreduction.bluelightreductionstate"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._volume = 50
        self._muted = False
        self._mic_muted = False
        self._night_light = False
        self._virt_spk_present = False
        self._virt_spk_active = False
        self._prev_hw_output_id = ""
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

    @classmethod
    def _read_night_light(cls) -> bool | None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cls._NL_REG_PATH, 0, winreg.KEY_READ) as k:
                data, _ = winreg.QueryValueEx(k, "Data")
            if isinstance(data, (bytes, bytearray)) and len(data) >= 25:
                return data[23] == 0x10 and data[24] == 0x00
            return False
        except Exception:
            return None

    def set_night_light(self, val) -> tuple[bool, dict]:
        try:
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
            "internal": "/internal", "pc": "/internal",
            "clone": "/clone", "duplicate": "/clone",
            "extend": "/extend",
            "external": "/external", "second": "/external",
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
                if not is_act and "steam streaming" in low_full:
                    continue
                is_velohud = any(k in low_full for k in ("velohud", "vb-audio", "cable input"))
                if is_velohud:
                    short_name = "VeloHUD Speaker"
                    kind = "phone"
                else:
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
                    "is_virtual": is_velohud,
                })
        except Exception:
            pass
        out.sort(key=lambda x: (0 if x["active"] else 1, x["name"].lower()))
        return out

    @staticmethod
    def get_default_audio_output_id() -> str:
        for d in LaptopControlController.list_audio_outputs():
            if d.get("active"):
                return str(d.get("id") or "")
        return ""

    @staticmethod
    def find_virtual_speaker_id() -> str:
        for d in LaptopControlController.list_audio_outputs():
            if d.get("is_virtual"):
                return str(d.get("id") or "")
        return ""

    @staticmethod
    def find_fallback_hardware_speaker_id() -> str:
        for d in LaptopControlController.list_audio_outputs():
            if not d.get("is_virtual") and d.get("id"):
                return str(d.get("id") or "")
        return ""

    def refresh_virtual_speaker_state(self) -> tuple[bool, bool]:
        outs = self.list_audio_outputs()
        present = False
        active = False
        for d in outs:
            if d.get("is_virtual"):
                present = True
                if d.get("active"):
                    active = True
        with self._lock:
            self._virt_spk_present = present
            self._virt_spk_active = active
        return present, active

    @staticmethod
    def rename_virtual_speaker(new_name: str = "VeloHUD Speaker") -> tuple[bool, str]:
        """Rename the VB-CABLE playback endpoint via official Windows CoreAudio IPropertyStore (requires Admin)."""
        class _GUID(ctypes.Structure):
            _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]
            @classmethod
            def from_str(cls, s: str):
                u = uuid.UUID(s)
                return cls(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
        class _PKEY(ctypes.Structure):
            _fields_ = [("fmtid", _GUID), ("pid", ctypes.c_uint32)]
        class _PVAR(ctypes.Structure):
            _fields_ = [("vt", ctypes.c_uint16), ("r1", ctypes.c_uint16), ("r2", ctypes.c_uint16), ("r3", ctypes.c_uint16), ("val", ctypes.c_wchar_p), ("pad", ctypes.c_void_p)]
        def vt(ptr, idx: int):
            return ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))[idx]
        try:
            ole32 = ctypes.windll.ole32
            ole32.CoInitialize(None)
            clsid = _GUID.from_str("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
            iid_enum = _GUID.from_str("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
            ep = ctypes.c_void_p()
            if ole32.CoCreateInstance(ctypes.byref(clsid), None, 23, ctypes.byref(iid_enum), ctypes.byref(ep)) != 0:
                return False, "IMMDeviceEnumerator init failed"
            coll = ctypes.c_void_p()
            if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(vt(ep, 3))(ep, 0, 1, ctypes.byref(coll)) != 0:
                return False, "EnumAudioEndpoints failed"
            cnt = ctypes.c_uint32(0)
            ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32))(vt(coll, 3))(coll, ctypes.byref(cnt))
            Item = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(vt(coll, 4))
            pk_fn = _PKEY(_GUID.from_str("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 14)
            pk_desc = _PKEY(_GUID.from_str("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 2)
            for i in range(cnt.value):
                d = ctypes.c_void_p()
                if Item(coll, i, ctypes.byref(d)) != 0 or not d.value:
                    continue
                ps = ctypes.c_void_p()
                # STGM_READWRITE = 2
                hr = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(vt(d, 4))(d, 2, ctypes.byref(ps))
                if hr != 0 or not ps.value:
                    continue
                pv = _PVAR()
                if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_PKEY), ctypes.POINTER(_PVAR))(vt(ps, 5))(ps, ctypes.byref(pk_fn), ctypes.byref(pv)) == 0 and pv.vt == 31 and pv.val:
                    low = pv.val.lower()
                    if any(k in low for k in ("vb-audio", "cable input", "velohud")):
                        nv = _PVAR(31, 0, 0, 0, new_name, None)
                        hr2 = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_PKEY), ctypes.POINTER(_PVAR))(vt(ps, 6))(ps, ctypes.byref(pk_desc), ctypes.byref(nv))
                        ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vt(ps, 7))(ps)
                        if hr2 == 0:
                            # Also hide/disable the unused VB-CABLE Recording/Input endpoint ("CABLE Output")
                            try:
                                cap_coll = ctypes.c_void_p()
                                if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(vt(ep, 3))(ep, 1, 1, ctypes.byref(cap_coll)) == 0 and cap_coll.value:
                                    c_cnt = ctypes.c_uint32(0)
                                    ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32))(vt(cap_coll, 3))(cap_coll, ctypes.byref(c_cnt))
                                    c_item = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(vt(cap_coll, 4))
                                    pc = ctypes.c_void_p()
                                    if ole32.CoCreateInstance(ctypes.byref(_GUID.from_str("{870af99c-171d-4f9e-af0d-e63df40c2bc9}")), None, 23, ctypes.byref(_GUID.from_str("{f8679f50-850a-41cf-9c72-430f290290c8}")), ctypes.byref(pc)) == 0 and pc.value:
                                        SetVis = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int)(vt(pc, 14))
                                        for j in range(c_cnt.value):
                                            cd = ctypes.c_void_p()
                                            if c_item(cap_coll, j, ctypes.byref(cd)) != 0 or not cd.value:
                                                continue
                                            cid = ctypes.c_wchar_p()
                                            cps = ctypes.c_void_p()
                                            cpv = _PVAR()
                                            if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p))(vt(cd, 5))(cd, ctypes.byref(cid)) == 0 and cid.value and ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(vt(cd, 4))(cd, 0, ctypes.byref(cps)) == 0 and cps.value and ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_PKEY), ctypes.POINTER(_PVAR))(vt(cps, 5))(cps, ctypes.byref(pk_fn), ctypes.byref(cpv)) == 0 and cpv.vt == 31 and cpv.val:
                                                if "vb-audio" in cpv.val.lower() or "cable output" in cpv.val.lower():
                                                    SetVis(pc, cid.value, 0)
                            except Exception:
                                pass
                            return True, f"Renamed '{pv.val}' -> '{new_name}'"
                        return False, f"SetValue failed (hr={hex(hr2 & 0xFFFFFFFF)})"
            return False, "VB-CABLE render endpoint not found"
        except Exception as exc:
            return False, str(exc)

    @staticmethod
    def set_audio_output(device_id: str, emit_osd: bool = True) -> bool:
        if not device_id:
            return False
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
            if ok and emit_osd:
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
            self.refresh_virtual_speaker_state()
            if time.time() >= self._bright_lock_until:
                br = self._read_brightness()
                if br is not None:
                    with self._lock:
                        self._brightness = br
            time.sleep(1.2 if is_metrics_active(12.0) else 8.0)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "volume": self._volume,
                "muted": self._muted,
                "mic_muted": self._mic_muted,
                "night_light": self._night_light,
                "virtual_speaker_present": self._virt_spk_present,
                "virtual_speaker_active": self._virt_spk_active,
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
        ok_native = False
        if midx < 0:
            try:
                k32 = AsusFanController._k32()
                h = k32.CreateFileW(r"\\.\LCD", 0xC0000000, 3, None, 3, 0, None)
                if not AsusFanController._is_bad_handle(h):
                    try:
                        inp = struct.pack("<BBB", 3, lvl, lvl)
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
                u32.SendNotifyMessageW(hwnd, 0x0112, 0xF170, 2)
            else:
                ctypes.windll.kernel32.SetThreadExecutionState(0x00000003)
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
                inps[0].type = 1; inps[0].u.ki.wVk = 0x10; inps[0].u.ki.dwFlags = 0
                inps[1].type = 1; inps[1].u.ki.wVk = 0x10; inps[1].u.ki.dwFlags = 2
                inps[2].type = 0; inps[2].u.mi.dx = 1; inps[2].u.mi.dy = 0; inps[2].u.mi.dwFlags = 0x0001
                inps[3].type = 0; inps[3].u.mi.dx = -1; inps[3].u.mi.dy = 0; inps[3].u.mi.dwFlags = 0x0001
                u32.SendInput(4, ctypes.byref(inps), ctypes.sizeof(_INPUT))
            return True, self.snapshot()
        if act == "sleep":
            OSD.show("sys", "sleep")
            notify_lock_state(True, "sleep", force_power=True)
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

    def set_virtual_speaker(self, enabled: bool) -> tuple[bool, dict]:
        virt_id = self.find_virtual_speaker_id()
        if not virt_id:
            return False, self.snapshot()
        cur_id = self.get_default_audio_output_id()
        if enabled:
            if cur_id and cur_id != virt_id:
                with self._lock:
                    self._prev_hw_output_id = cur_id
                self.set_audio_output(virt_id, emit_osd=True)
        else:
            if cur_id == virt_id:
                with self._lock:
                    prev_id = self._prev_hw_output_id
                    self._prev_hw_output_id = ""
                target_id = prev_id or self.find_fallback_hardware_speaker_id()
                if target_id and target_id != virt_id:
                    self.set_audio_output(target_id, emit_osd=True)
        self.refresh_virtual_speaker_state()
        return True, self.snapshot()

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
        if ctype == "virtual_speaker":
            return self.set_virtual_speaker(bool(payload.get("value")))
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
