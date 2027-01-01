"""Daftar aplikasi terpasang dan ikon aslinya, untuk editor."""
import base64
import ctypes
import hashlib
import io
import json
import re
import subprocess
import threading
from ctypes import wintypes

import psutil
from PIL import Image, ImageOps

from . import config as cfg

SIZE = 192
LIST = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        "ConvertTo-Json -Compress @(Get-StartApps | Select-Object Name,AppID)")


def start_apps():
    """[{name, appid, process}] dari Start Menu."""
    done = subprocess.run(["powershell", "-NoProfile", "-Command", LIST], capture_output=True, timeout=30,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        rows = json.loads(done.stdout.decode("utf-8", "replace"))
    except ValueError:
        return []
    out = {}
    for row in rows:
        name, appid = str(row.get("Name") or ""), str(row.get("AppID") or "")
        if name and appid and not re.match(r"https?:", appid) and not re.search(r"uninstall|readme", name, re.I):
            exe = re.search(r"([^\\/]+\.exe)$", appid, re.I)
            out.setdefault(name.lower(), {"name": name, "appid": appid, "process": exe[1] if exe else ""})
    return sorted(out.values(), key=lambda a: a["name"].lower())


def _description(exe):
    """Nama program yang mudah dibaca, seperti di Task Manager."""
    api = ctypes.WinDLL("version")
    size = api.GetFileVersionInfoSizeW(exe, None)
    data, value, length = ctypes.create_string_buffer(size or 1), ctypes.c_void_p(), wintypes.UINT()
    if not size or not api.GetFileVersionInfoW(exe, 0, size, data):
        return ""
    if not api.VerQueryValueW(data, "\\VarFileInfo\\Translation", ctypes.byref(value), ctypes.byref(length)) or length.value < 4:
        return ""
    lang, page = (ctypes.c_ushort * 2).from_address(value.value)
    if not api.VerQueryValueW(data, f"\\StringFileInfo\\{lang:04x}{page:04x}\\FileDescription", ctypes.byref(value), ctypes.byref(length)):
        return ""
    return ctypes.wstring_at(value.value).strip() if length.value else ""


def programs(pids, cache, skip):
    """{pid: {id, name, icon}} untuk daftar suara. cache menyimpan hasil per nama program."""
    out = {}
    for pid in pids:
        try:
            process = psutil.Process(pid)
            key = process.name().lower()
            if key in skip:
                continue  # game: jangan dibaca sama sekali
            if key not in cache:
                exe, icon = process.exe(), "volume-2"
                try:
                    icon = save_icon(app_image(exe))
                except (OSError, ValueError):
                    pass
                cache[key] = {"id": key, "name": _description(exe) or key.removesuffix(".exe").capitalize(), "icon": icon}
            out[pid] = cache[key]
        except (psutil.Error, OSError):
            continue
    return out


OPEN_LOCK = threading.Lock()


def choose_file():
    """Jendela "Pilih file" bawaan Windows, menempel pada jendela editor. Kosong kalau dibatalkan."""
    class Dialog(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("owner", wintypes.HWND), ("instance", wintypes.HINSTANCE),
                    ("filter", wintypes.LPCWSTR), ("custom", wintypes.LPWSTR), ("max_custom", wintypes.DWORD),
                    ("index", wintypes.DWORD), ("file", ctypes.c_void_p), ("max_file", wintypes.DWORD),
                    ("title_out", wintypes.LPWSTR), ("max_title", wintypes.DWORD), ("folder", wintypes.LPCWSTR),
                    ("title", wintypes.LPCWSTR), ("flags", wintypes.DWORD), ("offset", wintypes.WORD),
                    ("extension", wintypes.WORD), ("default", wintypes.LPCWSTR), ("data", wintypes.LPARAM),
                    ("hook", ctypes.c_void_p), ("template", wintypes.LPCWSTR), ("reserved", ctypes.c_void_p),
                    ("reserved2", wintypes.DWORD), ("flags2", wintypes.DWORD)]
    if not OPEN_LOCK.acquire(blocking=False):
        raise OSError("Jendela pilih file sudah terbuka")
    try:
        name, front = ctypes.create_unicode_buffer(2048), ctypes.WinDLL("user32").GetForegroundWindow
        front.restype = wintypes.HWND
        # EXPLORER | FILEMUSTEXIST | PATHMUSTEXIST | NOCHANGEDIR | NODEREFERENCELINKS
        box = Dialog(size=ctypes.sizeof(Dialog), owner=front(), filter="Semua file\0*.*\0\0", title="Pilih file atau program",
                     file=ctypes.addressof(name), max_file=2048, flags=0x80000 | 0x1000 | 0x800 | 0x8 | 0x100000)
        return name.value if ctypes.WinDLL("comdlg32").GetOpenFileNameW(ctypes.byref(box)) else ""
    finally:
        OPEN_LOCK.release()


def preview(image):
    """Ikon kecil untuk daftar aplikasi, tanpa menyimpan apa pun."""
    image = image.convert("RGBA")
    image = ImageOps.pad(image.crop(image.getbbox() or (0, 0, *image.size)), (72, 72), Image.LANCZOS, color=(0, 0, 0, 0))
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def save_icon(image):
    """Simpan sebagai PNG 192 px. Gambar transparan diberi jarak dari tepi, gambar penuh dipotong persegi."""
    image = ImageOps.exif_transpose(image).convert("RGBA")
    box = image.getbbox()
    if not box:
        raise ValueError("gambar kosong")
    solid = image.getchannel("A").getextrema()[0] > 250
    if solid:
        image = ImageOps.fit(image, (SIZE, SIZE), Image.LANCZOS)
    else:
        inner = ImageOps.contain(image.crop(box), (int(SIZE * .72),) * 2, Image.LANCZOS)
        image = Image.new("RGBA", (SIZE, SIZE))
        image.paste(inner, ((SIZE - inner.width) // 2, (SIZE - inner.height) // 2))
    buf = io.BytesIO()
    image.save(buf, "PNG")
    name = hashlib.sha256(buf.getvalue()).hexdigest()[:16]
    cfg.ICONS.mkdir(parents=True, exist_ok=True)
    (cfg.ICONS / f"{name}.png").write_bytes(buf.getvalue())
    return f"file:{name}"


class _Size(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


def app_image(target):
    """Ikon asli sebuah aplikasi atau file, seperti yang terlihat di Start Menu."""
    import comtypes

    class ImageFactory(comtypes.IUnknown):
        _iid_ = comtypes.GUID("{bcc18b79-ba16-442f-80c4-8a59c30c463b}")
        _methods_ = [comtypes.COMMETHOD([], ctypes.HRESULT, "GetImage", (["in"], _Size, "size"),
                                        (["in"], ctypes.c_int, "flags"), (["out"], ctypes.POINTER(wintypes.HBITMAP), "bmp"))]

    comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    try:
        factory = ctypes.POINTER(ImageFactory)()
        make = ctypes.OleDLL("shell32").SHCreateItemFromParsingName
        make(ctypes.c_wchar_p(target), None, ctypes.byref(ImageFactory._iid_), ctypes.byref(factory))
        image = _bitmap(factory.GetImage(_Size(256, 256), 0x4))  # hanya ikon, bukan pratinjau isi file
        # Program lama hanya punya ikon kecil, yang oleh Windows ditaruh di tengah bingkai kosong.
        inside = image.crop((40, 40, image.width - 40, image.height - 40)).getbbox()
        if inside and max(inside[2] - inside[0], inside[3] - inside[1]) <= 64:
            image = _bitmap(factory.GetImage(_Size(48, 48), 0x4))
        del factory
    finally:
        comtypes.CoUninitialize()
    return image


def _bitmap(handle):
    gdi, user = ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
    gdi.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                              ctypes.c_void_p, wintypes.UINT]
    gdi.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    user.GetDC.restype, user.ReleaseDC.argtypes = wintypes.HDC, [wintypes.HWND, wintypes.HDC]

    class Header(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("w", wintypes.LONG), ("h", wintypes.LONG), ("planes", wintypes.WORD),
                    ("bits", wintypes.WORD), ("compression", wintypes.DWORD), ("rest", wintypes.DWORD * 8)]
    head, dc = Header(40), user.GetDC(None)
    try:
        if not gdi.GetDIBits(dc, handle, 0, 0, None, ctypes.byref(head), 0):
            raise OSError("ikon tidak bisa dibaca")
        w, h = head.w, abs(head.h)
        head = Header(40, w, -h, 1, 32, 0)
        data = ctypes.create_string_buffer(w * h * 4)
        gdi.GetDIBits(dc, handle, 0, h, data, ctypes.byref(head), 0)
    finally:
        user.ReleaseDC(None, dc)
        gdi.DeleteObject(handle)
    return Image.frombuffer("RGBA", (w, h), data, "raw", "BGRa", 0, 1).copy()
