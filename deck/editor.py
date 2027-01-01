"""API untuk editor di laptop. Hanya melayani laptop ini: perintah baru tidak pernah diterima dari jaringan."""
import asyncio
import hashlib
import io
import json
import os
import time

from fastapi import Header, HTTPException, Request
from PIL import Image, UnidentifiedImageError

from . import __version__, actions, audio, config as cfg, pro, shell, templates, weather

LOCAL = {"127.0.0.1", "::1"}
MAX_CONFIG, MAX_IMAGE = 2_000_000, 12_000_000
BACKUP_EVERY, BACKUP_KEEP = 600, 20


def _version(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _read(path):
    try:
        text = path.read_text(encoding="utf-8-sig")
        raw = cfg.parse(text)
        cfg.Config(raw)
    except (OSError, cfg.ConfigError) as e:
        raise HTTPException(409, f"config.json perlu diperbaiki dulu: {e}") from None
    return text, raw


def _backup(path, text):
    folder = cfg.DATA / "backup"
    folder.mkdir(parents=True, exist_ok=True)
    old = sorted(folder.glob("config-*.json"))
    if old and time.time() - old[-1].stat().st_mtime < BACKUP_EVERY:
        return
    (folder / time.strftime("config-%Y%m%d-%H%M%S.json")).write_text(text, encoding="utf-8", newline="\n")
    for extra in old[:max(0, len(old) + 1 - BACKUP_KEEP)]:
        extra.unlink(missing_ok=True)


def save(path, version, pages, guard, presets=None, rules=None, paused=None):
    """Tulis config.json kalau isinya valid. Pengaturan lain di berkas itu tidak disentuh."""
    text, raw = _read(path)
    if version != _version(text):
        raise HTTPException(409, "config.json berubah dari tempat lain. Muat ulang halaman ini.")
    raw["pages"], raw["game_guard"] = pages, guard
    if presets is not None:
        raw["presets"] = presets
    if rules is not None:
        raw["rules"], raw["rules_paused"] = rules, bool(paused)
    try:
        conf = cfg.Config(raw)
        new = cfg.dump(raw)
    except cfg.ConfigError as e:
        raise HTTPException(422, str(e)) from None
    except (TypeError, AttributeError, ValueError):
        raise HTTPException(422, "Susunan tombol tidak valid") from None
    _backup(path, text)
    temp = path.with_suffix(".tmp")
    temp.write_text(new, encoding="utf-8", newline="\n")
    os.replace(temp, path)
    return conf, _version(new)


async def _body(request, limit):
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, "Berkas terlalu besar")
    return bytes(data)


async def _json(request):
    try:
        body = json.loads(await _body(request, MAX_CONFIG))
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise HTTPException(400, "Permintaan tidak valid")
    return body


