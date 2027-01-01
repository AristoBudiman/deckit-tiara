"""Menebak platform video dari jendela browser, untuk menentukan jumlah detik lompatan."""
import ctypes
from ctypes import wintypes

DEFAULT = ("Video", 10)
APPS = {"spotify": ("Spotify", 15), "vlc": ("VLC", 10)}
SITES = [  # urutan penting: "youtube music" sebelum "youtube"
    ("youtube music", ("YouTube Music", 10)), ("youtube", ("YouTube", 10)), ("netflix", ("Netflix", 10)),
    ("bstation", ("Bstation", 10)), ("bilibili", ("Bstation", 10)), ("tiktok", ("TikTok", 5)),
    ("bein", ("beIN", 10)),
]
BROWSERS = ("chrome", "msedge", "opera", "firefox", "brave")


def window_titles():
    user32, titles = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            size = user32.GetWindowTextLengthW(hwnd)
            if size:
                buf = ctypes.create_unicode_buffer(size + 1)
                user32.GetWindowTextW(hwnd, buf, size + 1)
                titles.append(buf.value)
        return True
    user32.EnumWindows(visit, 0)
    return titles


def detect(app_id, title, titles):
    """(nama, detik), atau None kalau tab videonya sedang tidak terlihat."""
    app = app_id.lower()
    for key, found in APPS.items():
        if key in app:
            return found
    if not any(b in app for b in BROWSERS):
        return DEFAULT
    lowered = [t.lower() for t in titles]
    # Utamakan jendela yang judulnya memuat judul videonya.
    exact = [t for t in lowered if title and title.lower() in t]
    outside = [t.replace(title.lower(), "") if title else t for t in lowered]
    # Bstation menaruh namanya di ujung judul media: "Episode 23 - Bstation".
    suffix = [title.lower().rsplit(" - ", 1)[1]] if " - " in title else []
    for group in ([t.replace(title.lower(), "") for t in exact], suffix, outside):
        for text in group:
            for key, found in SITES:
                if key in text:
                    return found
    return None
