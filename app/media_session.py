"""Windows SMTC Now Playing reader (title, artist, album art, timeline) + LRCLIB synced lyrics."""

import asyncio
import hashlib
import io
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

from app.state import is_metrics_active

try:
    from PIL import Image as _PilImage, ImageEnhance as _PilEnhance, ImageFilter as _PilFilter
except Exception:
    _PilImage = None
    _PilEnhance = None
    _PilFilter = None

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as _SmtcMgr,
    )
    from winrt.windows.storage.streams import DataReader as _DataReader

    _HAS_WINRT = True
except Exception:
    _SmtcMgr = None
    _DataReader = None
    _HAS_WINRT = False

_LRC_LINE_RE = re.compile(r"\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]\s*(.*)")
_APPLE_M3U8_RE = re.compile(r"https://mvod\.itunes\.apple\.com/[^\"'\\]+\.m3u8")


def _fetch_apple_media(title: str, artist: str, album: str) -> Tuple[str, str]:
    """Look up public Apple Music 1000x1000 HD cover art + HLS animated cover (.m3u8)."""
    if not (artist or album or title):
        return "", ""
    queries = []
    if album and artist:
        queries.append(("album", f"{artist} {album}"))
    if title and artist:
        queries.append(("song", f"{artist} {title}"))
    elif album:
        queries.append(("album", album))

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    hd_art = ""
    for entity, term in queries:
        try:
            u = "https://itunes.apple.com/search?" + urllib.parse.urlencode(
                {"term": term, "media": "music", "entity": entity, "limit": 3}
            )
            data = _http_get_json(u, timeout=4.5)
            if not isinstance(data, dict):
                continue
            for item in data.get("results") or []:
                if not hd_art:
                    aw = str(item.get("artworkUrl100") or "").strip()
                    if aw:
                        hd_art = re.sub(r"\d+x\d+bb", "1000x1000bb", aw)
                view_url = str(item.get("collectionViewUrl") or "").strip()
                if not view_url:
                    continue
                req = urllib.request.Request(view_url, headers=headers)
                with urllib.request.urlopen(req, timeout=5.0) as resp:
                    if resp.status != 200:
                        continue
                    html = resp.read().decode("utf-8", errors="ignore")
                urls = _APPLE_M3U8_RE.findall(html)
                if urls:
                    return hd_art, urls[0]
        except Exception:
            continue
    return hd_art, ""


def _parse_lrc(lrc_text: str) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for raw in (lrc_text or "").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        matches = list(_LRC_LINE_RE.finditer(raw))
        if not matches:
            continue
        # Handle multi-timestamp lines like [00:12.00][01:05.00]Chorus
        text = raw[matches[-1].end() :].strip()
        if not text:
            text = matches[-1].group(4).strip()
        for m in matches:
            mins = int(m.group(1))
            secs = int(m.group(2))
            frac = m.group(3) or "0"
            ms = int(frac.ljust(3, "0")[:3])
            t = round(mins * 60 + secs + ms / 1000.0, 2)
            rows.append({"t": t, "text": text or "♪"})
    rows.sort(key=lambda r: r["t"])
    return rows


def _http_get_json(url: str, timeout: float = 5.0) -> Optional[object]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "VeloHUD/1.2 (+https://github.com/Taufik322/VeloHUD)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            return None
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def _fetch_lrclib(title: str, artist: str, album: str, duration: float) -> Dict[str, object]:
    if not title:
        return {"status": "none", "synced": False, "lines": []}
    # Clean common Spotify/YouTube suffixes for better search hit rate
    clean_title = re.sub(r"\s*[\(\[](?:feat\.|ft\.|official|remaster|lyric|audio|video).*?[\)\]]", "", title, flags=re.I).strip()
    try:
        params = {"track_name": title, "artist_name": artist}
        if album:
            params["album_name"] = album
        if duration and duration > 10:
            params["duration"] = str(int(round(duration)))
        url = "https://lrclib.net/api/get?" + urllib.parse.urlencode(params)
        data = _http_get_json(url, timeout=4.5)
        if isinstance(data, dict):
            res = _extract_lrclib_item(data)
            if res["lines"]:
                return res
    except Exception:
        pass

    # Fallback: fuzzy search endpoint
    try:
        q = f"{clean_title or title} {artist}".strip()
        url = "https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": q})
        items = _http_get_json(url, timeout=5.0)
        if isinstance(items, list) and items:
            # Prefer synced lyrics matching closest duration
            best = None
            best_score = -1e9
            for it in items[:8]:
                if not isinstance(it, dict):
                    continue
                has_sync = bool(it.get("syncedLyrics"))
                has_plain = bool(it.get("plainLyrics"))
                if not (has_sync or has_plain):
                    continue
                d_diff = abs(float(it.get("duration") or 0) - duration) if duration > 10 else 0.0
                score = (1000.0 if has_sync else 0.0) - d_diff
                if score > best_score:
                    best_score = score
                    best = it
            if best:
                res = _extract_lrclib_item(best)
                if res["lines"]:
                    return res
    except Exception:
        pass

    return {"status": "none", "synced": False, "lines": []}


