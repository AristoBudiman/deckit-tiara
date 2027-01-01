"""Kontrol media lewat Windows Media Session (tanpa simulasi tombol)."""
import asyncio
import base64
import time
from datetime import datetime, timezone

from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as Manager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
)
from winrt.windows.storage.streams import Buffer, InputStreamOptions

from . import platform

TICKS = 10_000_000  # satuan waktu WinRT per detik


def live_position(position, duration, age, playing, rate=1.0):
    """Windows hanya mencatat posisi saat ada perubahan, jadi sisanya dihitung sendiri."""
    if playing and age > 0:
        position += age * rate
    return max(0.0, min(position, duration))


class Media:
    def __init__(self):
        self.manager = None
        self._art_key = None
        self._art = None
        self._platform = (None, platform.DEFAULT)
        self._target = None  # (waktu, posisi, kunci) lompatan terakhir, untuk ketukan beruntun

    async def _find_platform(self, key):
        found = await asyncio.to_thread(lambda: platform.detect(key[0], key[1], platform.window_titles()))
        if found is None:  # tab tidak terlihat: ingat hasil sebelumnya untuk video yang sama
            found = self._platform[1] if self._platform[0] == key else platform.DEFAULT
        self._platform = (key, found)
        return found

    @staticmethod
    def _timeline(session):
        line, info = session.get_timeline_properties(), session.get_playback_info()
        playing = info.playback_status == Status.PLAYING
        start, duration = line.start_time.total_seconds(), line.end_time.total_seconds()
        updated = line.last_updated_time
        age = (datetime.now(timezone.utc) - updated).total_seconds() if updated.year > 2000 else 0
        now = live_position(line.position.total_seconds(), duration, age, playing, info.playback_rate or 1.0)
        can_seek = bool(info.controls.is_playback_position_enabled) and duration - start > 0
        return playing, now, start, duration, can_seek

    async def _session(self):
        if self.manager is None:
            self.manager = await Manager.request_async()
        return self.manager.get_current_session()

    async def _thumbnail(self, ref):
        if ref is None:
            return None
        stream = await ref.open_read_async()
        if not 0 < stream.size <= 3_000_000:
            return None
        buf = Buffer(stream.size)
        await stream.read_async(buf, buf.capacity, InputStreamOptions.READ_AHEAD)
        kind = stream.content_type if stream.content_type.startswith("image/") else "image/png"
        return f"data:{kind.split(';')[0]};base64,{base64.b64encode(bytes(buf)).decode()}"

    async def state(self):
        """(info, sampul). Sampul hanya dibaca ulang saat lagu berganti."""
        try:
            session = await self._session()
            if session is None:
                self._art_key = self._art = None
                return None, None
            props = await session.try_get_media_properties_async()
            playing, position, _, duration, can_seek = self._timeline(session)
            key = (session.source_app_user_model_id, props.title, props.artist)
            if key != self._art_key or self._art is None:
                art = None
                try:
                    art = await self._thumbnail(props.thumbnail)
                except Exception:
                    pass
                self._art_key, self._art = key, art
            name, step = await self._find_platform(key)
            return {
                "title": props.title or "Tanpa judul", "artist": props.artist or "",
                "playing": playing,
                "position": round(position), "duration": round(duration),
                "platform": name, "seek": step if can_seek else 0,
            }, self._art
        except OSError:
            self.manager = None  # sesi hilang di tengah jalan, minta ulang nanti
            return None, None

    async def command(self, cmd):
        session = await self._session()
        if session is None:
            raise OSError("Tidak ada media yang aktif")
        if cmd in ("back", "forward"):
            return await self._seek(session, cmd)
        method = {"playpause": session.try_toggle_play_pause_async,
                  "next": session.try_skip_next_async, "prev": session.try_skip_previous_async}[cmd]
        if not await method():
            raise OSError("Aplikasi media menolak perintah ini")
        return {"playpause": "Putar / jeda", "next": "Lagu berikutnya", "prev": "Lagu sebelumnya"}[cmd]

    async def _seek(self, session, cmd):
        props = await session.try_get_media_properties_async()
        key = (session.source_app_user_model_id, props.title, props.artist)
        playing, now, start, duration, can_seek = self._timeline(session)
        if not can_seek:
            raise OSError("Video ini tidak bisa dimajukan atau dimundurkan")
        clock = time.monotonic()
        if self._target and self._target[2] == key and clock - self._target[0] < 1.5:
            now = self._target[1] + (clock - self._target[0] if playing else 0)
        name, step = await self._find_platform(key)
        # Sisakan sedikit di ujung supaya tidak langsung loncat ke video berikutnya.
        target = max(start, min(now + (step if cmd == "forward" else -step), max(start, duration - 1)))
        if not await session.try_change_playback_position_async(int(target * TICKS)):
            raise OSError("Aplikasi media menolak perintah ini")
        self._target = (clock, target, key)
        return f"{name}: {'maju' if cmd == 'forward' else 'mundur'} {step} detik"
