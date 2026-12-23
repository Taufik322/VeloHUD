"""VeloHUD Local HTTP/HTTPS Server — slim router & lifecycle orchestrator."""

import base64
import ctypes
import hashlib
import json
import os
import queue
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
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Ensure project root is on sys.path when invoked as `python app/server.py`
_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from app import state as app_state
from app.hardware import AsusFanController, LaptopControlController, PowerPlanController
from app.lock_watcher import (
    ensure_lock_watcher,
    get_lock_snapshot,
    is_workstation_locked,
    wait_lock_change,
)
from app.processes import get_top_processes, kill_process_target
from app.settings_store import get_settings_rev, load_settings, save_settings
from app.shortcuts import (
    _ICON_CACHE,
    _ICON_LOCK,
    _extract_icon_as_desktop_user,
    _focus_after_launch,
    _launch_as_desktop_user,
    _list_visible_windows,
    get_shortcut_icon,
)
from app.state import (
    BASE_DIR,
    HOST,
    HTTPS_PORT,
    OSD,
    PORT,
    get_local_ip,
    is_metrics_active,
    touch_metrics_req,
)
from app.audio_stream import AUDIO_STREAM
from app.media_session import MEDIA_MGR
from app.telemetry import PingWatcher, TaskMgrGpuWatcher, TelemetryCollector
from app.webcam import CAM_MGR

GPU_WATCHER = TaskMgrGpuWatcher()
PING_WATCHER = PingWatcher()
FAN_CTRL = AsusFanController()
POWER_CTRL = PowerPlanController()
LAPTOP_CTRL = LaptopControlController()
COLLECTOR = TelemetryCollector(GPU_WATCHER, PING_WATCHER, FAN_CTRL, POWER_CTRL)

_SNAP_LOCK = threading.Lock()
_CACHED_SNAP: dict = {}


def _snapshot_worker() -> None:
    """Demand-adaptive background telemetry sampler: 0.75s when active, 3.0s when idle."""
    global _CACHED_SNAP
    while True:
        try:
            snap = COLLECTOR.snapshot()
            with _SNAP_LOCK:
                _CACHED_SNAP = snap
        except Exception:
            pass
        time.sleep(0.75 if is_metrics_active(10.0) else 3.0)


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


