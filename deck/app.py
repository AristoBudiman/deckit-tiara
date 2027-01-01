"""Server web: file statis, pairing, dan WebSocket kontrol."""
import asyncio
import contextlib
import hashlib
import hmac
import io
import json
import logging
import re
import socket
import time
from datetime import date
from urllib.parse import urlsplit

import psutil
import segno
from fastapi import FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, actions, audio, bluetooth, clipboard, config as cfg, editor, net, pro, shell, weather
from .media import Media
from .obs import Obs
from .timer import Timer

log = logging.getLogger("deck")
WEB = cfg.ROOT / "web"
MAX_FAILS, FAIL_WINDOW = 10, 60
MAX_JOBS = 20
INVITE_TIME = 600  # cukup untuk mengunduh dan memasang aplikasinya


def phone_files():
    """Berkas tampilan yang disimpan aplikasi HP, beserta sidik jarinya."""
    for file in sorted(WEB.rglob("*")):
        name = file.relative_to(WEB).as_posix()
        if file.is_file() and not name.startswith(("icons/", "edit.", "pair.")):
            yield f"{hashlib.sha256(file.read_bytes()).hexdigest()} /{name}"


class Deck:
    def __init__(self, conf, token):
        self.conf, self.token = conf, token
        self.media = Media()
        self.pro = pro.Pro()
        self.timer, self.obs = Timer(self.timer_changed), Obs()
        self.runner = actions.Runner(self.media, lambda: self.conf.guard, self.timer, self.obs, self.pro)
        self.rules = self.pro.rules(lambda: self.conf, self.runner, self.tell)
        self.notify = None  # diisi ikon taskbar, untuk notifikasi Windows
        self.volume, self.volume_job = None, None
        self.programs, self.fetching = {}, set()  # nama dan ikon program di daftar suara, kota yang sedang diambil
        self.usb = net.UsbBridge(conf.port)
        self.clients = set()
        self.state, self.art = {}, None
        self.config_error = None
        self.fails = {}
        self.invites = {}  # HP yang baru menekan "Buka atau pasang": alamat -> batas waktu
        self.wake = asyncio.Event()
        self.seen = None  # penanda versi config.json yang sudah dimuat

    # --- keamanan ---
    def token_ok(self, value):
        return isinstance(value, str) and hmac.compare_digest(value.encode(), self.token.encode())

    def blocked(self, host):
        recent = [t for t in self.fails.get(host, []) if time.monotonic() - t < FAIL_WINDOW]
        self.fails[host] = recent
        return len(recent) >= MAX_FAILS

    def fail(self, host):
        self.fails.setdefault(host, []).append(time.monotonic())

    # --- siaran ---
    async def send(self, ws, msg):
        try:
            await asyncio.wait_for(ws.send_text(json.dumps(msg)), 5)
        except Exception:
            self.clients.discard(ws)

    async def broadcast(self, msg):
        await asyncio.gather(*(self.send(ws, msg) for ws in list(self.clients)))

    async def tell(self, text):
        """Pesan dari aturan otomatis. Hanya sampai ke HP yang sedang membuka DecKit; kembalikan jumlahnya."""
        await self.broadcast({"t": "notice", "text": text})
        return len(self.clients)

    async def refresh(self):
        """Susunan atau lisensi berubah: beri tahu HP dan aturan otomatis."""
        await self.broadcast(self.config_msg())
        self.wake.set()
        if self.rules:
            self.rules.poke()

    def used_photos(self):
        """HP hanya menerima foto akun yang memang punya tombol."""
        used = {cfg.chrome.account_id(b["action"]) for b in self.conf.buttons.values()}
        return {k: v for k, v in self.conf.photos.items() if k in used}

    def config_msg(self):
        return {"t": "config", "pages": self.pro.pages(self.conf.pages), "css": self.pro.css(), "presets": self.conf.presets, "rev": self.conf.rev, "photos": self.used_photos(),
                "accounts": [n for names in self.conf.accounts.values() for n in names.values()], "timer": self.timer.view(),
                "error": self.config_error, "apk": cfg.apk()[1], "version": __version__}

    async def timer_changed(self, msg):
        await self.broadcast(msg)
        if msg["done"] and self.notify and not await self.runner.guarded():
            await asyncio.to_thread(self.notify, "Waktunya habis", msg["label"])

    async def set_volume(self, value):
        """HP mengirim banyak nilai saat digeser. Hanya nilai terbaru yang dikerjakan, jadi tidak pernah menumpuk."""
        self.volume = value
        if not self.volume_job or self.volume_job.done():
            self.volume_job = asyncio.create_task(self._volume_worker())
        await asyncio.shield(self.volume_job)

    async def _volume_worker(self):
        while self.volume is not None:
            value, self.volume = self.volume, None
            await asyncio.wrap_future(audio.call("set_volume", value))

    async def sound_msg(self):
        """Isi panel Suara. Game yang dilindungi tidak ditampilkan dan tidak pernah disentuh."""
        outputs = await asyncio.wrap_future(audio.call("outputs"))
        rows = await asyncio.wrap_future(audio.call("sessions"))
        found = await asyncio.to_thread(shell.programs, [r[0] for r in rows], self.programs, self.conf.guard)
        apps = {}
        for pid, volume, muted in rows:
            if pid in found:
                app = apps.setdefault(found[pid]["id"], {**found[pid], "volume": 0, "muted": True, "pids": []})
                app["volume"], app["muted"] = max(app["volume"], volume), app["muted"] and muted
                app["pids"].append(pid)
        self.sound = {k: v.pop("pids") for k, v in apps.items()}
        return {"t": "sound", "outputs": outputs, "apps": sorted(apps.values(), key=lambda a: a["name"].lower())}

    def info(self):
        """Isi tombol yang menampilkan info: {id: {icon, text, word}}"""
        out = {}
        for bid, btn in self.conf.buttons.items():
            act = btn["action"]
            if act["type"] == "date":
                days = (date.fromisoformat(act["date"]) - date.today()).days
                out[bid] = {"text": str(abs(days)) if days else "!", "word": "hari lagi" if days > 0 else "hari lalu" if days else "Hari ini"}
            elif act["type"] == "weather":
                place = (act["lat"], act["lon"])
                if weather.stale(place) and place not in self.fetching:
                    self.fetching.add(place)
                    job = asyncio.create_task(asyncio.to_thread(weather.refresh, place))
                    job.add_done_callback(lambda _, p=place: (self.fetching.discard(p), self.wake.set()))
                out[bid] = weather.current(place)
            elif act["type"] == "stat":
                out[bid] = self.pro.tile(act["cmd"])
        return out

    async def obs_running(self, procs):
        """Tombol OBS yang sedang menyala: merekam, siaran, atau scene yang tampil."""
        buttons = {b: btn["action"] for b, btn in self.conf.buttons.items() if btn["action"]["type"] == "obs"}
        if not buttons or "obs64.exe" not in procs:
            return []
        now = await self.obs.state()
        return [b for b, a in buttons.items() if (now.get("scene") == a.get("scene") if a["cmd"] == "scene" else now.get(a["cmd"]))]

    async def collect(self):
        sound = await asyncio.wrap_future(audio.call("state"))
        media, art = await self.media.state()
        procs = await asyncio.to_thread(actions.running_processes)
        battery = psutil.sensors_battery()
        running = [b for b, p in self.conf.processes.items() if p in procs]
        switches = [b for b, btn in self.conf.buttons.items() if btn["action"]["type"] == "bluetooth"]
        if switches and await bluetooth.is_on():
            running += switches
        running += await self.obs_running(procs)
        front = []
        if any(self.conf.fronts):
            front = self.conf.front_pages(await asyncio.to_thread(actions.front_process))
        cpu, ram = round(psutil.cpu_percent()), round(psutil.virtual_memory().percent)
        self.pro.sample(cpu, ram, battery)
        state = {
            **sound, "media": media,
            "guard": bool(self.conf.guard & procs),
            "running": running, "front": front, "info": self.info(),
            "cpu": cpu, "ram": ram,
            "battery": battery and round(battery.percent), "plugged": battery and battery.power_plugged,
        }
        return state, art

    async def state_loop(self):
        while True:
            if self.clients:
                try:
                    state, art = await self.collect()
                    if art != self.art:
                        self.art = art
                        await self.broadcast({"t": "art", "src": art})
                    if state != self.state:
                        self.state = state
                        await self.broadcast({"t": "state", **state})
                except Exception:
                    log.exception("gagal membaca status")
            self.wake.clear()
            await asyncio.sleep(0.15)  # ketukan beruntun cukup dibaca sekali
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.wake.wait(), 0.85)

    async def level_loop(self):
        last = 0
        while True:
            await asyncio.sleep(0.12)
            if self.clients:
                level = await asyncio.wrap_future(audio.call("level"))
                if level != last:
                    last = level
                    await self.broadcast({"t": "level", "v": level})

    async def config_loop(self, path=None):
        path = path or cfg.CONFIG_PATH
        self.seen = path.stat().st_mtime_ns
        while True:
            await asyncio.sleep(1)
            try:
                now = path.stat().st_mtime_ns
            except OSError:
                continue
            if now == self.seen:
                continue
            self.seen = now
            try:
                self.conf, self.config_error = cfg.load(path), None
            except cfg.ConfigError as e:
                self.config_error = str(e)  # tetap pakai config lama yang valid
            await self.refresh()

    # --- pesan dari HP ---
    @staticmethod
    def percent(msg):
        value = msg.get("v")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
            raise actions.ActionError("Nilai volume tidak valid")
        return value

    async def handle(self, ws, msg):
        kind, n = msg.get("t"), msg.get("n")
        if kind == "pad":  # sering sekali: tidak dibalas kecuali diminta, dan tidak memicu baca status
            result = {"ok": True, "msg": ""}
            try:
                await self.runner.pointer(msg)
            except (actions.ActionError, OSError) as e:
                result = {"ok": False, "msg": str(e)}
            if n:
                await self.send(ws, {"t": "result", "n": n, **result})
            return
        countdown = 0
        try:
            if kind == "app_soon":  # browser yang sudah dipasangkan mengundang aplikasi di HP yang sama
                if ws.client and ws.client.host != "127.0.0.1":
                    self.invites[ws.client.host] = time.monotonic() + INVITE_TIME
                return
            if kind == "press":
                bid = msg.get("id")
                if not isinstance(bid, str) or bid not in self.conf.buttons:
                    raise actions.ActionError("Tombol tidak ditemukan")
                if msg.get("rev", self.conf.rev) != self.conf.rev:  # nomor tombol bisa sudah menunjuk tombol lain
                    raise actions.ActionError("Susunan tombol baru saja berubah, coba lagi")
                hold = msg.get("hold") is True
                action = self.conf.action(bid, hold)
                if not action:
                    raise actions.ActionError("Tombol ini tidak punya aksi tahan")
                if self.conf.needs_confirm(bid, hold) and msg.get("confirmed") is not True:
                    raise actions.ActionError("Aksi ini perlu konfirmasi")
                if action["type"] == "timer":
                    action = {**action, "label": action.get("label") or self.conf.buttons[bid]["label"]}
                text = await self.runner.run(action)
                countdown = actions.countdown_for(action)
            elif kind == "volume":
                await self.set_volume(self.percent(msg))
                return await self.send(ws, {"t": "result", "n": n, "ok": True, "msg": ""})
            elif kind == "sound":  # buka panel Suara
                return await self.send(ws, {**await self.sound_msg(), "n": n})
            elif kind == "app_volume":  # hanya program yang baru saja ditampilkan di panel
                pids = getattr(self, "sound", {}).get(msg.get("id"))
                if not pids:
                    raise actions.ActionError("Aplikasi itu sudah tidak bersuara")
                muted = msg.get("muted")
                await asyncio.wrap_future(audio.call("set_session", pids, None if isinstance(muted, bool) else self.percent(msg),
                                                     muted if isinstance(muted, bool) else None))
                return await self.send(ws, {"t": "result", "n": n, "ok": True, "msg": ""})
            elif kind == "output" and isinstance(msg.get("id"), str) and msg["id"]:
                text = await asyncio.wrap_future(audio.call("set_output", msg["id"]))
            elif kind == "timer" and msg.get("cmd") in ("add", "pause", "resume", "stop"):
                await self.timer.command(msg["cmd"])
                text = ""
            elif kind == "clip_send":  # hanya disalin; tidak ditempel, dibuka, atau dijalankan
                value = msg.get("text")
                if not isinstance(value, str) or not 0 < len(value) <= clipboard.MAX or "\0" in value:
                    raise actions.ActionError("Teks kosong atau terlalu panjang")
                await asyncio.to_thread(clipboard.write, value)
                text = "Tersalin di laptop"
            elif kind == "clip_get":
                return await self.send(ws, {"t": "result", "n": n, "ok": True, "msg": "", "text": await asyncio.to_thread(clipboard.read)})
            elif kind == "mute":
                text = await self.runner.run({"type": "volume", "cmd": "mute"})
            elif kind == "media" and msg.get("cmd") in cfg.MEDIA_CMDS:
                text = await self.runner.run({"type": "media", "cmd": msg["cmd"]})
            elif kind == "open_editor":  # alamatnya tetap, HP tidak bisa menentukannya
                await asyncio.to_thread(actions.open_window, f"http://localhost:{self.conf.port}/edit#t={self.token}")
                text = "Editor dibuka di laptop"
            elif kind == "cancel_shutdown":
                text = await asyncio.to_thread(actions.cancel_shutdown)
            else:
                raise actions.ActionError("Perintah tidak dikenal")
            result = {"ok": True, "msg": text, "countdown": countdown}
        except (actions.ActionError, OSError) as e:
            result = {"ok": False, "msg": str(e)}
        except Exception:
            log.exception("aksi gagal")
            result = {"ok": False, "msg": "Terjadi kesalahan di laptop"}
        await self.send(ws, {"t": "result", "n": n, **result})
        self.wake.set()