def attach(app, deck, require):
    lock = asyncio.Lock()
    cache = {}

    def check(request, auth):
        if not request.client or request.client.host not in LOCAL:
            raise HTTPException(403, "Tombol hanya bisa diatur dari laptop")
        require(auth)

    async def apps():
        if "apps" not in cache:
            cache["apps"] = await asyncio.to_thread(shell.start_apps)
        return cache["apps"]

    @app.get("/api/edit")
    async def read(request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        text, raw = await asyncio.to_thread(_read, cfg.CONFIG_PATH)
        icons = {kind: sorted(p.stem for p in folder.glob(ext))
                 for kind, folder, ext in (("lucide", cfg.ROOT / "web/icons/lucide", "*.svg"),
                                           ("brand", cfg.ROOT / "web/icons/brand", "*.svg"), ("img", cfg.IMAGES, "*.png"))}
        return {"version": _version(text), "pages": raw["pages"], "presets": deck.conf.presets, "guard": raw.get("game_guard", []),
                "default_guard": cfg.DEFAULT_GUARD, "accounts": deck.conf.accounts, "photos": deck.conf.photos, "icons": icons,
                "browsers": {k: v[0] for k, v in cfg.chrome.BROWSERS.items()}, "templates": templates.catalog(),
                "rules": raw.get("rules", []), "rules_paused": raw.get("rules_paused", False), "rule_log": deck.rules.log if deck.rules else {},
                "linked": len(deck.clients), "release": __version__, "links": cfg.links(), "pro": deck.pro.view(),
                "processes": sorted(p for p in await asyncio.to_thread(actions.running_processes) if p.endswith(".exe"))}

    @app.get("/api/edit/apps")
    async def installed(request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        return await apps()

    @app.get("/api/edit/template/{name}")
    async def template(name: str, request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        if name not in templates.names():
            raise HTTPException(404, "Template tidak ditemukan")
        return templates.build(name, await apps())

    async def ask(work):
        try:
            return await work
        except (OSError, ValueError, KeyError) as e:
            raise HTTPException(422, str(e) if type(e) is OSError and e.errno is None else "Tidak bisa diambil. Periksa internet laptop.") from None

    @app.get("/api/edit/outputs")
    async def outputs(request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        return await ask(asyncio.wrap_future(audio.call("outputs")))

    @app.get("/api/edit/scenes")
    async def scenes(request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        return await ask(deck.obs.scenes())

    @app.get("/api/edit/city")
    async def city(name: str, request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        return await ask(asyncio.to_thread(weather.search, name[:80])) if len(name.strip()) > 1 else []

    @app.post("/api/edit/browse")
    async def browse(request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        return {"path": await ask(asyncio.to_thread(shell.choose_file))}

    @app.put("/api/edit")
    async def write(request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        body = await _json(request)
        async with lock:
            conf, version = await asyncio.to_thread(save, cfg.CONFIG_PATH, body.get("version"), body.get("pages"),
                                                    body.get("guard", []), body.get("presets"), body.get("rules"), body.get("rules_paused"))
            deck.seen = cfg.CONFIG_PATH.stat().st_mtime_ns  # sudah dimuat, tidak perlu dibaca ulang
            deck.conf, deck.config_error = conf, None
        await deck.refresh()
        return {"version": version}

    async def pro_change(work):
        async with lock:
            try:
                await asyncio.to_thread(work)
            except pro.LicenseError as e:
                raise HTTPException(422, str(e)) from None
            except OSError:
                raise HTTPException(500, "Lisensi tidak bisa disimpan di laptop ini") from None
        await deck.refresh()
        return deck.pro.view()

    @app.post("/api/edit/pro")
    async def pro_license(request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        body = await _json(request)
        return await pro_change(lambda: deck.pro.choose(str(body["theme"])) if "theme" in body else deck.pro.install(body.get("code")))

    @app.delete("/api/edit/pro")
    async def pro_remove(request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        return await pro_change(deck.pro.remove)

    # --- susunan jendela dan aturan otomatis (Pro) ---
    def need_pro(request, auth):
        check(request, auth)
        if not (deck.pro.active and deck.rules):
            raise HTTPException(402, "Ini bagian dari DecKit Pro")
        return deck.pro.module

    @app.get("/api/edit/windows")
    async def layout_windows(request: Request, authorization: str | None = Header(None), only: str = ""):
        """Jendela yang sedang terlihat. Yang dikirim hanya nama program dan letaknya, tidak pernah judulnya."""
        module = need_pro(request, authorization)
        if only == "screens":
            return {"screens": await asyncio.to_thread(module.jendela.view), "windows": []}
        if await deck.runner.guarded():
            raise HTTPException(409, "Tidak bisa membaca jendela selama game berjalan")
        return await asyncio.to_thread(module.jendela.capture, await apps(), shell._description)

    @app.post("/api/edit/process")
    async def process_name(request: Request, authorization: str | None = Header(None)):
        module = need_pro(request, authorization)
        appid = (await _json(request)).get("appid")
        if not isinstance(appid, str) or appid not in {a["appid"] for a in await apps()}:
            raise HTTPException(422, "Aplikasi tidak ditemukan")
        return {"process": await ask(asyncio.to_thread(module.jendela.process_of, appid))}

    @app.post("/api/edit/try")
    async def try_now(request: Request, authorization: str | None = Header(None)):
        """Tombol "Coba sekarang". Pemeriksaannya sama dengan saat disimpan, dan jalannya sama dengan tombol di HP."""
        need_pro(request, authorization)
        body = await _json(request)
        try:
            if "rule" in body:
                cfg.check_rule(body["rule"])
                return await deck.rules.fire(body["rule"])
            cfg._check_action({"type": "layout", "windows": body.get("windows")}, "Susunan")
            return {"ok": True, "text": await deck.runner.layout(body["windows"])}
        except cfg.ConfigError as e:
            raise HTTPException(422, str(e)) from None
        except actions.ActionError as e:
            return {"ok": False, "text": str(e)}

    @app.get("/api/edit/rules")
    async def rule_log(request: Request, authorization: str | None = Header(None)):
        need_pro(request, authorization)
        return deck.rules.log

    @app.post("/api/edit/image")
    async def image(request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        data = await _body(request, MAX_IMAGE)

        def convert():
            with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP", "GIF", "BMP", "ICO")) as im:
                return shell.save_icon(im)
        try:
            return {"icon": await asyncio.to_thread(convert)}
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            raise HTTPException(422, "Gambar ini tidak bisa dibaca. Pakai PNG, JPG, atau WebP.") from None

    @app.post("/api/edit/app-icon")
    async def app_icon(request: Request, authorization: str | None = Header(None)):
        check(request, authorization)
        body = await _json(request)
        appid, path = body.get("appid"), body.get("path")
        if isinstance(appid, str) and appid:
            target = "shell:AppsFolder\\" + appid
        # Lokasi jaringan (\\server\...) ditolak supaya Windows tidak mengirim kredensial ke sana.
        elif isinstance(path, str) and path[1:2] == ":" and os.path.exists(path):
            target = os.path.normpath(path)
        else:
            raise HTTPException(422, "File tidak ditemukan")
        try:
            if body.get("preview"):
                return {"src": await asyncio.to_thread(lambda: shell.preview(shell.app_image(target)))}
            return {"icon": await asyncio.to_thread(lambda: shell.save_icon(shell.app_image(target)))}
        except (OSError, ValueError):
            raise HTTPException(422, "Ikon aplikasi ini tidak bisa diambil") from None
