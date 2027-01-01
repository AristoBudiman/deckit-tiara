"""Pelaksana aksi. HP hanya mengirim ID tombol; isi perintah selalu dari config.json."""
import asyncio
import ctypes
import os
import subprocess
from pathlib import Path

import psutil

from . import audio, bluetooth, chrome, inputs

NO_WINDOW = subprocess.CREATE_NO_WINDOW
SHUTDOWN_DELAY = 10


class ActionError(Exception):
    pass


def running_processes():
    names = set()
    for p in psutil.process_iter(["name"]):
        if p.info["name"]:
            names.add(p.info["name"].lower())
    return names


def front_process():
    """Nama program di layar depan. Hanya bertanya ke Windows, tidak menyentuh isi programnya."""
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(ctypes.windll.user32.GetForegroundWindow(), ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name().lower() if pid.value else ""
    except psutil.Error:
        return ""


def open_window(url):
    """Halaman DecKit sendiri dibuka sebagai jendela aplikasi, tanpa tab dan kolom alamat."""
    for browser in ("edge", "chrome"):
        exe = chrome.executable(browser)
        if exe:
            subprocess.Popen([exe, f"--app={url}", "--window-size=1240,800"])
            return
    os.startfile(url)


def _open(target, args="", cwd=None):
    try:
        os.startfile(target, "open", args, cwd or os.getcwd())
    except OSError as e:
        if e.winerror == 1223:
            raise ActionError("Dibatalkan di jendela UAC") from None
        raise ActionError(f"Gagal membuka: {e.strerror or 'tidak ditemukan'}") from None


def launch_app(action):
    if action.get("appid"):
        _open("shell:AppsFolder\\" + action["appid"])
        return
    path = os.path.expandvars(action["path"])
    if not Path(path).exists():
        raise ActionError(f"File tidak ditemukan: {path}")
    _open(path, action.get("args", ""), str(Path(path).parent))


def open_url(action):
    if not action.get("profile"):
        return _open(action["url"])
    browser = action.get("browser", "chrome")
    exe = chrome.executable(browser)
    if not exe:
        raise ActionError(f"{chrome.BROWSERS[browser][0]} tidak ditemukan")
    launch_app({"path": exe, "args": f'--profile-directory="{action["profile"]}" "{action["url"]}"'})


def run_task(action):
    """Jalankan Task Scheduler; kalau belum terdaftar, buka biasa (muncul UAC)."""
    done = subprocess.run(["schtasks", "/run", "/tn", action["task"]], capture_output=True, creationflags=NO_WINDOW)
    if done.returncode == 0:
        return "Dibuka lewat Task Scheduler"
    if action.get("fallback"):
        launch_app({"path": action["fallback"]})
        return "Dibuka dengan UAC (task belum terdaftar)"
    raise ActionError(f"Task '{action['task']}' belum terdaftar")


def system(cmd):
    if cmd == "lock":
        ctypes.windll.user32.LockWorkStation()
        return "PC dikunci"
    if cmd == "monitor_off":
        # SC_MONITORPOWER, dengan batas waktu supaya jendela macet tidak menahan server.
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x0112, 0xF170, 2, 2, 500, None)
        return "Monitor dimatikan"
    if cmd == "sleep":
        if not ctypes.windll.powrprof.SetSuspendState(0, 0, 0):
            raise ActionError("Windows menolak mode tidur")
        return "PC tidur"
    flag = "/s" if cmd == "shutdown" else "/r"
    done = subprocess.run(["shutdown", flag, "/t", str(SHUTDOWN_DELAY)], capture_output=True, creationflags=NO_WINDOW)
    if done.returncode:
        raise ActionError("Windows menolak perintah ini")
    return "PC akan dimatikan" if cmd == "shutdown" else "PC akan dimulai ulang"


def cancel_shutdown():
    done = subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=NO_WINDOW)
    if done.returncode:
        raise ActionError("Tidak ada jadwal yang bisa dibatalkan")
    return "Dibatalkan"


