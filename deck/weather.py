"""Cuaca dari MET Norway. Yang dikirim ke sana hanya koordinat kota, dibulatkan sampai sekitar satu kilometer.

Nama kota dicari di kota.tsv.gz, daftar dari GeoNames yang ikut terpasang, jadi pencariannya tidak memakai internet.
Aturan pemakaian: https://docs.api.met.no/doc/TermsOfService
"""
import gzip
import json
import logging
import random
import re
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from . import __version__, config as cfg

log = logging.getLogger("deck")
URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
AGENT = f"DecKit/{__version__} github.com/AristoBudiman/deckit-tiara"
CITIES = cfg.ROOT / "deck/kota.tsv.gz"
STORE = cfg.DATA / "cuaca.json"
FRESH, RETRY, REFUSED = 1800, 120, 3600  # detik: bila server tidak memberi batas, gagal biasa, dan saat diminta berhenti
HOURS = 48
KINDS = {"clearsky": ("sun", "Cerah"), "fair": ("sun", "Cerah"), "partlycloudy": ("cloud-sun", "Cerah berawan"),
         "cloudy": ("cloud", "Berawan"), "fog": ("cloud-fog", "Berkabut")}
NIGHT = {"sun": "moon", "cloud-sun": "cloud-moon"}
_cache = None  # {"lat,lon": {"until": detik, "modified": teks, "hours": [[detik, suhu, simbol], ...]}}


# --- mencari kota ---
def plain(text):
    """Huruf kecil tanpa aksen, spasi, dan tanda baca, jadi "Tebing Tinggi" sama dengan "tebingtinggi"."""
    text = unicodedata.normalize("NFKD", text.lower().replace("ø", "o").replace("ł", "l").replace("ı", "i").replace("đ", "d"))
    return re.sub(r"[^a-z0-9]", "", text)


def search(name, limit=8):
    """Kota yang cocok. Kata sesudah nama kotanya boleh berupa daerahnya, misalnya "kuta bali"."""
    words = [w for w in map(plain, re.split(r"[\s,]+", name)) if w]
    if not words:
        return []
    splits = [("".join(words[:n]), words[n:]) for n in range(len(words), 0, -1)]
    if len(words) > 1 and words[0] in ("kota", "kabupaten", "kab", "kecamatan", "kec"):
        rest = words[1:]
        splits = splits[:-1] + [("".join(rest[:n]), rest[n:]) for n in range(len(rest), 0, -1)]
    starts = {start for start, _ in splits}
    found = []
    with gzip.open(CITIES, "rt", encoding="utf-8") as f:
        for line in f:
            if not any(start in line for start in starts):
                continue
            keys, city, area, lat, lon, weight = line.rstrip("\n").split("\t")
            keys, where = keys.split("|"), [plain(w) for w in re.split(r"[\s,]+", area)]
            for n, (start, rest) in enumerate(splits):
                if not all(any(a.startswith(w) for a in where) for w in rest):
                    continue
                hit = 0 if start == keys[0] or n == 0 and start in keys else 1 if start in keys else 2 if keys[0].startswith(start) else 3 if any(k.startswith(start) for k in keys) else None
                if hit is not None:
                    found.append((hit, -int(weight), city, area, float(lat), float(lon)))
                    break
    out = []
    for _, _, city, area, lat, lon in sorted(found):
        if not any((city, area) == (o["city"], o["area"]) for o in out):
            out.append({"city": city, "area": area, "lat": lat, "lon": lon})
    return out[:limit]


# --- cuaca ---
def _key(place):
    return f"{place[0]:.2f},{place[1]:.2f}"


def _load():
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(STORE.read_text(encoding="utf-8"))
            [(v["until"], v["hours"], v["modified"]) for v in _cache.values()]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            _cache = {}
    return _cache


def _save():
    """Disimpan supaya memulai ulang DecKit tidak meminta data yang sama lagi."""
    now = time.time()
    keep = {k: v for k, v in _cache.items() if v["hours"] and v["hours"][-1][0] > now}
    try:
        STORE.parent.mkdir(parents=True, exist_ok=True)
        STORE.write_text(json.dumps(keep), encoding="utf-8")
    except OSError:
        log.warning("cuaca tidak bisa disimpan")


