"""Template tab. Tombol aplikasi hanya ikut kalau aplikasinya memang terpasang di laptop ini."""
import json

from . import config as cfg

FOLDER = cfg.ROOT / "templates"
STARTER = ("harian", "media", "alat", "sistem")
LAUNCHERS = {"steam", "epic games launcher", "xbox", "ea", "riot client", "battle.net"}


def names():
    return [p.stem for p in sorted(FOLDER.glob("*.json"))]


def _load(name):
    return json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))


def catalog():
    return [{"id": n, **{k: page[k] for k in ("name", "icon", "about")}} for n in names() for page in [_load(n)]]


def build(name, apps):
    """Halaman siap pakai. 'app' berisi nama di Start Menu; kalau tidak ada, dipakai 'action' sebagai gantinya."""
    page, found = _load(name), {a["name"].lower(): a for a in apps}
    buttons = []
    for item in page["buttons"]:
        button = {"label": item["label"], "icon": item["icon"]}
        app = next((found[n.lower()] for n in item.get("app", []) if n.lower() in found), None)
        if app:
            process = item.get("process") or app["process"]
            if process:
                button["process"] = process
            button["action"] = {"type": "app", "appid": app["appid"]}
        elif item.get("action"):
            button["action"] = item["action"]
        else:
            continue
        buttons.append(button)
    return {"name": page["name"], "icon": page["icon"], "buttons": buttons}


def starter(apps):
    """Susunan awal untuk pemakai baru. Tab Gaming hanya ikut kalau ada launcher game di laptopnya."""
    pages = [build(n, apps) for n in STARTER]
    if sum(a["name"].lower() in LAUNCHERS - {"xbox"} for a in apps):  # Xbox sudah bawaan Windows
        pages.insert(2, build("gaming", apps))
    return {"port": 5577, "network": "lan", "game_guard": [], "pages": pages}
