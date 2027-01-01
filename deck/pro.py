"""DecKit Pro: memeriksa lisensi tanpa internet, lalu memuat modul tambahannya.

Modulnya (deck_pro) tidak ada di repo ini. Tanpa modul itu, atau tanpa lisensi, semua yang gratis tetap jalan seperti biasa.
Lisensi sama untuk semua pembeli dan tidak berisi data siapa pun.
"""
import base64
import hashlib
import importlib
import json
import logging
import re
import sys

from . import __version__, config as cfg

log = logging.getLogger("deck")
PUBLIC_KEY = bytes.fromhex("5a3dc0fffb32e6ec8b513f4d2a1ae3009c4f5028dfe04196859daf3063e0c5b6")
PRODUCT, EDITION = "DecKit Pro", int(__version__.split(".")[0])
LICENSE_PATH, CHOICE_PATH = cfg.DATA / "DecKit-Pro.lisensi", cfg.DATA / "pro.json"
RULE_LOG = cfg.DATA / "aturan.json"  # kapan tiap aturan terakhir berjalan
SOURCES = (cfg.ROOT, cfg.ROOT.parent / "tiara-pro/deckit")
STATS = {"cpu", "ram", "battery", "net"}


class LicenseError(ValueError):
    pass


# --- tanda tangan Ed25519 (RFC 8032), hanya memeriksa ---
_P, _L = 2**255 - 19, 2**252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, -1, _P) % _P


def _point(data):
    y = int.from_bytes(data, "little")
    sign, y = y >> 255, y & (1 << 255) - 1
    square = (y * y - 1) * pow(_D * y * y + 1, -1, _P) % _P
    x = pow(square, (_P + 3) // 8, _P)
    if (x * x - square) % _P:
        x = x * pow(2, (_P - 1) // 4, _P) % _P
    if y >= _P or (x * x - square) % _P or (not x and sign):
        raise ValueError("titik tidak sah")
    x = _P - x if x & 1 != sign else x
    return x, y, 1, x * y % _P


def _add(a, b):
    p, q = (a[1] - a[0]) * (b[1] - b[0]) % _P, (a[1] + a[0]) * (b[1] + b[0]) % _P
    r, s = 2 * a[3] * b[3] * _D % _P, 2 * a[2] * b[2] % _P
    e, f, g, h = q - p, s - r, s + r, q + p
    return e * f % _P, g * h % _P, f * g % _P, e * h % _P


def _times(point, n):
    out = (0, 1, 1, 0)
    while n:
        if n & 1:
            out = _add(out, point)
        point, n = _add(point, point), n >> 1
    return out


def signed(key, message, signature):
    try:
        if len(signature) != 64 or (s := int.from_bytes(signature[32:], "little")) >= _L:
            return False
        base = _point((4 * pow(5, -1, _P) % _P).to_bytes(32, "little"))
        k = int.from_bytes(hashlib.sha512(signature[:32] + key + message).digest(), "little") % _L
        left, right = _times(base, s), _add(_point(signature[:32]), _times(_point(key), k))
        return not (left[0] * right[2] - right[0] * left[2]) % _P and not (left[1] * right[2] - right[1] * left[2]) % _P
    except ValueError:
        return False


# --- lisensi ---
def read(text, key=None):
    """Isi lisensi dari berkas atau kode yang ditempel. Spasi dan baris baru di tengahnya tidak masalah."""
    flat = re.sub(r"\s+", "", text if isinstance(text, str) else "")
    found = re.fullmatch(r"([A-Za-z0-9_-]{20,2000})\.([A-Za-z0-9_-]{86})", flat)
    if not found:
        raise LicenseError("Ini bukan lisensi DecKit Pro. Pilih berkas .lisensi, atau salin seluruh kodenya.")
    body, signature = (base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)) for p in found.groups())
    try:
        data = json.loads(body)
        product, edition, issued = data["produk"], data["edisi"], data["terbit"]
    except (ValueError, KeyError, TypeError):
        raise LicenseError("Lisensi ini rusak. Unduh lagi berkasnya dari tempat kamu membelinya.") from None
    if product != PRODUCT:
        raise LicenseError(f"Lisensi ini untuk {str(product)[:40]}, bukan DecKit Pro.")
    if not signed(key or PUBLIC_KEY, body, signature):
        raise LicenseError("Lisensi ini rusak. Unduh lagi berkasnya dari tempat kamu membelinya.")
    if not isinstance(edition, int) or edition < EDITION:
        raise LicenseError(f"Lisensi ini untuk DecKit versi {edition}. Versi {EDITION} butuh lisensi baru.")
    return {"edition": edition, "issued": str(issued)}