class DashboardHandler(BaseHTTPRequestHandler):
    """HTTP/HTTPS request handler for telemetry, controls, shortcuts, webcam, and static views."""

    def setup(self) -> None:
        try:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        super().setup()

    def _handle_cam_ws(self) -> None:
        """Zero-dependency RFC 6455 binary WebSocket receiver for low-latency webcam frames."""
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

                if opcode == 0x8:
                    break
                if opcode == 0x9:
                    self.wfile.write(bytes([0x8A, len(payload)]) + payload)
                    self.wfile.flush()
                    continue
                if opcode == 0x2 and payload:
                    CAM_MGR.push_frame(payload)
                elif opcode == 0x1 and payload == b"stop":
                    CAM_MGR.stop_stream()
        except Exception:
            pass

    @staticmethod
    def _ws_frame(opcode: int, payload: bytes) -> bytes:
        b0 = 0x80 | (opcode & 0x0F)
        n = len(payload)
        if n < 126:
            return bytes([b0, n]) + payload
        if n < 65536:
            return struct.pack("!BBH", b0, 126, n) + payload
        return struct.pack("!BBQ", b0, 127, n) + payload

    def _handle_audio_ws(self) -> None:
        """RFC 6455 binary WebSocket streaming live Windows WASAPI Loopback PCM to phone."""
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

        q, meta = AUDIO_STREAM.subscribe()
        try:
            self.wfile.write(self._ws_frame(0x1, json.dumps(meta).encode("utf-8")))
            self.wfile.flush()
            if q is None:
                self.wfile.write(self._ws_frame(0x8, b""))
                self.wfile.flush()
                return
            while True:
                # Detect client close / WS close frame immediately so zombie clients never pile up
                try:
                    import select as _sel
                    rlist, _, _ = _sel.select([self.connection], [], [], 0)
                    if rlist:
                        peek = self.connection.recv(64)
                        if not peek or (peek[0] & 0x0F) == 0x8:
                            break
                except Exception:
                    break
                try:
                    chunk = q.get(timeout=1.0)
                    self.wfile.write(self._ws_frame(0x2, chunk))
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(self._ws_frame(0x1, b'{"ping":1}'))
                    self.wfile.flush()
        except Exception:
            pass
        finally:
            AUDIO_STREAM.unsubscribe(q)

    def log_message(self, format: str, *args) -> None:
        return

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in ("/api/procs/kill", "/api/launch", "/api/control", "/api/fan", "/api/power") and is_workstation_locked():
            self._send_json(423, {"ok": False, "locked": True, "error": "PC is locked"})
            return

        if path == "/api/procs/kill":
            try:
                payload = self._read_json_body()
                ok, detail = kill_process_target(pid=payload.get("pid"), name=payload.get("name"))
                res_data = get_top_processes(
                    sort_by=str(payload.get("sort", "ram")),
                    grouped=bool(payload.get("grouped", True)),
                    limit=16,
                )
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
                payload = self._read_json_body()
                sid = re.sub(r"[^a-zA-Z0-9_-]", "", str(payload.get("id", "sc"))) or "sc"
                target = str(payload.get("target", "")).strip()
                if not target:
                    self._send_json(400, {"ok": False, "error": "Target is empty"})
                    return
                with _ICON_LOCK:
                    _ICON_CACHE.pop(target, None)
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
                CAM_MGR.push_frame(self.rfile.read(length))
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
                payload = self._read_json_body()
                st = CAM_MGR.set_config(
                    vcam_enabled=payload.get("vcam_enabled"),
                    mirror=payload.get("mirror"),
                )
                self._send_json(200, {"ok": True, "cam": st})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return

        if path == "/api/upload_bg":
            try:
                payload = self._read_json_body()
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
                payload = self._read_json_body()
                sid = str(payload.get("id", ""))
                cfg = load_settings()
                item = next((s for s in cfg.get("shortcuts", []) if str(s.get("id")) == sid), None)
                if not item or not item.get("target"):
                    self._send_json(404, {"ok": False, "error": "Shortcut not found"})
                    return
                target = os.path.expandvars(str(item["target"]).strip())
                if len(target) >= 2 and target[0] == '"' and target[-1] == '"' and target.count('"') == 2:
                    target = target[1:-1]
                before_hwnds = {h for h, _t, _p in _list_visible_windows()}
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
                payload = self._read_json_body()
                ok = LAPTOP_CTRL.set_audio_output(str(payload.get("id") or ""))
                self._send_json(200 if ok else 400, {"ok": ok, "outputs": LAPTOP_CTRL.list_audio_outputs()})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return

        if path == "/api/power":
            try:
                payload = self._read_json_body()
                ok, res = POWER_CTRL.set_plan(str(payload.get("plan", "balanced")))
                self._send_json(200 if ok else 500, {"ok": ok, "power_plan": POWER_CTRL.get_active(), "detail": res})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return

        if path == "/api/audio/session":
            try:
                payload = self._read_json_body()
                exe = str(payload.get("exe") or "")
                vol = payload.get("volume") if payload.get("volume") is not None else None
                mut = bool(payload.get("muted")) if payload.get("muted") is not None else None
                ok = LAPTOP_CTRL.set_audio_session(exe, volume=vol, muted=mut)
                self._send_json(200 if ok else 404, {"ok": ok})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return

        if path == "/api/control":
            try:
                payload = self._read_json_body()
                ok, snap = LAPTOP_CTRL.dispatch(payload)
                self._send_json(200 if ok else 400, {"ok": ok, "controls": snap})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return

        if path == "/api/fan":
            try:
                payload = self._read_json_body()
                ok, res = FAN_CTRL.set_mode(str(payload.get("mode", "cycle")))
                self._send_json(200 if ok else 500, {"ok": ok, "fan_mode": FAN_CTRL.get_mode(), "detail": res})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return

        if path == "/api/settings":
            try:
                saved = save_settings(self._read_json_body())
                self._send_json(200, {"ok": True, "settings": saved})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return

        self.send_error(404, "Not Found")

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]

        if path == "/api/pairing":
            ip = get_local_ip()
            ca_ok = os.path.isfile(os.path.join(BASE_DIR, "certs", "ca.crt"))
            self._send_json(200, {
                "ok": True,
                "ip": ip,
                "hostname": socket.gethostname(),
                "http_port": PORT,
                "https_port": HTTPS_PORT,
                "https_active": bool(app_state.HTTPS_ACTIVE),
                "ca_available": ca_ok,
                "urls": {
                    "http_hud": f"http://{ip}:{PORT}/dash",
                    "https_hud": f"https://{ip}:{HTTPS_PORT}/dash",
                    "studio": f"http://127.0.0.1:{PORT}/settings.html",
                    "ca_cert": f"http://{ip}:{PORT}/ca.crt",
                },
            })
            return

        if path == "/api/procs":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            sort_by = (qs.get("sort") or ["ram"])[0].lower()
            if sort_by not in ("cpu", "ram", "name"):
                sort_by = "ram"
            grouped = (qs.get("grouped") or ["1"])[0] != "0"
            res_data = get_top_processes(sort_by=sort_by, grouped=grouped, limit=16)
            self._send_json(200, {
                "ok": True,
                "sort": sort_by,
                "grouped": grouped,
                "summary": res_data["summary"],
                "procs": res_data["procs"],
            })
            return

        if path == "/api/lock_stream":
            ensure_lock_watcher()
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
                last_seq, cur_locked, cur_reason = get_lock_snapshot()
                self.wfile.write(
                    f'data: {{"locked":{str(cur_locked).lower()},"reason":"{cur_reason}"}}\n\n'.encode("utf-8")
                )
                self.wfile.flush()
                while True:
                    last_seq, cur_locked, cur_reason, changed = wait_lock_change(last_seq, timeout=15.0)
                    msg = (
                        f'data: {{"locked":{str(cur_locked).lower()},"reason":"{cur_reason}"}}\n\n'
                        if changed
                        else ": keepalive\n\n"
                    )
                    self.wfile.write(msg.encode("utf-8"))
                    self.wfile.flush()
            except Exception:
                pass
            return

        if path == "/api/metrics":
            touch_metrics_req()
            snap = get_fast_snapshot()
            _seq, locked_state, lock_reason = get_lock_snapshot()
            snap["settings_rev"] = get_settings_rev()
            snap["fan_mode"] = FAN_CTRL.get_mode()
            snap["power_plan"] = POWER_CTRL.get_active()
            snap["controls"] = LAPTOP_CTRL.snapshot()
            snap["pc_locked"] = locked_state if lock_reason in ("sleep", "shutdown") else is_workstation_locked()
            snap["pc_lock_reason"] = lock_reason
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

        if path == "/api/power":
            self._send_json(200, {"power_plan": POWER_CTRL.get_active()})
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

        if path == "/api/audio/ws":
            self._handle_audio_ws()
            return

        if path == "/api/audio/stream_status":
            self._send_json(200, AUDIO_STREAM.status())
            return

        if path == "/api/media/now":
            touch_metrics_req()
            self._send_json(200, MEDIA_MGR.snapshot())
            return

        if path == "/api/media/lyrics":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            tid = (qs.get("id") or [""])[0]
            self._send_json(200, MEDIA_MGR.get_lyrics(tid))
            return

        if path == "/api/media/art":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            is_bg = (qs.get("mode") or [""])[0] == "bg"
            raw, ctype = MEDIA_MGR.get_art(bg=is_bg)
            if not raw:
                self.send_error(404, "No Album Art")
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "public, max-age=3600")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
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
        pass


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


