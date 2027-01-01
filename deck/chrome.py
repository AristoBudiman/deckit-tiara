"""Profil browser, supaya satu situs bisa punya tombol terpisah untuk tiap akun."""
import base64
import io
import json
import os
import re
import winreg
from pathlib import Path

from PIL import Image, ImageOps

# kunci: (nama, folder data di LocalAppData, exe)
BROWSERS = {
    "chrome": ("Chrome", r"Google\Chrome\User Data", "chrome.exe"),
    "edge": ("Edge", r"Microsoft\Edge\User Data", "msedge.exe"),
    "brave": ("Brave", r"BraveSoftware\Brave-Browser\User Data", "brave.exe"),
}
PROFILE = re.compile(r'--profile-directory=(?:"([^"]+)"|(\S+))')
PHOTO = "Google Profile Picture.png"
FOLDER = re.compile(r"[\w .-]{1,60}")


def profiles(path):
    """{folder profil: nama yang terlihat di browser}. Kosong kalau browser tidak ada."""
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))["profile"]["info_cache"]
        return {folder: str(info.get("name") or folder) for folder, info in cache.items() if FOLDER.fullmatch(folder)}
    except (OSError, ValueError, KeyError, AttributeError):
        return {}


def all_profiles():
    base = Path(os.environ.get("LOCALAPPDATA", ""))
    found = {key: profiles(base / folder / "Local State") for key, (_, folder, _) in BROWSERS.items()}
    return {key: names for key, names in found.items() if names}


def executable(browser):
    exe = BROWSERS[browser][2]
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            path = winreg.QueryValue(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}").strip('"')
        except OSError:
            continue
        if Path(path).exists():
            return path
    return None


def account_id(action):
    """"chrome/Profile 1" untuk aksi yang membuka akun tertentu, atau teks kosong."""
    if action["type"] == "url" and action.get("profile"):
        return f"{action.get('browser', 'chrome')}/{action['profile']}"
    if action["type"] == "app" and str(action.get("path", "")).lower().endswith("chrome.exe"):
        found = PROFILE.search(str(action.get("args", "")))
        return f"chrome/{found[1] or found[2]}" if found else ""
    return ""


def account(action, names):
    """Nama akun yang dibuka sebuah aksi. names: hasil all_profiles()."""
    browser, _, folder = account_id(action).partition("/")
    return names.get(browser, {}).get(folder, folder)


def photos(names, base=None):
    """{account_id: foto profil kecil sebagai data URI}, dari salinan yang sudah disimpan browser."""
    base, out = Path(base or os.environ.get("LOCALAPPDATA", "")), {}
    for browser, folders in names.items():
        for folder in folders:
            try:
                with Image.open(base / BROWSERS[browser][1] / folder / PHOTO) as im:
                    small, buf = ImageOps.fit(im.convert("RGB"), (72, 72)), io.BytesIO()
            except (OSError, ValueError):
                continue  # akun tanpa foto memakai huruf
            small.save(buf, "JPEG", quality=85)
            out[f"{browser}/{folder}"] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    return out