class Pro:
    def __init__(self):
        self.module, self.license, self.live, self.theme = self._load(), None, None, ""
        self._layouts = None
        try:
            self.license = read(LICENSE_PATH.read_text(encoding="ascii"))
        except (OSError, UnicodeDecodeError):
            pass
        except LicenseError as e:
            log.warning("lisensi Pro tidak dipakai: %s", e)
        try:
            self.theme = str(json.loads(CHOICE_PATH.read_text(encoding="utf-8")).get("theme", ""))
        except (OSError, ValueError, AttributeError):
            pass

    @staticmethod
    def _load():
        for folder in SOURCES:
            if (folder / "deck_pro/__init__.py").is_file():
                if str(folder) not in sys.path:
                    sys.path.append(str(folder))
                try:
                    return importlib.import_module("deck_pro")
                except Exception:
                    log.exception("modul Pro tidak bisa dimuat")
        return None

    @property
    def active(self):
        return bool(self.module and self.license)

    def install(self, text):
        self.license = read(text)
        LICENSE_PATH.parent.mkdir(parents=True, exist_ok=True)
        LICENSE_PATH.write_text(re.sub(r"\s+", "", text) + "\n", encoding="ascii")

    def remove(self):
        LICENSE_PATH.unlink(missing_ok=True)
        self.license = None

    def choose(self, theme):
        if not self.active or theme and theme not in {t["id"] for t in self.module.THEMES}:
            raise LicenseError("Tema ini tidak tersedia.")
        self.theme = theme
        CHOICE_PATH.write_text(json.dumps({"theme": theme}), encoding="utf-8")

    def layouts(self, launch, executable):
        """Penata jendela. Satu untuk seterusnya, karena ia mengingat jendela situs yang dibukanya."""
        self._layouts = self._layouts or self.module.jendela.Layouts(launch, executable)
        return self._layouts

    def rules(self, conf, runner, notify):
        """Penjalan aturan otomatis, atau None tanpa modul Pro. Tanpa lisensi, aturannya tersimpan tetapi tidak berjalan."""
        if not hasattr(self.module, "aturan"):
            return None
        return self.module.aturan.Rules(lambda: (conf().rules, conf().rules_paused or not self.active), runner.run, notify, runner.guarded, RULE_LOG)

    def css(self):
        return self.module.css(self.theme) if self.active and self.theme else ""

    def view(self):
        """Untuk editor: apa yang ada, dan apakah sudah terbuka."""
        return {"available": bool(self.module), "active": self.active, "edition": self.license and self.license["edition"], "theme": self.theme if self.active else "",
                "themes": self.module.THEMES if self.module else [], "css": self.css()}

    def pages(self, pages):
        """Warna tab hanya dikirim ke HP kalau Pro terbuka. Pilihannya tetap tersimpan di susunan."""
        return pages if self.active else [{k: v for k, v in p.items() if k != "color"} for p in pages]

    def sample(self, cpu, ram, battery):
        if self.active:
            self.live = self.live or self.module.Live()
            self.live.update(cpu, ram, battery)

    def tile(self, cmd):
        return self.live.tile(cmd) if self.active and self.live else {"text": "Pro", "word": "Info laptop"}
