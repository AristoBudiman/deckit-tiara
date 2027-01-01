"""Alamat pairing dan jembatan USB (adb reverse)."""
import asyncio
import hmac
import ipaddress
import os
import shutil
import socket
import subprocess
from pathlib import Path

import psutil

from .config import ROOT

TAILNET = ipaddress.ip_network("100.64.0.0/10")


def lan_ip():
    """IP dari rute default. connect() pada UDP tidak mengirim paket apa pun."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            ip = s.getsockname()[0]
        except OSError:
            return None
    return None if ip.startswith("127.") else ip


def sign(token, text):
    return hmac.new(token.encode(), text.encode(), "sha256").hexdigest()


async def beacon_loop(port, token):
    """Umumkan alamat laptop di Wi-Fi supaya aplikasi HP menemukannya lagi walau alamatnya berubah.

    Tandanya hanya bisa dihitung oleh pemegang token dan terikat pada alamat ini. Tokennya sendiri tidak pernah dikirim.
    """
    while True:
        ip = lan_ip()
        if ip:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                    s.bind((ip, 0))
                    s.sendto(f"deckit1 {port} {sign(token, f'deckit-beacon:{ip}:{port}')}".encode(), ("255.255.255.255", 5577))
            except OSError:
                pass  # jaringan sedang berganti
        await asyncio.sleep(3)


def tailscale_ip():
    for name, addrs in psutil.net_if_addrs().items():
        if "tailscale" in name.lower():
            for a in addrs:
                if a.family == socket.AF_INET and ipaddress.ip_address(a.address) in TAILNET:
                    return a.address
    return None


def find_adb():
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    for c in (ROOT / "tools/platform-tools/adb.exe", local / "Microsoft/WinGet/Links/adb.exe",
              local / "Android/Sdk/platform-tools/adb.exe"):
        if c.exists():
            return str(c)
    # Paket winget memakai PATH, yang baru terbaca setelah login ulang.
    for c in (local / "Microsoft/WinGet/Packages").glob("Google.PlatformTools_*/platform-tools/adb.exe"):
        return str(c)
    return shutil.which("adb")


def parse_devices(text):
    out = {}
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            out[parts[0]] = parts[1]
    return out


class UsbBridge:
    """Memasang ulang adb reverse setiap kali HP dicolok."""

    def __init__(self, port):
        self.port = port
        self.status = "no_adb"  # no_adb | none | unauthorized | ready | error
        self.devices = []

    def _adb(self, *args):
        return subprocess.run([self.adb, *args], capture_output=True, text=True, timeout=15,
                              creationflags=subprocess.CREATE_NO_WINDOW)

    def refresh(self):
        self.adb = find_adb()
        if not self.adb:
            self.status, self.devices = "no_adb", []
            return
        found = parse_devices(self._adb("devices").stdout)
        ready = []
        for serial in (s for s, st in found.items() if st == "device"):
            rule = f"tcp:{self.port}"
            if rule in self._adb("-s", serial, "reverse", "--list").stdout.split():
                ready.append(serial)
            elif self._adb("-s", serial, "reverse", rule, rule).returncode == 0:
                ready.append(serial)
        self.devices = ready
        if ready:
            self.status = "ready"
        elif "unauthorized" in found.values():
            self.status = "unauthorized"
        else:
            self.status = "error" if "device" in found.values() else "none"

    def open_on_phone(self, token):
        if not self.devices:
            raise OSError("HP belum tersambung lewat USB")
        url = f"http://localhost:{self.port}/#t={token}"
        done = self._adb("-s", self.devices[0], "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", f"'{url}'")
        if done.returncode:
            raise OSError("HP menolak membuka browser")

    async def loop(self):
        while True:
            try:
                await asyncio.to_thread(self.refresh)
            except (OSError, subprocess.SubprocessError):
                self.status, self.devices = "error", []
            await asyncio.sleep(4)
