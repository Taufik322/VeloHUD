"""Real-time Windows WASAPI Loopback audio capture & fan-out broadcaster for Phone Speaker."""

import queue
import threading
import time
from typing import Dict, Optional, Tuple

try:
    import pyaudiowpatch as pyaudio
except Exception:
    pyaudio = None

try:
    import numpy as np
except Exception:
    np = None


class AudioLoopbackBroadcaster:
    """Captures active Windows output via WASAPI Loopback only while clients are connected."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._clients: set = set()
        self._stop_ev = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._device_name: str = ""
        self._is_virtual: bool = False
        self._prev_output_id: str = ""
        self._sample_rate: int = 48000
        self._channels: int = 2
        self._out_channels: int = 2
        self._last_error: str = ""
        self._packets_sent: int = 0

    @property
    def available(self) -> bool:
        return pyaudio is not None

    def status(self) -> Dict[str, object]:
        with self._lock:
            return {
                "available": self.available,
                "active": self._thread is not None and self._thread.is_alive(),
                "clients": len(self._clients),
                "device": self._device_name,
                "virtual": self._is_virtual,
                "sample_rate": self._sample_rate,
                "channels": self._out_channels,
                "packets": self._packets_sent,
                "error": self._last_error,
            }

    def _broadcast(self, chunk: bytes) -> None:
        with self._lock:
            clients = list(self._clients)
            self._packets_sent += 1
        for q in clients:
            try:
                if q.full():
                    try:
                        q.get_nowait()
                    except queue.Empty:
                        pass
                q.put_nowait(chunk)
            except Exception:
                pass

    @staticmethod
    def _pick_loopback_device(pa) -> Tuple[dict, bool]:
        """Prefer dedicated VeloHUD Speaker / VB-CABLE loopback if installed; fallback to default output."""
        try:
            for lb in pa.get_loopback_device_info_generator():
                nm = str(lb.get("name", "")).lower()
                if any(k in nm for k in ("velohud", "vb-audio", "cable input")):
                    return lb, True
        except Exception:
            pass
        return pa.get_default_wasapi_loopback(), False

    def _capture_loop(self) -> None:
        while not self._stop_ev.is_set():
            pa = None
            stream = None
            try:
                pa = pyaudio.PyAudio()
                lb, is_virt = self._pick_loopback_device(pa)
                dev_idx = int(lb["index"])
                dev_name = "VeloHUD Speaker" if is_virt else str(lb.get("name", "Default Output")).replace(" [Loopback]", "")
                rate = int(lb.get("defaultSampleRate", 48000) or 48000)
                ch = max(1, int(lb.get("maxInputChannels", 2) or 2))
                out_ch = 2 if (ch > 2 and np is not None) else ch
                frames = max(512, int(rate * 0.025))

                with self._lock:
                    self._device_name = dev_name
                    self._is_virtual = is_virt
                    self._sample_rate = rate
                    self._channels = ch
                    self._out_channels = out_ch
                    self._last_error = ""

                stream = pa.open(
                    format=pyaudio.paInt16,
                    channels=ch,
                    rate=rate,
                    input=True,
                    input_device_index=dev_idx,
                    frames_per_buffer=frames,
                )

                silent_chunks = 0
                while not self._stop_ev.is_set():
                    with self._lock:
                        if not self._clients:
                            break
                    # Drain all available frames so capture stays locked to real time (no drift/burst)
                    read_any = False
                    while not self._stop_ev.is_set() and stream.get_read_available() >= frames:
                        read_any = True
                        raw = stream.read(frames, exception_on_overflow=False)
                        if raw:
                            if np is not None:
                                arr = np.frombuffer(raw, dtype=np.int16)
                                if not np.any(arr):
                                    silent_chunks += 1
                                    # Keep sending silence for ~1.0s (40 x 25ms) so micro-pauses stay smooth
                                    if silent_chunks > 40:
                                        continue
                                else:
                                    silent_chunks = 0
                                if ch > 2:
                                    raw = arr.reshape(-1, ch)[:, :2].astype(np.int16, copy=False).tobytes()
                            self._broadcast(raw)
                    if not read_any:
                        time.sleep(0.008)
            except Exception as exc:
                with self._lock:
                    self._last_error = str(exc)
                time.sleep(0.5)
            finally:
                if stream is not None:
                    try:
                        stream.stop_stream()
                        stream.close()
                    except Exception:
                        pass
                if pa is not None:
                    try:
                        pa.terminate()
                    except Exception:
                        pass

    def _probe_meta(self) -> Dict[str, object]:
        if pyaudio is None:
            return {"error": "pyaudiowpatch is not installed"}
        pa = None
        try:
            pa = pyaudio.PyAudio()
            lb, is_virt = self._pick_loopback_device(pa)
            rate = int(lb.get("defaultSampleRate", 48000) or 48000)
            ch = max(1, int(lb.get("maxInputChannels", 2) or 2))
            out_ch = 2 if (ch > 2 and np is not None) else ch
            name = "VeloHUD Speaker" if is_virt else str(lb.get("name", "Default Output")).replace(" [Loopback]", "")
            self._device_name = name
            self._is_virtual = is_virt
            self._sample_rate = rate
            self._channels = ch
            self._out_channels = out_ch
            return {"sampleRate": rate, "channels": out_ch, "device": name, "virtual": is_virt}
        except Exception as exc:
            self._last_error = str(exc)
            return {"error": str(exc)}
        finally:
            if pa is not None:
                try:
                    pa.terminate()
                except Exception:
                    pass

    def subscribe(self) -> Tuple[Optional[queue.Queue], Dict[str, object]]:
        q: queue.Queue = queue.Queue(maxsize=12)
        with self._lock:
            if pyaudio is None:
                return None, {"error": "pyaudiowpatch is not installed"}
            was_empty = len(self._clients) == 0
            # Auto-route Windows default output to dedicated VeloHUD Speaker (zero laptop bleed!)
            if was_empty:
                try:
                    from app.hardware import LaptopControlController
                    virt_id = LaptopControlController.find_virtual_speaker_id()
                    if virt_id:
                        cur_id = LaptopControlController.get_default_audio_output_id()
                        if cur_id and cur_id != virt_id:
                            self._prev_output_id = cur_id
                            LaptopControlController.set_audio_output(virt_id, emit_osd=True)
                except Exception:
                    pass
            meta = self._probe_meta()
            if "error" in meta:
                return None, meta
            self._clients.add(q)
            if self._thread is None or not self._thread.is_alive():
                self._stop_ev.clear()
                self._thread = threading.Thread(target=self._capture_loop, daemon=True)
                self._thread.start()
            return q, meta

    def unsubscribe(self, q: Optional[queue.Queue]) -> None:
        if q is None:
            return
        restore_id = ""
        became_empty = False
        with self._lock:
            self._clients.discard(q)
            if not self._clients:
                became_empty = True
                self._stop_ev.set()
                if self._prev_output_id:
                    restore_id = self._prev_output_id
                    self._prev_output_id = ""
        if became_empty:
            try:
                from app.hardware import LaptopControlController
                virt_id = LaptopControlController.find_virtual_speaker_id()
                if virt_id and LaptopControlController.get_default_audio_output_id() == virt_id:
                    target_id = restore_id or LaptopControlController.find_fallback_hardware_speaker_id()
                    if target_id and target_id != virt_id:
                        LaptopControlController.set_audio_output(target_id, emit_osd=True)
            except Exception:
                pass


AUDIO_STREAM = AudioLoopbackBroadcaster()
