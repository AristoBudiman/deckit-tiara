"""Titik masuk: python -m deck [--no-tray] [--no-browser]"""
import argparse
import ctypes
import logging
import os
import socket
import threading
import urllib.request
import winreg
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn

from . import __version__, actions, config as cfg
from .app import create_app


def alert(text):
    logging.error(text)
    ctypes.windll.user32.MessageBoxW(None, text, "DecKit", 0x10)


def port_busy(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def is_our_server(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/hello", timeout=2) as r:
            return b'"stream-deck"' in r.read(200)
    except OSError:
        return False


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart(on=None):
    """Baca atau ubah "Nyalakan saat Windows mulai". Hanya untuk versi yang dipasang lewat installer."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if on:
            winreg.SetValueEx(key, "DecKit", 0, winreg.REG_SZ, f'"{cfg.ROOT.parent / "DecKit.exe"}" --no-browser')
        try:
            if on is False:
                winreg.DeleteValue(key, "DecKit")
            return bool(winreg.QueryValueEx(key, "DecKit")[0])
        except OSError:
            return False


def tray(server, pair_url, deck):
    import pystray
    from PIL import Image

    def stop(icon):
        server.should_exit = True
        icon.stop()

    icon = pystray.Icon("streamdeck", Image.open(cfg.ROOT / "web/icons/deckit-d-192.png"), "DecKit", pystray.Menu(
        pystray.MenuItem("Atur tombol", lambda: actions.open_window(pair_url.replace("/pair#", "/edit#")), default=True),
        pystray.MenuItem("Sambungkan HP", lambda: actions.open_window(pair_url)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Nyalakan saat Windows mulai", lambda: autostart(not autostart()), checked=lambda _: autostart(),
                         visible=cfg.INSTALLED),
        pystray.MenuItem(f"Versi {__version__}", None, enabled=False),
        pystray.MenuItem("Keluar", stop)))
    deck.notify = lambda title, text: icon.notify(text, title)
    icon.run()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-tray", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    os.chdir(Path.home())  # program yang dibuka mewarisi folder ini, jadi jangan folder DecKit: pemasang tidak bisa menggantinya
    cfg.DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=[
        RotatingFileHandler(cfg.DATA / "deck.log", maxBytes=500_000, backupCount=1, encoding="utf-8")])
    logging.getLogger("asyncio").setLevel(logging.CRITICAL)  # bising saat HP memutus koneksi
    try:
        if not cfg.CONFIG_PATH.exists():  # pemakai baru: susun tombol dari aplikasi yang terpasang
            from . import shell, templates
            cfg.CONFIG_PATH.write_text(cfg.dump(templates.starter(shell.start_apps())), encoding="utf-8", newline="\n")
        conf = cfg.load()
    except cfg.ConfigError as e:
        return alert(str(e))
    if ctypes.windll.shell32.IsUserAnAdmin():
        return alert("Jangan jalankan DecKit sebagai Administrator. Buka dengan klik biasa.")
    token = cfg.load_token()
    pair_url = f"http://localhost:{conf.port}/pair#t={token}"
    if port_busy(conf.port):
        if not is_our_server(conf.port):
            return alert(f"Port {conf.port} dipakai program lain. Ganti 'port' di config.json, misalnya {conf.port + 1}.")
        if not args.no_browser:
            actions.open_window(pair_url.replace("/pair#", "/edit#"))
        return
    host = "0.0.0.0" if conf.network == "lan" else "127.0.0.1"
    app = create_app(conf, token)
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=conf.port,
                                           log_config=None, access_log=False, timeout_graceful_shutdown=2))
    logging.info("mulai di %s:%s", host, conf.port)
    if not args.no_browser:
        threading.Timer(1.5, actions.open_window, [pair_url]).start()
    if args.no_tray:
        server.run()
    else:
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        tray(server, pair_url, app.state.deck)
        thread.join(5)


if __name__ == "__main__":
    main()
