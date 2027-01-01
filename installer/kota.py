"""Membuat deck/kota.tsv.gz, daftar kota untuk tombol cuaca, dari data GeoNames (CC BY 4.0).

Hanya perlu dijalankan lagi kalau daftarnya mau diperbarui. Unduh dulu cities15000.zip, ID.zip, admin1CodesASCII.txt,
dan countryInfo.txt dari https://download.geonames.org/export/dump/ ke satu folder, ekstrak kedua zip di situ, lalu:
.venv\\Scripts\\python installer\\kota.py FOLDER
Butuh Node.js untuk nama negara dalam bahasa Indonesia.
"""
import gzip
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from deck.weather import plain  # noqa: E402

PROVINCES = {
    "01": "Aceh", "02": "Bali", "03": "Bengkulu", "04": "DKI Jakarta", "05": "Jambi", "07": "Jawa Tengah", "08": "Jawa Timur",
    "10": "DI Yogyakarta", "11": "Kalimantan Barat", "12": "Kalimantan Selatan", "13": "Kalimantan Tengah",
    "14": "Kalimantan Timur", "15": "Lampung", "17": "Nusa Tenggara Barat", "18": "Nusa Tenggara Timur",
    "21": "Sulawesi Tengah", "22": "Sulawesi Tenggara", "24": "Sumatera Barat", "26": "Sumatera Utara", "28": "Maluku",
    "29": "Maluku Utara", "30": "Jawa Barat", "31": "Sulawesi Utara", "32": "Sumatera Selatan", "33": "Banten",
    "34": "Gorontalo", "35": "Kepulauan Bangka Belitung", "36": "Papua", "37": "Riau", "38": "Sulawesi Selatan",
    "39": "Papua Barat", "40": "Kepulauan Riau", "41": "Sulawesi Barat", "42": "Kalimantan Utara", "PD": "Papua Barat Daya",
    "PE": "Papua Pegunungan", "PS": "Papua Selatan", "PT": "Papua Tengah"}
NICK = {"yogyakarta": ["jogja", "yogya"], "mecca": ["mekah", "makkah"], "makkah": ["mekah", "mecca"], "makkahalmukarramah": ["mekah", "mecca"], "medina": ["madinah"]}  # sebutan yang tidak ada di GeoNames
POPULAR = {"5103": {"Canggu", "Seminyak", "Jimbaran", "Nusa Dua"}, "5171": {"Sanur"}}  # desa yang sering dicari, per kode kabupaten
RANK = {"PPLC": 9, "PPLA": 8, "PPLA2": 6, "PPLA3": 3}