def _extract_lrclib_item(item: dict) -> Dict[str, object]:
    synced_raw = item.get("syncedLyrics") or ""
    if synced_raw:
        lines = _parse_lrc(synced_raw)
        if lines:
            return {"status": "ok", "synced": True, "lines": lines}
    plain_raw = item.get("plainLyrics") or ""
    if plain_raw:
        lines = [{"t": -1, "text": ln.strip()} for ln in plain_raw.splitlines() if ln.strip()]
        if lines:
            return {"status": "ok", "synced": False, "lines": lines}
    return {"status": "none", "synced": False, "lines": []}


class MediaSessionManager:
    """Polls Windows SMTC in background and caches album art + synced LRCLIB lyrics."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: Dict[str, object] = {
            "available": _HAS_WINRT,
            "active": False,
            "playing": False,
            "title": "",
            "artist": "",
            "album": "",
            "app": "",
            "position": 0.0,
            "duration": 0.0,
            "updated_at": 0.0,
            "track_id": "",
            "art_url": "",
            "hd_art_url": "",
            "anim_art_url": "",
            "lyrics_status": "idle",
        }
        self._art_bytes: bytes = b""
        self._art_ctype: str = "image/jpeg"
        self._art_bg_bytes: bytes = b""
        self._art_hash: str = ""
        self._lyrics_cache: Dict[str, Dict[str, object]] = {}
        self._lyrics_inflight: set = set()
        self._anim_cache: Dict[str, Tuple[str, str]] = {}
        self._anim_inflight: set = set()
        self._last_track_key: str = ""
        self._empty_since: float = 0.0
        if _HAS_WINRT:
            threading.Thread(target=self._run_loop, daemon=True).start()

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        while True:
            try:
                loop.run_until_complete(self._poll_once())
            except Exception:
                pass
            time.sleep(0.85 if is_metrics_active(15.0) else 3.5)

    async def _poll_once(self) -> None:
        mgr = await _SmtcMgr.request_async()
        session = mgr.get_current_session()
        if session is None:
            now_m = time.monotonic()
            if not self._empty_since:
                self._empty_since = now_m
            # 3.5s grace window prevents track-switch / buffer flicker to "Not Playing"
            if now_m - self._empty_since < 3.5:
                return
            with self._lock:
                self._state.update({
                    "active": False,
                    "playing": False,
                    "title": "",
                    "artist": "",
                    "album": "",
                    "position": 0.0,
                    "duration": 0.0,
                    "updated_at": time.time(),
                })
            return
        self._empty_since = 0.0

        props = await session.try_get_media_properties_async()
        pb = session.get_playback_info()
        tl = session.get_timeline_properties()

        title = (props.title or "").strip() if props else ""
        artist = (props.artist or "").strip() if props else ""
        album = (props.album_title or "").strip() if props else ""
        app_id = str(session.source_app_user_model_id or "")
        playing = bool(pb and int(pb.playback_status) == 4)

        pos = float(tl.position.total_seconds()) if tl and tl.position else 0.0
        dur = float(tl.end_time.total_seconds()) if tl and tl.end_time else 0.0
        # Extrapolate SMTC timeline position using last_updated_time when playing
        if playing and tl and tl.last_updated_time:
            try:
                lu_ts = tl.last_updated_time.timestamp()
                delta = time.time() - lu_ts
                if 0.0 < delta < 600.0:
                    pos = pos + delta
            except Exception:
                pass
        if dur > 0:
            pos = max(0.0, min(dur, pos))
        else:
            pos = max(0.0, pos)

        track_key = f"{title}|{artist}|{album}"
        track_id = hashlib.md5(track_key.encode("utf-8")).hexdigest()[:12] if title else ""
        changed = track_key != self._last_track_key

        art_url = self._state.get("art_url", "")
        if (changed or not self._art_bytes) and props and props.thumbnail:
            try:
                stream = await props.thumbnail.open_read_async()
                size = int(stream.size)
                if 0 < size <= 4 * 1024 * 1024:
                    reader = _DataReader(stream)
                    await reader.load_async(size)
                    buf = bytearray(size)
                    reader.read_bytes(buf)
                    raw = bytes(buf)
                    ctype = "image/png" if raw[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
                    bg_raw = raw
                    if _PilImage is not None:
                        try:
                            im = _PilImage.open(io.BytesIO(raw)).convert("RGB").resize((64, 64))
                            im = _PilEnhance.Color(im).enhance(1.45)
                            im = _PilEnhance.Brightness(im).enhance(0.55)
                            im = im.filter(_PilFilter.GaussianBlur(radius=6))
                            out = io.BytesIO()
                            im.save(out, format="JPEG", quality=78)
                            bg_raw = out.getvalue()
                        except Exception:
                            bg_raw = raw
                    h = hashlib.md5(raw).hexdigest()[:10]
                    with self._lock:
                        self._art_bytes = raw
                        self._art_ctype = ctype
                        self._art_bg_bytes = bg_raw
                        self._art_hash = h
                    art_url = f"/api/media/art?v={h}"
            except Exception:
                pass
        elif not title:
            art_url = ""

        anim_key = f"{artist.lower()}|{(album or title).lower()}" if (artist or album or title) else ""
        if changed:
            self._last_track_key = track_key
            if track_id:
                self._ensure_lyrics(track_id, title, artist, album, dur)
            if anim_key:
                self._ensure_anim_art(anim_key, title, artist, album)

        with self._lock:
            lyr = self._lyrics_cache.get(track_id)
            lyr_st = lyr["status"] if lyr else ("loading" if track_id in self._lyrics_inflight else "idle")
            hd_url, anim_url = self._anim_cache.get(anim_key, ("", "")) if title else ("", "")
            self._state.update({
                "available": True,
                "active": bool(title),
                "playing": playing,
                "title": title,
                "artist": artist,
                "album": album,
                "app": app_id,
                "position": round(pos, 2),
                "duration": round(dur, 2),
                "updated_at": round(time.time(), 3),
                "track_id": track_id,
                "art_url": art_url if title else "",
                "hd_art_url": hd_url,
                "anim_art_url": anim_url,
                "lyrics_status": lyr_st,
            })

    def _ensure_anim_art(self, anim_key: str, title: str, artist: str, album: str) -> None:
        with self._lock:
            if anim_key in self._anim_cache or anim_key in self._anim_inflight:
                return
            self._anim_inflight.add(anim_key)

        def _worker() -> None:
            hd_url, anim_url = _fetch_apple_media(title, artist, album)
            with self._lock:
                self._anim_cache[anim_key] = (hd_url, anim_url)
                self._anim_inflight.discard(anim_key)
                if len(self._anim_cache) > 60:
                    self._anim_cache.pop(next(iter(self._anim_cache)))

        threading.Thread(target=_worker, daemon=True).start()

    def _ensure_lyrics(self, track_id: str, title: str, artist: str, album: str, duration: float) -> None:
        with self._lock:
            if track_id in self._lyrics_cache or track_id in self._lyrics_inflight:
                return
            self._lyrics_inflight.add(track_id)

        def _worker() -> None:
            res = _fetch_lrclib(title, artist, album, duration)
            with self._lock:
                self._lyrics_cache[track_id] = res
                self._lyrics_inflight.discard(track_id)
                if len(self._lyrics_cache) > 40:
                    self._lyrics_cache.pop(next(iter(self._lyrics_cache)))

        threading.Thread(target=_worker, daemon=True).start()

    def snapshot(self) -> Dict[str, object]:
        with self._lock:
            s = dict(self._state)
        if s.get("active") and s.get("playing") and s.get("updated_at"):
            dt = max(0.0, time.time() - float(s["updated_at"]))
            pos = float(s.get("position") or 0.0) + dt
            dur = float(s.get("duration") or 0.0)
            s["position"] = round(min(dur, pos) if dur > 0 else pos, 2)
            s["updated_at"] = round(time.time(), 3)
        return s

    def get_art(self, bg: bool = False) -> Tuple[bytes, str]:
        with self._lock:
            if bg and self._art_bg_bytes:
                return self._art_bg_bytes, "image/jpeg"
            return self._art_bytes, self._art_ctype

    def get_lyrics(self, track_id: str = "") -> Dict[str, object]:
        with self._lock:
            tid = track_id or str(self._state.get("track_id") or "")
            if not tid:
                return {"track_id": "", "status": "idle", "synced": False, "lines": []}
            if tid in self._lyrics_cache:
                return {"track_id": tid, **self._lyrics_cache[tid]}
            if tid in self._lyrics_inflight:
                return {"track_id": tid, "status": "loading", "synced": False, "lines": []}
            return {"track_id": tid, "status": "none", "synced": False, "lines": []}


MEDIA_MGR = MediaSessionManager()