def _fetch(key, modified):
    lat, lon = key.split(",")
    headers = {"User-Agent": AGENT, "Accept-Encoding": "gzip"}
    if modified:
        headers["If-Modified-Since"] = modified
    with urllib.request.urlopen(urllib.request.Request(f"{URL}?lat={lat}&lon={lon}", headers=headers), timeout=8) as r:
        if r.status == 203:
            log.warning("layanan cuaca versi ini akan dihentikan MET Norway")
        body = r.read(2_000_000)
        return r.headers, json.loads(gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body)


def _wait(headers):
    """Detik sampai boleh bertanya lagi, menurut jam server supaya jam laptop yang meleset tidak berpengaruh.

    Ditambah jeda acak supaya semua DecKit tidak bertanya di detik yang sama."""
    try:
        left = (parsedate_to_datetime(headers["Expires"]) - parsedate_to_datetime(headers["Date"])).total_seconds()
    except (TypeError, ValueError, KeyError):
        left = FRESH
    return min(max(left, 60), 6 * 3600) + random.uniform(5, 180)


def _hours(data):
    out = []
    for step in data["properties"]["timeseries"]:
        part = step["data"]
        near = part.get("next_1_hours") or part.get("next_6_hours")
        if not near:
            break
        when = datetime.fromisoformat(step["time"]).replace(tzinfo=timezone.utc).timestamp()
        out.append([when, part["instant"]["details"]["air_temperature"], near["summary"]["symbol_code"]])
    return out[:HOURS]


def stale(place):
    row = _load().get(_key(place))
    return row is None or time.time() >= row["until"] or row["until"] > time.time() + 7 * 3600


def refresh(place):
    key = _key(place)
    old = _load().get(key, {"until": 0, "modified": "", "hours": []})
    try:
        headers, data = _fetch(key, old["modified"])
        row = {"until": time.time() + _wait(headers), "modified": headers.get("Last-Modified") or "", "hours": _hours(data)}
    except urllib.error.HTTPError as e:
        wait = _wait(e.headers) if e.code == 304 else REFUSED if e.code in (403, 422, 429) else RETRY
        if e.code != 304:
            log.warning("layanan cuaca menjawab %s", e.code)
        row = {**old, "until": time.time() + wait}
    except (OSError, ValueError, KeyError, TypeError):
        # Internet putus: perkiraan lama masih lebih berguna daripada kosong, tetapi segera dicoba lagi.
        row = {**old, "until": time.time() + RETRY}
    _cache[key] = row
    _save()


def _look(symbol):
    base, _, time_of_day = symbol.partition("_")
    if base in KINDS:
        icon, word = KINDS[base]
    elif "thunder" in base:
        icon, word = "cloud-lightning", "Badai petir"
    elif "sleet" in base:
        icon, word = "cloud-hail", "Hujan es"
    elif "snow" in base:
        icon, word = "cloud-snow", "Salju"
    elif base.startswith("light"):
        icon, word = "cloud-drizzle", "Hujan ringan"
    elif base.startswith("heavy"):
        icon, word = "cloud-rain-wind", "Hujan deras"
    elif "rain" in base:
        icon, word = "cloud-rain", "Hujan"
    else:
        icon, word = "cloud", "Berawan"
    return (NIGHT.get(icon, icon) if time_of_day in ("night", "polartwilight") else icon), word


def current(place):
    """Perkiraan untuk jam ini, atau None kalau belum ada atau sudah terlalu lama."""
    now = time.time()
    hours = _load().get(_key(place), {"hours": []})["hours"]
    past = [h for h in hours if h[0] <= now]
    if not past or now - past[-1][0] > 3 * 3600:
        return None
    _, temperature, symbol = past[-1]
    icon, word = _look(symbol)
    return {"icon": icon, "text": f"{round(temperature)}°", "word": word}