def create_app(conf, token, background=True):
    deck = Deck(conf, token)

    @contextlib.asynccontextmanager
    async def lifespan(_):
        loops = [deck.state_loop(), deck.level_loop(), deck.config_loop(), deck.usb.loop()] if background else []
        if background and conf.network == "lan":
            loops.append(net.beacon_loop(conf.port, token))
        if background and deck.rules:
            loops.append(deck.rules.loop())
        tasks = [asyncio.create_task(c) for c in loops]
        yield
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.deck = deck

    @app.middleware("http")
    async def headers(request, call_next):
        res = await call_next(request)
        res.headers["X-Content-Type-Options"] = "nosniff"
        res.headers["Referrer-Policy"] = "no-referrer"
        res.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        static = request.url.path.startswith(("/icons/", "/fonts/"))
        res.headers["Cache-Control"] = "public, max-age=604800" if static else "no-cache"
        return res

    def require(auth):
        if not deck.token_ok((auth or "").removeprefix("Bearer ")):
            raise HTTPException(401, "Token salah")

    @app.get("/api/hello")
    def hello():
        return {"app": "stream-deck"}

    @app.get("/api/app")
    def phone_app(request: Request, n: str = ""):
        """Bukti untuk aplikasi HP bahwa ini laptop yang benar, sebelum HP mengirim token.

        Alamat yang ditandatangani adalah alamat yang benar-benar menerima sambungan, jadi tidak bisa diteruskan laptop lain.
        """
        if not re.fullmatch(r"[0-9a-f]{32}", n):
            raise HTTPException(400)
        ip = request.scope["server"][0]
        return PlainTextResponse("\n".join([net.sign(token, f"deckit-app:{n}:{ip}"), str(cfg.apk()[1]), *phone_files()]))

    @app.post("/api/claim")
    def claim(request: Request, x_deckit: str | None = Header(None)):
        """Aplikasi yang baru dipasang mengambil token, sekali saja, dari HP yang browsernya sudah dipasangkan.

        Header khusus dan pemeriksaan Host mencegah situs lain di browser HP ikut memintanya.
        """
        host, own = request.client.host if request.client else "", request.scope["server"]
        if x_deckit != "app" or request.headers.get("host") != f"{own[0]}:{own[1]}":
            raise HTTPException(403)
        if deck.invites.pop(host, 0) < time.monotonic():
            raise HTTPException(403)
        return PlainTextResponse(f"{token}\n{socket.gethostname()}", headers={"Cache-Control": "no-store"})

    @app.get("/download/DecKit.apk")
    def download_apk():
        path, _ = cfg.apk()
        if not path:
            raise HTTPException(404)
        return FileResponse(path, media_type="application/vnd.android.package-archive", filename="DecKit.apk")

    @app.get("/api/pair")
    def pair(authorization: str | None = Header(None)):
        require(authorization)
        port, targets = deck.conf.port, []
        if deck.conf.network == "lan":
            for kind, ip in (("wifi", net.lan_ip()), ("tailscale", net.tailscale_ip())):
                if ip:
                    targets.append((kind, f"http://{ip}:{port}"))
        out = []
        for kind, url in targets:
            buf = io.BytesIO()
            segno.make(f"{url}/#t={token}", error="m").save(buf, kind="svg", border=2, xmldecl=False, omitsize=True)
            out.append({"kind": kind, "url": url, "qr": buf.getvalue().decode()})
        return {"targets": out, "usb": deck.usb.status, "network": deck.conf.network,
                "clients": len(deck.clients), "port": port}

    @app.post("/api/usb-open")
    def usb_open(authorization: str | None = Header(None)):
        require(authorization)
        try:
            deck.usb.open_on_phone(token)
        except OSError as e:
            raise HTTPException(409, str(e)) from None
        return {"ok": True}

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        # Situs lain di browser tidak boleh menyambung ke server ini.
        origin = ws.headers.get("origin")
        if origin and urlsplit(origin).netloc != ws.headers.get("host"):
            return await ws.close(4403)
        host = ws.client.host if ws.client else "?"
        await ws.accept()
        if deck.blocked(host):
            return await ws.close(4429)
        try:
            first = json.loads(await asyncio.wait_for(ws.receive_text(), 5))
            ok = isinstance(first, dict) and deck.token_ok(first.get("token"))
        except (asyncio.TimeoutError, ValueError, KeyError):
            ok = False
        except WebSocketDisconnect:
            return
        if not ok:
            deck.fail(host)
            return await ws.close(4401)
        await deck.send(ws, deck.config_msg())
        if deck.state:
            await deck.send(ws, {"t": "art", "src": deck.art})
            await deck.send(ws, {"t": "state", **deck.state})
        deck.clients.add(ws)
        deck.wake.set()
        jobs = set()
        try:
            while True:
                try:
                    msg = json.loads(await ws.receive_text())
                except (ValueError, KeyError):
                    continue
                if not isinstance(msg, dict):
                    continue
                if msg.get("t") == "ping":  # dijawab langsung supaya HP tidak mengira laptop mati
                    await deck.send(ws, {"t": "pong"})
                elif len(jobs) >= (MAX_JOBS if msg.get("t") != "volume" else 200):  # volume digabung sendiri; jangan pernah membuang perintah tanpa memberi tahu
                    if msg.get("n"):
                        await deck.send(ws, {"t": "result", "n": msg["n"], "ok": False, "msg": "Laptop masih sibuk, coba lagi"})
                else:
                    job = asyncio.create_task(deck.handle(ws, msg))
                    jobs.add(job)
                    job.add_done_callback(jobs.discard)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            deck.clients.discard(ws)

    @app.get("/pair")
    def pair_page():
        return FileResponse(WEB / "pair.html")

    @app.get("/edit")
    def edit_page():
        return FileResponse(WEB / "edit.html")

    @app.get("/edit-pro.js")
    def edit_pro():
        script = getattr(deck.pro.module, "SCRIPT", None)
        if not script:
            raise HTTPException(404)
        return FileResponse(script, media_type="text/javascript")

    editor.attach(app, deck, require)
    app.mount("/icons/img", StaticFiles(directory=cfg.IMAGES, check_dir=False))
    app.mount("/icons/file", StaticFiles(directory=cfg.ICONS, check_dir=False))
    app.mount("/", StaticFiles(directory=WEB, html=True))
    return app
