"""Kendali OBS Studio lewat obs-websocket 5, yang sudah terpasang bersama OBS 28 ke atas."""
import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path

import websockets

CMDS = {"record", "stream", "replay", "scene"}
OFF = "Di OBS, buka Tools > WebSocket Server Settings, lalu nyalakan Enable WebSocket server"


def settings(path=None):
    """Port dan sandi dari pengaturan OBS milik pengguna sendiri, supaya tidak perlu diketik. Tidak pernah dikirim ke HP."""
    path = path or Path(os.environ.get("APPDATA", "")) / "obs-studio/plugin_config/obs-websocket/config.json"
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise OSError("OBS belum pernah dibuka di laptop ini") from None
    if not raw.get("server_enabled"):
        raise OSError(OFF)
    return int(raw.get("server_port", 4455)), str(raw.get("server_password", "")) if raw.get("auth_required", True) else ""


def answer(password, salt, challenge):
    digest = lambda text: base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()  # noqa: E731
    return digest(digest(password + salt) + challenge)


class Obs:
    def __init__(self, read=settings):
        self.read, self.ws, self.n, self.lock = read, None, 0, asyncio.Lock()

    async def _connect(self):
        port, password = await asyncio.to_thread(self.read)
        try:
            self.ws = await websockets.connect(f"ws://127.0.0.1:{port}", open_timeout=2, proxy=None)
            hello = json.loads(await self.ws.recv())["d"]
            login = {"rpcVersion": 1, "eventSubscriptions": 0}
            if "authentication" in hello:
                login["authentication"] = answer(password, **{k: hello["authentication"][k] for k in ("salt", "challenge")})
            await self.ws.send(json.dumps({"op": 1, "d": login}))
            await self.ws.recv()
        except websockets.ConnectionClosed:
            self.ws = None
            raise OSError("OBS menolak sambungan. Tutup lalu buka lagi OBS") from None
        except (OSError, asyncio.TimeoutError, websockets.WebSocketException):
            self.ws = None
            raise OSError("Buka OBS dulu di laptop") from None

    async def request(self, kind, data=None):
        async with self.lock:
            for attempt in (1, 2):
                if self.ws is None:
                    await self._connect()
                self.n += 1
                try:
                    await self.ws.send(json.dumps({"op": 6, "d": {"requestType": kind, "requestId": str(self.n), "requestData": data or {}}}))
                    while True:
                        reply = json.loads(await asyncio.wait_for(self.ws.recv(), 4))
                        if reply["op"] == 7 and reply["d"]["requestId"] == str(self.n):
                            break
                    break
                except (websockets.ConnectionClosed, asyncio.TimeoutError):  # OBS baru ditutup atau dibuka ulang
                    self.ws = None
                    if attempt == 2:
                        raise OSError("OBS tidak merespons") from None
        status = reply["d"]["requestStatus"]
        if not status["result"]:
            raise OSError({501: "Fitur ini belum dinyalakan di OBS", 600: "Scene itu tidak ada di OBS",
                           604: "Replay Buffer belum dinyalakan di OBS"}.get(status["code"], "OBS menolak perintah ini"))
        return reply["d"].get("responseData") or {}

    async def run(self, action):
        cmd = action["cmd"]
        if cmd == "scene":
            await self.request("SetCurrentProgramScene", {"sceneName": action["scene"]})
            return f"Scene {action['scene']}"
        if cmd == "replay":
            await self.request("SaveReplayBuffer")
            return "Replay disimpan"
        on = (await self.request("ToggleRecord" if cmd == "record" else "ToggleStream")).get("outputActive")
        return {"record": ("Rekaman berhenti", "Mulai merekam"), "stream": ("Siaran berhenti", "Siaran dimulai")}[cmd][bool(on)]

    async def scenes(self):
        found = await self.request("GetSceneList")
        return [s["sceneName"] for s in reversed(found["scenes"])]

    async def state(self):
        try:
            return {"record": (await self.request("GetRecordStatus"))["outputActive"],
                    "stream": (await self.request("GetStreamStatus"))["outputActive"],
                    "scene": (await self.request("GetCurrentProgramScene")).get("currentProgramSceneName")}
        except (OSError, KeyError):
            return {}
