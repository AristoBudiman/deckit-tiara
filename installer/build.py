"""Membuat dist/DecKit-Setup.exe: Python bawaan, pustaka, dan aplikasinya dalam satu pemasang.

Jalankan: .venv\\Scripts\\python installer\\build.py [--gratis]
Modul Pro diambil dari ../tiara-pro bila folder itu ada. Tanpa folder itu, atau dengan --gratis, hasilnya versi gratis saja.
Memakai kompiler C# bawaan Windows. Susunan pribadi, token, dan gambar milik pembuat game tidak ikut.
"""
import re
import shutil
import subprocess
import sys
import zipfile
from importlib import metadata
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from deck import __android_version__, __version__, chrome, config as cfg  # noqa: E402

DIST, HERE = ROOT / "dist", Path(__file__).resolve().parent
STAGE, WORK = DIST / "stage", DIST / "work"
APP = ("deck/", "web/", "templates/", "installer/firewall.ps1")
TEXT = (".py", ".js", ".css", ".html", ".json", ".ps1", ".webmanifest")
NO_LIB = {"test", "tests", "idlelib", "tkinter", "turtledemo", "ensurepip", "venv", "lib2to3", "pydoc_data", "site-packages",
          "__pycache__"}
PUBLISHER = "Tiara"
PRO = ROOT.parent / "tiara-pro/deckit/deck_pro"
FRAMEWORK = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319")


def app_files():
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                         capture_output=True, check=True).stdout.decode("utf-8")
    return [n for n in sorted(set(out.split("\0"))) if n.startswith(APP) and (ROOT / n).is_file()]


def check_private(names):
    """Nama akun browser dan nama pengguna Windows pembuatnya tidak boleh ikut terbawa."""
    words = {w for names_ in chrome.all_profiles().values() for w in names_.values()} | {Path.home().name}
    words = {w.lower() for w in words if len(w) > 4 and w.lower() != PUBLISHER.lower() and not re.fullmatch(r"(profile|person|orang) \d+|default", w, re.I)}
    # Yang memang sengaja diterbitkan: alamat repo dan tautan di deck/tautan.json, hanya persis sama.
    public = {"github.com/aristobudiman/deckit-tiara", *(v.lower() for v in cfg.links().values())}
    for name in names:
        if name.endswith(TEXT):
            text = (ROOT / name).read_text(encoding="utf-8").lower()
            for address in public:
                text = text.replace(address, "")
            if any(w in text for w in words):
                sys.exit(f"Dibatalkan: {name} memuat data pribadi")


def packages():
    """Paket di requirements.txt beserta semua yang dibutuhkannya."""
    todo = [re.match(r"[\w.-]+", line)[0] for line in (ROOT / "requirements.txt").read_text().splitlines() if line.strip()]
    found = {}
    while todo:
        name = re.sub(r"[-_.]+", "-", todo.pop()).lower()
        if name in found:
            continue
        found[name] = metadata.distribution(name)
        for need in found[name].requires or []:
            rule = need.partition(";")[2]
            if "extra" in rule or re.search(r"python_version\s*<|platform_system\s*!=|sys_platform\s*(!=|==\s*.(linux|darwin))", rule):
                continue
            todo.append(re.match(r"[\w.-]+", need)[0])
    return found.values()


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def stage():
    shutil.rmtree(STAGE, ignore_errors=True)
    names = app_files()
    check_private(names)
    for name in names:
        copy(ROOT / name, STAGE / "app" / name)
    if PRO.is_dir() and "--gratis" not in sys.argv:
        for file in PRO.rglob("*"):
            if file.suffix in (".py", ".css", ".js") and "__pycache__" not in file.parts:
                copy(file, STAGE / "app/deck_pro" / file.relative_to(PRO))
    for dist in packages():
        for file in dist.files:
            if ".." not in file.parts and "__pycache__" not in file.parts and not {"test", "tests"} & set(file.parts[:-1]) and file.suffix != ".pyi":
                copy(dist.locate_file(file), STAGE / "app/packages" / file)
    apk = DIST / f"DecKit-{__android_version__}.apk"
    if not apk.exists():
        sys.exit("Buat aplikasi Android dulu: .venv\\Scripts\\python android\\build.py")
    copy(apk, STAGE / "app/apk" / apk.name)
    base, runtime = Path(sys.base_prefix), STAGE / "runtime"
    dll = f"python{sys.version_info.major}{sys.version_info.minor}"
    for name in (f"{dll}.dll", "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        copy(base / name, runtime / name)
    for file in (base / "DLLs").iterdir():
        if file.suffix in (".pyd", ".dll") and not re.match(r"_test|_ctypes_test|_tkinter|tcl|tk|xx", file.name):
            copy(file, runtime / "DLLs" / file.name)
    for file in (base / "Lib").rglob("*.py"):
        inside = file.relative_to(base / "Lib")
        if not NO_LIB & set(inside.parts):
            copy(file, runtime / "Lib" / inside)
    (runtime / f"{dll}._pth").write_text("Lib\nDLLs\n..\\app\n..\\app\\packages\n", encoding="ascii")
    copy(base / "LICENSE.txt", STAGE / "licenses/Python.txt")
    for file in (HERE / "licenses").glob("*"):
        copy(file, STAGE / "licenses" / file.name)


def compile_(source, target, *refs, resource=None):
    info = WORK / "Info.cs"
    info.write_text("using System.Reflection;\n" + "".join(f'[assembly: {k}("{v}")]\n' for k, v in {
        "AssemblyTitle": "DecKit", "AssemblyProduct": "DecKit", "AssemblyCompany": PUBLISHER,
        "AssemblyVersion": f"{__version__}.0", "AssemblyFileVersion": f"{__version__}.0"}.items()), encoding="utf-8")
    libs = [f"/r:{r}" for r in refs]
    if resource:
        libs.append(f"/resource:{resource},payload.zip")
    done = subprocess.run([FRAMEWORK / "csc.exe", "/nologo", "/codepage:65001", "/target:winexe", "/platform:x64", "/optimize+",
                           f"/lib:{FRAMEWORK / 'WPF'}", f"/win32icon:{WORK / 'deckit.ico'}", f"/win32manifest:{HERE / 'app.manifest'}",
                           f"/out:{target}", *libs, info, HERE / source], capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stdout)


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    Image.open(ROOT / "web/icons/deckit-d-512.png").save(WORK / "deckit.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    stage()
    setup = ("WindowsBase.dll", "PresentationCore.dll", "PresentationFramework.dll", "System.Xaml.dll",
             "System.IO.Compression.dll", "System.IO.Compression.FileSystem.dll", "Microsoft.CSharp.dll")
    compile_("Launcher.cs", STAGE / "DecKit.exe", "System.Windows.Forms.dll")
    compile_("Setup.cs", STAGE / "Uninstall.exe", *setup)
    payload = WORK / "payload.zip"
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for file in sorted(STAGE.rglob("*")):
            if file.is_file():
                z.write(file, file.relative_to(STAGE).as_posix())
    target = DIST / "DecKit-Setup.exe"
    compile_("Setup.cs", target, *setup, resource=payload)
    print(f"{target} ({target.stat().st_size / 1e6:.1f} MB), versi {__version__}, {"dengan modul Pro" if (STAGE / "app/deck_pro").exists() else "gratis saja"}")


if __name__ == "__main__":
    main()
