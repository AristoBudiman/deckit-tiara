"""Shortcut keyboard dan trackpad lewat SendInput. Pemanggil wajib mengecek game guard dulu."""
import ctypes
from ctypes import wintypes

VK = {
    "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "enter": 0x0D, "esc": 0x1B, "tab": 0x09,
    "space": 0x20, "backspace": 0x08, "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "printscreen": 0x2C, "plus": 0xBB, "minus": 0xBD, "comma": 0xBC, "period": 0xBE,
    "slash": 0xBF, "semicolon": 0xBA, "backtick": 0xC0,
}
VK.update({c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
VK.update({f"f{i}": 0x6F + i for i in range(1, 25)})
EXTENDED = {0x5B, 0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x2C}


def parse_keys(text):
    names = [k.strip().lower() for k in str(text).split("+")]
    unknown = [n for n in names if n not in VK]
    if unknown:
        raise ValueError(f"tombol '{unknown[0]}' tidak dikenal")
    return [VK[n] for n in names]


class _KeyInput(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _MouseInput(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _Union(ctypes.Union):
    _fields_ = [("ki", _KeyInput), ("mi", _MouseInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _Union)]


def send_hotkey(text):
    keys = parse_keys(text)
    events = [(k, 0) for k in keys] + [(k, 2) for k in reversed(keys)]
    arr = (_Input * len(events))()
    for slot, (vk, flags) in zip(arr, events):
        slot.type = 1
        slot.u.ki = _KeyInput(vk, 0, flags | (1 if vk in EXTENDED else 0), 0, 0)
    sent = ctypes.WinDLL("user32", use_last_error=True).SendInput(len(events), arr, ctypes.sizeof(_Input))
    if sent != len(events):
        raise OSError("Windows menolak shortcut (jendela aktif mungkin berjalan sebagai admin)")


CLICKS = {"left": (0x02, 0x04), "right": (0x08, 0x10)}


def pointer(dx=0, dy=0, scroll=0, click=None):
    """Satu langkah trackpad: geser, gulir, atau satu klik. Tidak pernah mengulang sendiri."""
    events = []
    if dx or dy:
        events.append((dx, dy, 0, 0x01))
    if scroll:
        events.append((0, 0, scroll & 0xFFFFFFFF, 0x800))
    if click:
        events += [(0, 0, 0, flag) for flag in CLICKS[click]]
    if not events:
        return
    arr = (_Input * len(events))()
    for slot, (x, y, data, flags) in zip(arr, events):
        slot.type = 0
        slot.u.mi = _MouseInput(x, y, data, flags, 0, 0)
    if ctypes.WinDLL("user32", use_last_error=True).SendInput(len(events), arr, ctypes.sizeof(_Input)) != len(events):
        raise OSError("Windows menolak gerakan kursor")
