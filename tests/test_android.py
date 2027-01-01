"""Inti sambungan aplikasi Android (Link.java) dijalankan di Java biasa melawan server DecKit sungguhan."""
import json
import os
import queue
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from deck import app as appmod, config as cfg, net

ROOT, TOKEN = Path(__file__).resolve().parent.parent, "k" * 32
ZXING = next((ROOT / "android/libs").glob("*.jar"))
HOME = os.environ.get("JAVA_HOME")
JAVAC, JAVA = (shutil.which(n, path=str(Path(HOME) / "bin") if HOME else None) for n in ("javac", "java"))
pytestmark = pytest.mark.skipif(not JAVAC, reason="JDK tidak terpasang")
RAW = {"pages": [{"name": "Tab é😀", "buttons": [{"label": "Teks", "action": {"type": "clip"}}]}]}


@pytest.fixture(scope="session")
def classes(tmp_path_factory):
    out = tmp_path_factory.mktemp("classes")
    subprocess.run([JAVAC, "-encoding", "UTF-8", "-cp", ZXING, "-d", out, *(ROOT / f"android/src/app/deckit/remote/{n}.java" for n in ("Link", "QrReader")),
                    ROOT / "tests/java/LinkTest.java"], check=True)
    return out


class Laptop:
    def __init__(self, token=TOKEN, port=0):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", port))
        self.port = self.sock.getsockname()[1]
        self.app = appmod.create_app(cfg.Config(RAW), token, background=False)
        self.server = uvicorn.Server(uvicorn.Config(self.app, log_config=None, timeout_graceful_shutdown=1))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.sock]}, daemon=True)
        self.thread.start()
        while not self.server.started:
            time.sleep(0.02)

    @property
    def address(self):
        return f"127.0.0.1:{self.port}"

    def off(self):
        self.server.should_exit = True
        self.thread.join(5)
        self.sock.close()


@pytest.fixture
def laptop():
    x = Laptop()
    yield x
    x.off()