def _bootstrap_tls_certs() -> tuple[str, str]:
    """Ensure local CA exists and sign/re-sign cert.pem for the active LAN IP."""
    certs_dir = os.path.join(BASE_DIR, "certs")
    cert_file = os.path.join(certs_dir, "cert.pem")
    key_file = os.path.join(certs_dir, "key.pem")
    ca_crt = os.path.join(certs_dir, "ca.crt")
    ca_key = os.path.join(certs_dir, "ca.key")
    cert_ip_file = os.path.join(certs_dir, "cert_ip.txt")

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

        cur_ip = get_local_ip()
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
    return cert_file, key_file


if __name__ == "__main__":
    _k32_mtx = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32_mtx.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    _k32_mtx.CreateMutexW.restype = ctypes.c_void_p
    _k32_mtx.CloseHandle.argtypes = [ctypes.c_void_p]
    _instance_mutex = _k32_mtx.CreateMutexW(None, 0, "Local\\MSIDashTelemetryServer")
    if ctypes.get_last_error() == 183:
        sys.exit(0)
    try:
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k32.SetPriorityClass(k32.GetCurrentProcess(), 0x00008000)  # ABOVE_NORMAL_PRIORITY_CLASS
    except Exception:
        pass

    server = ResilientHTTPServer((HOST, PORT), DashboardHandler)
    print(f"VeloHUD Server listening on http://{HOST}:{PORT}")

    def _sync_osd_style() -> None:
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

    https_server = None
    cert_file, key_file = _bootstrap_tls_certs()
    if os.path.isfile(cert_file) and os.path.isfile(key_file):
        try:
            https_server = ResilientHTTPServer((HOST, HTTPS_PORT), DashboardHandler)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(certfile=cert_file, keyfile=key_file)
            https_server.socket = ctx.wrap_socket(https_server.socket, server_side=True)
            app_state.HTTPS_ACTIVE = True
            threading.Thread(target=https_server.serve_forever, daemon=True).start()
            print(f"VeloHUD HTTPS Server listening on https://{HOST}:{HTTPS_PORT}")
        except Exception as exc:
            print(f"HTTPS disabled: {exc}")
            https_server = None

    def _auto_reload_watcher() -> None:
        app_dir = os.path.dirname(os.path.abspath(__file__))
        watched = {
            os.path.join(app_dir, fn): os.path.getmtime(os.path.join(app_dir, fn))
            for fn in os.listdir(app_dir)
            if fn.endswith(".py")
        }
        while True:
            time.sleep(2.0)
            try:
                changed = any(
                    os.path.isfile(p) and os.path.getmtime(p) != mt
                    for p, mt in watched.items()
                )
                if changed:
                    time.sleep(0.6)
                    if _instance_mutex:
                        _k32_mtx.CloseHandle(_instance_mutex)
                    try:
                        server.server_close()
                    except Exception:
                        pass
                    if https_server:
                        try:
                            https_server.server_close()
                        except Exception:
                            pass
                    os.execv(sys.executable, [sys.executable] + sys.argv)
            except Exception:
                pass

    threading.Thread(target=_auto_reload_watcher, daemon=True).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if https_server:
            https_server.server_close()