def countdown_for(action):
    if action["type"] == "system" and action["cmd"] in ("shutdown", "restart"):
        return SHUTDOWN_DELAY
    if action["type"] == "multi":
        return max((countdown_for(s) for s in action["steps"]), default=0)
    return 0


class Runner:
    def __init__(self, media, guard_names, timer=None, obs=None, extra=None):
        self.media, self.timer, self.obs, self.extra = media, timer, obs, extra  # extra: DecKit Pro
        self.guard_names = guard_names  # fungsi, supaya ikut config terbaru
        self.pad_lock, self.layout_lock = asyncio.Lock(), asyncio.Lock()

    async def guarded(self):
        return bool(self.guard_names() & await asyncio.to_thread(running_processes))

    async def pointer(self, msg):
        """Gerakan jari di trackpad HP. Satu pesan paling banyak menghasilkan satu klik."""
        moves = [msg.get(k, 0) for k in ("dx", "dy", "scroll")]
        click = msg.get("click")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not -2000 <= v <= 2000 for v in moves) \
                or click not in (None, "left", "right"):
            raise ActionError("Gerakan trackpad tidak valid")
        async with self.pad_lock:  # urutan gerakan harus tetap
            if await self.guarded():
                raise ActionError("Trackpad diblokir selama game berjalan")
            await asyncio.to_thread(inputs.pointer, *(int(v) for v in moves), click)

    async def layout(self, windows):
        """Susunan jendela (Pro). Diblokir seperti hotkey, dan dicek lagi sebelum tiap jendela karena menunggu program terbuka bisa lama."""
        if not (self.extra and self.extra.active):
            raise ActionError("Susunan jendela bagian dari DecKit Pro. Susunannya tetap tersimpan")
        if self.layout_lock.locked():
            raise ActionError("Masih menata jendela yang tadi")
        async with self.layout_lock:
            if await self.guarded():
                raise ActionError("Susunan jendela diblokir selama game berjalan")
            loop = asyncio.get_running_loop()
            try:
                ok, text = await asyncio.to_thread(self.extra.layouts(launch_app, chrome.executable).run, windows,
                                                   lambda: asyncio.run_coroutine_threadsafe(self.guarded(), loop).result(), self.guard_names())
            except self.extra.module.jendela.Blocked:
                raise ActionError("Berhenti menata karena game mulai berjalan") from None
        if not ok:
            raise ActionError(text)
        return text

    async def run(self, action):
        kind = action["type"]
        if kind == "app":
            await asyncio.to_thread(launch_app, action)
            return "Dibuka"
        if kind == "url":
            await asyncio.to_thread(open_url, action)
            return "Dibuka di PC"
        if kind == "task":
            return await asyncio.to_thread(run_task, action)
        if kind == "volume":
            return await asyncio.wrap_future(audio.call("command", action["cmd"]))
        if kind == "mic":
            return await asyncio.wrap_future(audio.call("toggle_mic"))
        if kind == "media":
            return await self.media.command(action["cmd"])
        if kind == "bluetooth":
            return await bluetooth.toggle()
        if kind == "output":
            return await asyncio.wrap_future(audio.call("set_output", action.get("device", "")))
        if kind == "timer":
            await self.timer.start(action["minutes"] * 60, action.get("label") or "Timer")
            return ""
        if kind == "obs":
            return await self.obs.run(action)
        if kind in ("trackpad", "mixer", "clip", "folder", "weather", "date", "stat"):
            return ""  # dibuka atau ditampilkan di HP; gerakan trackpad masuk lewat pointer()
        if kind == "hotkey":
            # Dicek tepat sebelum kirim, bukan dari status yang mungkin sudah basi.
            if await self.guarded():
                raise ActionError("Tombol ini diblokir selama game berjalan")
            await asyncio.to_thread(inputs.send_hotkey, action["keys"])
            return action["keys"].upper().replace("+", " + ")
        if kind == "system":
            return await asyncio.to_thread(system, action["cmd"])
        if kind == "layout":
            return await self.layout(action["windows"])
        for step in action["steps"]:
            await asyncio.sleep(min(max(step.get("delay", 0), 0), 10_000) / 1000)
            await self.run(step)
        return f"{len(action['steps'])} langkah selesai"
