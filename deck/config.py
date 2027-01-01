"""Memuat dan memvalidasi config.json, termasuk muat ulang otomatis."""
import hashlib
import json
import math
import os
import re
import secrets
from datetime import date
from pathlib import Path

from . import chrome

ROOT = Path(__file__).resolve().parent.parent
INSTALLED = (ROOT.parent / "DecKit.exe").exists()  # hasil installer, bukan folder kode
HOME = Path(os.environ["APPDATA"]) / "DecKit" if INSTALLED else ROOT / "data"  # milik pengguna, tidak ikut terhapus saat update
LINKS_PATH = ROOT / "deck/tautan.json"  # tautan dukungan dan toko; yang kosong tidak ditampilkan
CONFIG_PATH = HOME / "config.json"
DATA = HOME / "data" if INSTALLED else HOME
TOKEN_PATH = DATA / "token.txt"
IMAGES = DATA / "img"  # gambar pribadi, tidak ikut dibagikan
ICONS = DATA / "icons"  # gambar yang dipilih lewat editor


def apk():
    """Aplikasi Android yang ikut dibagikan: (berkas, nomor versi), atau (None, 0) kalau belum dibuat."""
    found = [(version_code(m[1]), p) for p in (ROOT / ("apk" if INSTALLED else "dist")).glob("DecKit-*.apk")
             if (m := re.fullmatch(r"DecKit-(\d+\.\d+\.\d+)\.apk", p.name))]
    code, path = max(found, default=(0, None))
    return path, code


def version_code(version):
    major, minor, patch = map(int, version.split("."))
    return major * 10000 + minor * 100 + patch


ACTION_FIELDS = {
    "app": (), "url": ("url",), "task": ("task",), "volume": ("cmd",), "mic": (),
    "media": ("cmd",), "hotkey": ("keys",), "system": ("cmd",), "multi": ("steps",),
    "bluetooth": (), "trackpad": (), "folder": (),
    "mixer": (), "output": (), "clip": (), "timer": ("minutes",), "weather": ("city",), "date": ("date",),
    "obs": ("cmd",), "stat": ("cmd",),
}
TEXT_FIELDS = ("url", "task", "cmd", "keys", "path", "appid", "args", "fallback", "profile", "browser",
               "device", "city", "date", "scene")
NEEDS = {"url": "isi alamatnya", "task": "isi nama tugasnya", "cmd": "pilih perintahnya",
         "keys": "pilih tombol keyboardnya", "steps": "tambahkan minimal satu langkah",
         "minutes": "isi lama timernya", "city": "pilih kotanya", "date": "pilih tanggalnya"}
PANELS = {"trackpad", "mixer", "clip"}  # dibuka di HP, bukan di laptop
LIVE = {"weather", "date", "stat"}  # tombol yang menampilkan info
NOT_IN = {"child": {"folder"}, "hold": {"folder"} | LIVE, "step": {"folder", "multi"} | PANELS | LIVE}
VOLUME_CMDS = {"up", "down", "mute"}
MEDIA_CMDS = {"playpause", "next", "prev", "back", "forward"}
SYSTEM_CMDS = {"lock", "sleep", "shutdown", "restart", "monitor_off"}
STAT_CMDS = {"cpu", "ram", "battery", "net"}
OBS_CMDS = {"record", "stream", "replay", "scene"}
DANGEROUS = {"sleep", "shutdown", "restart"}
DEFAULT_GUARD = ["GenshinImpact.exe", "YuanShen.exe", "StarRail.exe", "ZenlessZoneZero.exe", "BH3.exe",
                 "PetitPlanet.exe"]


class ConfigError(ValueError):
    pass