@pytest.fixture
def phone(classes, tmp_path):
    started = []

    class Phone:
        def __init__(self, token=TOKEN, known=""):
            self.p = subprocess.Popen([JAVA, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", f"{classes}{os.pathsep}{ZXING}", "app.deckit.remote.LinkTest", tmp_path / "web", token, known],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
            self.lines = queue.Queue()
            threading.Thread(target=lambda: [self.lines.put(x.rstrip("\n")) for x in self.p.stdout], daemon=True).start()
            started.append(self.p)

        def do(self, text):
            self.p.stdin.write(text + "\n")
            self.p.stdin.flush()

        def wait(self, start, seconds=8):
            end = time.monotonic() + seconds
            while (left := end - time.monotonic()) > 0:
                try:
                    line = self.lines.get(timeout=left)
                except queue.Empty:
                    break
                if line.startswith(start):
                    return line[len(start):].strip()
            raise AssertionError(f"tidak ada '{start}'")

        def connect(self):
            self.do("start")
            self.wait("reload")  # tampilan diunduh lebih dulu
            self.do("start")
            self.wait("open")
            return json.loads(self.wait("message"))

        def silent(self, start, seconds):
            with pytest.raises(AssertionError):
                self.wait(start, seconds)
    yield Phone
    for p in started:
        p.kill()


def test_connects_and_keeps_screen_for_when_laptop_is_off(laptop, phone, monkeypatch, tmp_path):
    (tmp_path / "icons").mkdir()
    box = []
    monkeypatch.setattr(appmod.clipboard, "write", box.append)
    a = phone(known=laptop.address)
    assert a.connect()["pages"][0]["name"] == "Tab é😀"
    for text in ("halo é😀", "x" * 19_000):  # bingkai pendek dan panjang
        a.do("send " + json.dumps({"t": "clip_send", "text": text, "n": 1}, ensure_ascii=False))
        assert json.loads(a.wait("message"))["ok"] and box[-1] == text
    laptop.off()
    a.wait("closed")
    a.do("page /index.html")
    assert int(a.wait("page")) == len((ROOT / "web/index.html").read_bytes())
    a.do("page /edit.html")
    assert a.wait("page") == "null"
    a.do("start")  # laptop mati: menunggu, lalu tersambung sendiri saat menyala
    a.silent("open", 1)
    again = Laptop(port=laptop.port)
    try:
        a.wait("open")
    finally:
        again.off()


def test_token_never_goes_to_another_laptop(phone):
    seen = []
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()

        def fake():
            while True:
                try:
                    c, _ = s.accept()
                except OSError:
                    return
                with c:
                    seen.append(c.recv(4096))
                    c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 66\r\n\r\n" + b"0" * 64 + b"\n0")
        threading.Thread(target=fake, daemon=True).start()
        a = phone(known=f"127.0.0.1:{s.getsockname()[1]}")
        a.do("start")
        a.silent("open", 3)
    assert seen and all(TOKEN.encode() not in x and b"/ws" not in x for x in seen)


def test_finds_laptop_again_from_its_announcement(laptop, phone):
    a = phone(known="127.0.0.1:9")  # alamat lama
    a.do("start")
    a.do(f"beacon 127.0.0.1 deckit1 {laptop.port} {net.sign('z' * 32, f'deckit-beacon:{laptop.address}')}")
    a.silent("addresses", 1)  # bukan laptop pengguna
    a.do(f"beacon 127.0.0.1 deckit1 {laptop.port} {net.sign(TOKEN, f'deckit-beacon:{laptop.address}')}")
    assert laptop.address in a.wait("addresses")
    a.wait("reload")


def test_listens_for_real_packets(phone):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    a = phone()
    a.do(f"listen {port}")
    a.wait("listening")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(b"sampah", ("127.0.0.1", port))
        s.sendto(b"deckit1 5577 abc", ("127.0.0.1", port))
    assert a.wait("heard") == "127.0.0.1:5577"


def test_pairing_and_update_download(laptop, phone, monkeypatch, tmp_path):
    file = tmp_path / "DecKit-1.2.3.apk"
    file.write_bytes(b"isi apk")
    monkeypatch.setattr(cfg, "apk", lambda: (file, 10203))
    a = phone(token="")
    a.do("apk")
    assert a.wait("apk") == "null"
    a.do(f"pair {TOKEN} {laptop.address}")
    a.wait("paired")
    a.do("start")
    assert a.wait("info") == "10203"
    a.wait("reload")
    a.do("start")
    a.wait("open")
    a.do("apk")
    assert a.wait("apk") == "isi apk"


def test_new_app_claims_only_when_invited(laptop, phone):
    a = phone(token="")
    a.do(f"claim {laptop.address}")
    assert a.wait("claim") == "null"
    laptop.app.state.deck.invites["127.0.0.1"] = time.monotonic() + 5
    a.do(f"claim {laptop.address}")
    assert a.wait("claim") == TOKEN
    a.do(f"claim {laptop.address}")  # hanya sekali
    assert a.wait("claim") == "null"


def test_camera_reads_the_laptops_qr(phone, tmp_path):
    import io
    import random

    import segno
    from PIL import Image, ImageFilter

    def photo(text, angle, scale, turn=0):
        """QR di layar laptop seperti terlihat kamera: miring, buram, berbintik, dan latar abu-abu."""
        buf = io.BytesIO()
        segno.make(text, error="m").save(buf, kind="png", border=2, scale=8)
        qr = Image.open(buf).convert("L")
        w, h = qr.size
        qr = qr.transform((w, h), Image.Transform.QUAD, (0, 0, w * .04, h, w, h * .97, w * .97, h * .03), fillcolor=255)
        qr = qr.resize((int(w * scale), int(h * scale))).rotate(angle, expand=True, fillcolor=120)
        scene = Image.new("L", (1280, 720), 120)
        scene.paste(qr, ((1280 - qr.width) // 2 + 90, (720 - qr.height) // 2 - 30))
        scene = scene.rotate(turn).filter(ImageFilter.GaussianBlur(1.2))
        rnd = random.Random(1)
        return bytes(max(0, min(255, int(p * .8 + 20 + rnd.gauss(0, 8)))) for p in scene.tobytes()) + bytes([128]) * (1280 * 360)

    a, link = phone(), f"http://192.168.100.20:5577/#t={TOKEN}"
    for n, (text, shot, want) in enumerate([
            (link, (0, 1.2), f"192.168.100.20:5577 {TOKEN}"), (link, (12, 1), f"192.168.100.20:5577 {TOKEN}"),
            (link, (-20, .8, 180), f"192.168.100.20:5577 {TOKEN}"), ("https://example.com", (5, 1.2), "lain"),
            (f"http://jahat.example:80/#t={TOKEN}", (0, 1), "lain")]):
        file = tmp_path / f"{n}.raw"
        file.write_bytes(photo(text, *shot))
        a.do(f"qr 1280 720 {file}")
        assert a.wait("qr") == want, n
    file.write_bytes(bytes([90]) * (1280 * 1080))
    a.do(f"qr 1280 720 {file}")
    assert a.wait("qr") == "null"
