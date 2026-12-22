"""Wireless phone webcam receiver (WebSocket/HTTP JPEG -> MJPEG + OBS Virtual Camera)."""

import io
import threading
import time

from app.state import HTTPS_PORT, PORT, get_local_ip


class VirtualCamManager:
    """Receives JPEG frames from a phone browser and streams to MJPEG + OBS Virtual Camera."""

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
                "ip": get_local_ip(),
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