def _check_action(action, where, place="button"):
    """place: button, child (isi folder), hold (aksi tahan), atau step (langkah multi)."""
    if not isinstance(action, dict):
        raise ConfigError(f"{where}: 'action' harus berupa objek")
    kind = action.get("type")
    if not isinstance(kind, str) or kind not in ACTION_FIELDS:
        raise ConfigError(f"{where}: jenis aksi '{kind}' tidak dikenal")
    if place in NOT_IN and kind in NOT_IN[place]:
        raise ConfigError(f"{where}: aksi '{kind}' tidak bisa dipakai di sini")
    for field in ACTION_FIELDS[kind]:
        if not action.get(field):
            raise ConfigError(f"{where}: {NEEDS[field]}")
    for field in TEXT_FIELDS:
        if not isinstance(action.get(field, ""), str):
            raise ConfigError(f"{where}: '{field}' harus berupa teks")
    if kind == "app" and not (action.get("appid") or action.get("path")):
        raise ConfigError(f"{where}: pilih aplikasi atau isi lokasi filenya")
    if kind == "url":
        _check_url(action, where)
    allowed = {"volume": VOLUME_CMDS, "media": MEDIA_CMDS, "system": SYSTEM_CMDS, "obs": OBS_CMDS, "stat": STAT_CMDS}.get(kind)
    if allowed and action["cmd"] not in allowed:
        raise ConfigError(f"{where}: perintah '{action['cmd']}' tidak dikenal")
    if kind == "obs" and action["cmd"] == "scene" and not action.get("scene"):
        raise ConfigError(f"{where}: pilih scene OBS-nya")
    if kind == "timer" and not _number(action["minutes"], 1, 600):
        raise ConfigError(f"{where}: lama timer harus 1 sampai 600 menit")
    if kind == "weather" and not (_number(action.get("lat"), -90, 90) and _number(action.get("lon"), -180, 180)):
        raise ConfigError(f"{where}: pilih kotanya dari daftar")
    if kind == "date":
        try:
            date.fromisoformat(action["date"])
        except ValueError:
            raise ConfigError(f"{where}: tanggal tidak valid") from None
    if kind == "hotkey":
        from .inputs import parse_keys
        try:
            parse_keys(action["keys"])
        except ValueError as e:
            raise ConfigError(f"{where}: {e}") from None
    if kind == "multi":
        if not isinstance(action["steps"], list):
            raise ConfigError(f"{where}: 'steps' harus berupa daftar")
        for i, step in enumerate(action["steps"], 1):
            _check_action(step, f"{where} langkah {i}", "step")
            delay = step.get("delay", 0)
            if isinstance(delay, bool) or not isinstance(delay, (int, float)):
                raise ConfigError(f"{where} langkah {i}: 'delay' harus angka")


def _number(value, low, high):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and low <= value <= high


def _check_url(action, where):
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]+:", action["url"]):
        raise ConfigError(f"{where}: alamat harus diawali skema, misalnya https://")
    if not action.get("profile"):
        return
    # Alamat ini menjadi argumen perintah browser, jadi tidak boleh bisa menyisipkan argumen lain.
    if not re.fullmatch(r"https?://[^\s\"]+", action["url"]):
        raise ConfigError(f"{where}: pilihan akun hanya untuk alamat https:// tanpa spasi")
    if action.get("browser", "chrome") not in chrome.BROWSERS or not chrome.FOLDER.fullmatch(action["profile"]):
        raise ConfigError(f"{where}: akun browser tidak dikenal")


def is_dangerous(action):
    if action["type"] == "system":
        return action["cmd"] in DANGEROUS
    return action["type"] == "multi" and any(is_dangerous(s) for s in action["steps"])


def _names(value, where):
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{where} harus berupa daftar nama program")
    return {v.strip().lower() for v in value if v.strip()}


def _presets(raw):
    """Kumpulan tab yang bisa dipilih di HP. Tab tanpa tanda 'preset' masuk ke yang pertama."""
    items = raw.get("presets") or [{"name": "Preset 1"}]
    if not isinstance(items, list) or not all(isinstance(p, dict) and isinstance(p.get("name"), str) and p["name"].strip() for p in items):
        raise ConfigError("Setiap preset butuh nama")
    return [{"name": p["name"], "icon": str(p.get("icon") or "layers")} for p in items]


