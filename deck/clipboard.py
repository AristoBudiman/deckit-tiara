"""Baca dan tulis teks di clipboard Windows."""
import ctypes
import time
from ctypes import wintypes

MAX = 20_000
TEXT = 13  # CF_UNICODETEXT
user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.GetClipboardData.argtypes, user32.GetClipboardData.restype = [wintypes.UINT], wintypes.HANDLE
user32.SetClipboardData.argtypes, user32.SetClipboardData.restype = [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
kernel32.GlobalAlloc.argtypes, kernel32.GlobalAlloc.restype = [wintypes.UINT, ctypes.c_size_t], wintypes.HGLOBAL
kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [wintypes.HGLOBAL], ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]


class _Open:
    def __enter__(self):
        for _ in range(10):  # program lain bisa sedang memakainya
            if user32.OpenClipboard(None):
                return
            time.sleep(0.03)
        raise OSError("Clipboard sedang dipakai program lain, coba lagi")

    def __exit__(self, *_):
        user32.CloseClipboard()


def read():
    # Pengelola kata sandi menandai isinya dengan format ini. Isi seperti itu tidak boleh dikirim ke HP.
    secret = user32.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
    with _Open():
        if user32.IsClipboardFormatAvailable(secret):
            raise OSError("Isi clipboard ditandai rahasia, jadi tidak dikirim")
        handle = user32.GetClipboardData(TEXT)
        pointer = kernel32.GlobalLock(handle) if handle else None
        if not pointer:
            raise OSError("Belum ada teks yang disalin di laptop")
        try:
            return ctypes.wstring_at(pointer)[:MAX]
        finally:
            kernel32.GlobalUnlock(handle)


def write(text):
    data = ctypes.create_unicode_buffer(text.replace("\r\n", "\n").replace("\n", "\r\n"))
    size = ctypes.sizeof(data)
    with _Open():
        handle = kernel32.GlobalAlloc(0x0002, size)
        if not handle:
            raise OSError("Memori tidak cukup")
        ctypes.memmove(kernel32.GlobalLock(handle), data, size)
        kernel32.GlobalUnlock(handle)
        user32.EmptyClipboard()
        if not user32.SetClipboardData(TEXT, handle):
            kernel32.GlobalFree(handle)
            raise OSError("Windows menolak menyalin teks")