def read(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.startswith("#"):
                yield line.rstrip("\n").split("\t")


def keys(row, name, others=True):
    """Kata kunci pencarian: nama, ditambah ejaan lain yang memakai huruf latin biasa."""
    out = [plain(name), plain(row[2])] + NICK.get(plain(name), [])
    if others:
        out += [plain(a) for a in row[3].split(",") if a.isascii() and len(a) > 2]
    return [k for k in dict.fromkeys(out) if k]


def regency(row):
    """Nama resmi kabupaten atau kota. Sebagian tercatat dalam bahasa Inggris, ejaan Indonesianya ada di nama lain."""
    for name in [row[1], *row[3].split(",")]:
        if re.match(r"(Kabupaten|Kota) [A-Z]", name):
            return re.sub(r"^Kota (Kecil|Administrasi) ", "Kota ", name)
    return "Kabupaten " + re.sub(r" Regency$", "", row[1])


def indonesia(folder):
    rows = list(read(folder / "ID/ID.txt"))
    regencies = {(r[10], r[11]): regency(r) for r in rows if r[7] == "ADM2"}
    known = defaultdict(list)  # letak desa yang kabupatennya tercatat, untuk menebak kabupaten sebuah kecamatan
    for r in rows:
        if r[7] in ("PPLA3", "PPLA4", "PPLA2", "PPL") and (r[10], r[11]) in regencies:
            lat, lon = float(r[4]), float(r[5])
            known[round(lat * 5), round(lon * 5)].append((lat, lon, r[10], r[11]))

    def near(r):
        lat, lon = float(r[4]), float(r[5])
        y, x = round(lat * 5), round(lon * 5)
        close = sorted(((p[0] - lat) ** 2 + (p[1] - lon) ** 2, p[3]) for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                       for p in known[y + dy, x + dx] if p[2] == r[10])[:7]
        code, votes = Counter(c for _, c in close).most_common(1)[0] if close else ("", 0)
        return regencies.get((r[10], code), "") if votes >= 6 else ""

    def area(*parts):
        return ", ".join(p for p in parts if p)

    taken = set()
    for r in sorted(rows, key=lambda r: -RANK.get(r[7], 0)):
        city = r[7] in ("PPLC", "PPLA", "PPLA2") or r[7] in ("PPL", "PPLA3", "PPLA4") and int(r[14]) > 0
        city = city or r[7][:3] == "PPL" and r[1] in POPULAR.get(r[11], ())
        if re.match(r"(North|South|East|West|Central) ", r[1]):
            continue  # nama Inggris dari kota yang nama resminya sudah ikut dari daftar kabupaten dan kota
        if not city or r[7] == "PPL" and not r[11] or r[10] not in PROVINCES:
            continue
        inside = regencies.get((r[10], r[11]), "")
        taken.add((plain(r[1]), r[10]))
        if plain(inside) == "kota" + plain(r[1]):
            inside = ""
        yield r[1], keys(r, r[1]), area(inside, PROVINCES[r[10]]), r[4], r[5], int(r[14]) + RANK.get(r[7], 1) * 1000
    for r in rows:
        if r[10] not in PROVINCES:
            continue
        if r[7] == "ADM2":
            name = regencies[r[10], r[11]]
            bare = name.split(" ", 1)[1]
            if name.startswith("Kota") and (plain(bare), r[10]) in taken:
                continue
            label = bare if name.startswith("Kota") else name
            yield label, list(dict.fromkeys([plain(bare), plain(name)])), PROVINCES[r[10]], r[4], r[5], int(r[14]) // 20 + 900
        elif r[7] == "ADM3":
            bare = re.sub(r"^(Kecamatan|Distrik|Kapanewon|Kemantren) ", "", r[1])
            inside = near(r)
            if (plain(bare), r[10]) in taken and plain(inside).endswith(plain(bare)):
                continue
            others = [plain(re.sub(r"^(Kecamatan|Ketjamatan|Distrik|Kapanewon|Kemantren) ", "", a)) for a in r[3].split(",") if a.isascii()]
            yield bare, list(dict.fromkeys([plain(bare), *filter(None, others)])), area(inside, PROVINCES[r[10]]), r[4], r[5], 100


def world(folder):
    codes = sorted({r[8] for r in read(folder / "cities15000/cities15000.txt")} - {"ID"})
    script = "const n=new Intl.DisplayNames('id',{type:'region'});console.log(JSON.stringify(Object.fromEntries(" + json.dumps(codes) + ".map(c=>[c,n.of(c)]))))"
    countries = json.loads(subprocess.run(["node", "-e", script], capture_output=True, check=True).stdout)
    states = {r[0]: r[1] for r in read(folder / "admin1CodesASCII.txt")}
    for r in read(folder / "cities15000/cities15000.txt"):
        if r[8] == "ID" or r[7] == "PPLX":
            continue
        big = int(r[14]) > 500_000 or r[7] == "PPLC"
        state = states.get(f"{r[8]}.{r[10]}", "")
        place = ", ".join(p for p in (state if plain(state) != plain(r[1]) else "", countries[r[8]]) if p)
        yield r[1], keys(r, r[1], others=big), place, r[4], r[5], int(r[14]) // 10


def main():
    folder = Path(sys.argv[1])
    lines = set()
    for name, words, area, lat, lon, weight in [*indonesia(folder), *world(folder)]:
        lines.add(f"{'|'.join(words[:40])}\t{name}\t{area}\t{float(lat):.2f}\t{float(lon):.2f}\t{weight}")
    target = ROOT / "deck/kota.tsv.gz"
    target.write_bytes(gzip.compress("\n".join(sorted(lines)).encode("utf-8"), 9, mtime=0))
    print(f"{len(lines)} tempat, {target.stat().st_size / 1e3:.0f} KB")


if __name__ == "__main__":
    main()
