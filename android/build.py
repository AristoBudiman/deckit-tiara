"""Membuat dist/DecKit-<versi>.apk tanpa Android Studio maupun Gradle.

Jalankan: .venv\\Scripts\\python android\\build.py
Butuh JDK 17 dan Android SDK (platforms;android-35, build-tools;35.0.1) di ~/android-sdk atau ANDROID_HOME.
Kunci tanda tangan ada di data/android-key.*. Kalau hilang, HP tidak bisa lagi memperbarui aplikasinya.
"""
import os
import secrets
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from deck import __android_version__ as __version__, config as cfg  # noqa: E402
from deck.app import phone_files  # noqa: E402

HERE, WORK = ROOT / "android", ROOT / "dist/android"
SDK = Path(os.environ.get("ANDROID_HOME") or Path.home() / "android-sdk")
TOOLS, JAR = SDK / "build-tools/35.0.1", SDK / "platforms/android-35/android.jar"
LIBS = list((HERE / "libs").glob("*.jar"))
KEY, PASS = ROOT / "data/android-key.jks", ROOT / "data/android-key.txt"


def java(name):
    home = os.environ.get("JAVA_HOME")
    return str(Path(home) / "bin" / name) if home else name


def run(*args):
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True, errors="replace")
    if done.returncode:
        sys.exit(f"{args[0]} gagal:\n{done.stdout}{done.stderr}")
    return done.stdout


def signing_key():
    if KEY.exists() != PASS.exists():
        sys.exit("Kunci tanda tangan tidak lengkap. Pulihkan data/android-key.jks dan data/android-key.txt dari cadangan.")
    if not KEY.exists():
        PASS.write_text(secrets.token_hex(24), encoding="ascii")
        run(java("keytool"), "-genkeypair", "-keystore", KEY, "-storepass:file", PASS, "-alias", "deckit", "-keyalg", "RSA",
            "-keysize", "3072", "-validity", "12000", "-dname", "CN=DecKit")


def main():
    if not JAR.exists():
        sys.exit(f"Android SDK tidak ditemukan di {SDK}")
    shutil.rmtree(WORK, ignore_errors=True)
    assets = WORK / "assets/web"
    names = [line.split(" /", 1)[1] for line in phone_files()]
    icons = [p.relative_to(ROOT / "web").as_posix() for k in ("lucide", "brand") for p in (ROOT / "web/icons" / k).glob("*.svg")]
    for name in [*names, *icons, "icons/deckit-d-192.png"]:  # gambar pribadi tidak ikut
        (assets / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "web" / name, assets / name)
    run(TOOLS / "aapt2", "compile", "--dir", HERE / "res", "-o", WORK / "res.zip")
    run(TOOLS / "aapt2", "link", "-o", WORK / "base.apk", "-I", JAR, "--manifest", HERE / "AndroidManifest.xml",
        "-A", WORK / "assets", "--min-sdk-version", 29, "--target-sdk-version", 35,
        "--version-code", cfg.version_code(__version__), "--version-name", __version__, WORK / "res.zip")
    classes = WORK / "classes"
    run(java("javac"), "-nowarn", "-encoding", "UTF-8", "--release", 8, "-Xlint:-options", "-cp", os.pathsep.join(map(str, [JAR, *LIBS])), "-d", classes,
        *(HERE / "src").rglob("*.java"))
    run(java("java"), "-cp", TOOLS / "lib/d8.jar", "com.android.tools.r8.D8", "--release", "--min-api", 29, "--lib", JAR,
        "--output", WORK, *classes.rglob("*.class"), *LIBS)
    with zipfile.ZipFile(WORK / "base.apk", "a", zipfile.ZIP_DEFLATED) as z:
        z.write(WORK / "classes.dex", "classes.dex")
    run(TOOLS / "zipalign", "-f", 4, WORK / "base.apk", WORK / "aligned.apk")
    signing_key()
    target = ROOT / f"dist/DecKit-{__version__}.apk"
    run(java("java"), "-jar", TOOLS / "lib/apksigner.jar", "sign", "--ks", KEY, "--ks-pass", f"file:{PASS}",
        "--v4-signing-enabled", "false", "--out", target, WORK / "aligned.apk")
    run(java("java"), "-jar", TOOLS / "lib/apksigner.jar", "verify", target)
    shutil.rmtree(WORK)
    print(f"{target} ({target.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
