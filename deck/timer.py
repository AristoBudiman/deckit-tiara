"""Satu timer hitung mundur. Berjalan di laptop, jadi tetap jalan walau layar HP mati."""
import asyncio
import time


class Timer:
    def __init__(self, changed):
        self.changed = changed  # fungsi async, dipanggil dengan pesan untuk HP
        self.label, self.total, self.left, self.end = "", 0, 0, None
        self.task = None

    def view(self, done=False):
        left = max(0, self.end - time.monotonic()) if self.end else self.left
        return {"t": "timer", "label": self.label, "total": self.total, "left": round(left, 1),
                "paused": bool(self.total and not self.end), "done": done}

    async def start(self, seconds, label):
        self.label, self.total, self.left = label, seconds, seconds
        await self._go()

    async def command(self, cmd):
        if not self.total:
            raise OSError("Timer sudah selesai")
        left = self.view()["left"]
        if cmd == "stop":
            self._cancel()
            self.total = self.left = 0
            return await self.changed(self.view())
        if cmd == "add":
            self.total, self.left = self.total + 300, left + 300
            if self.end:
                return await self._go()
        elif cmd == "pause" and self.end:
            self._cancel()
            self.left = left
        elif cmd == "resume" and not self.end:
            return await self._go()
        await self.changed(self.view())

    def _cancel(self):
        if self.task:
            self.task.cancel()
        self.task = self.end = None

    async def _go(self):
        self._cancel()
        self.end = time.monotonic() + self.left
        self.task = asyncio.create_task(self._wait(self.left))
        await self.changed(self.view())

    async def _wait(self, seconds):
        await asyncio.sleep(seconds)
        self.total, self.left, self.end, self.task = 0, 0, None, None
        await self.changed(self.view(done=True))