class Config:
    def __init__(self, raw):
        if not isinstance(raw, dict) or not isinstance(raw.get("pages"), list) or not raw["pages"]:
            raise ConfigError("config.json harus punya 'pages' berisi minimal satu halaman")
        self.port = raw.get("port", 5577)
        if not isinstance(self.port, int) or not 1024 <= self.port <= 65535:
            raise ConfigError("'port' harus angka 1024-65535")
        self.network = raw.get("network", "lan")
        if self.network not in ("lan", "local"):
            raise ConfigError("'network' harus 'lan' atau 'local'")
        # Game bawaan selalu dilindungi, daftar di config hanya menambah.
        self.guard = {g.lower() for g in DEFAULT_GUARD} | _names(raw.get("game_guard", []), "'game_guard'")
        self.rev = hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()[:12]
        self.buttons, self.processes, self.pages, self.fronts = {}, {}, [], []
        self.presets = _presets(raw)
        self.accounts = chrome.all_profiles()
        self.photos = chrome.photos(self.accounts)
        for pi, page in enumerate(raw["pages"]):
            if not isinstance(page, dict) or not isinstance(page.get("name"), str) or not page["name"].strip():
                raise ConfigError(f"Tab {pi + 1} butuh nama")
            preset = page.get("preset", 1)
            if not isinstance(preset, int) or not _number(preset, 1, len(self.presets)):
                raise ConfigError(f"{page['name']}: preset tidak dikenal")
            self.fronts.append(_names(page.get("apps", []), f"{page['name']}: 'apps'"))
            color = page.get("color")
            if color is not None and not (isinstance(color, str) and re.fullmatch(r"#[0-9a-f]{6}", color)):
                raise ConfigError(f"{page['name']}: warna tab tidak dikenal")
            self.pages.append({**({"color": color} if color else {}), "name": page["name"], "icon": str(page.get("icon") or "layout-grid"),
                               "buttons": self._views(page.get("buttons", []), str(pi), page["name"], "button"),
                               "preset": preset - 1})

    def _views(self, buttons, prefix, where, place):
        if not isinstance(buttons, list):
            raise ConfigError(f"{where}: 'buttons' harus berupa daftar")
        return [self._view(b, f"{prefix}-{i}", f"{where} tombol {i + 1}", place) for i, b in enumerate(buttons)]

    def _view(self, btn, bid, where, place):
        if not isinstance(btn, dict) or not isinstance(btn.get("label"), str) or not btn["label"].strip():
            raise ConfigError(f"{where}: butuh nama")
        where += f" ({btn['label']})"
        action, hold = btn.get("action"), btn.get("hold")
        _check_action(action, where, place)
        self.buttons[bid] = btn
        if btn.get("process"):
            self.processes[bid] = str(btn["process"]).lower()
        view = {"id": bid, "label": btn["label"], "icon": str(btn.get("icon") or ""), "kind": action["type"],
                "cmd": action.get("cmd", ""), "account": chrome.account(action, self.accounts),
                "accountId": chrome.account_id(action),
                "confirm": self.needs_confirm(bid)}
        if action["type"] == "folder":
            view["buttons"] = self._views(action.get("buttons", []), bid, where, "child")
        if hold:
            _check_action(hold, f"{where} saat ditahan", "hold")
            view["hold"] = {"label": str(hold.get("label") or btn["label"]), "kind": hold["type"],
                            "cmd": hold.get("cmd", ""), "confirm": self.needs_confirm(bid, True)}
        return view

    def action(self, bid, hold=False):
        return self.buttons[bid].get("hold" if hold else "action")

    def needs_confirm(self, bid, hold=False):
        """Aksi berbahaya selalu butuh konfirmasi, apa pun isi config."""
        return (not hold and bool(self.buttons[bid].get("confirm"))) or is_dangerous(self.action(bid, hold))

    def front_pages(self, process):
        """Nomor semua tab yang terkait dengan program di layar depan. HP memilih yang ada di preset-nya."""
        return [i for i, names in enumerate(self.fronts) if process and process in names]


def parse(text):
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as e:
        raise ConfigError(f"config.json salah tulis di baris {e.lineno}: {e.msg}") from None
    return raw


def dump(raw):
    """JSON dengan satu tombol per baris, supaya tetap enak diedit manual."""
    line = lambda v: json.dumps(v, ensure_ascii=False)  # noqa: E731
    pages = []
    for page in raw["pages"]:
        head = "".join(f"      {line(k)}: {line(v)},\n" for k, v in page.items() if k != "buttons")
        rows = ",\n".join("        " + line(b) for b in page.get("buttons", []))
        pages.append("    {\n" + head + '      "buttons": [' + (f"\n{rows}\n      " if rows else "") + "]\n    }")
    head = "".join(f"  {line(k)}: {line(v)},\n" for k, v in raw.items() if k != "pages")
    return "{\n" + head + '  "pages": [\n' + ",\n".join(pages) + "\n  ]\n}\n"


def load(path=None):
    try:
        text = Path(path or CONFIG_PATH).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        raise ConfigError(f"config.json tidak bisa dibaca: {getattr(e, 'strerror', None) or 'bukan teks UTF-8'}") from None
    return Config(parse(text))


def load_token(path=TOKEN_PATH):
    if path.exists():
        token = path.read_text(encoding="ascii").strip()
        if len(token) >= 20:
            return token
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(24)
    path.write_text(token, encoding="ascii")
    return token


def links(path=None):
    """Tautan yang sudah diisi pembuatnya. Hanya alamat https yang diterima."""
    try:
        raw = json.loads((path or LINKS_PATH).read_text(encoding="utf-8"))
        return {k: v for k, v in raw.items() if isinstance(v, str) and v.startswith("https://")}
    except (OSError, ValueError, AttributeError):
        return {}
