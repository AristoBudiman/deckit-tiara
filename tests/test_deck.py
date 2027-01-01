import asyncio
import json
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from deck import actions, app as appmod, chrome, config as cfg, inputs, net, platform, templates
from deck.media import live_position

TOKEN = "t" * 32
RAW = {"game_guard": ["Game.exe"], "pages": [{"name": "A", "buttons": [
    {"label": "Web", "action": {"type": "url", "url": "https://example.com"}},
    {"label": "Off", "action": {"type": "system", "cmd": "shutdown"}},
    {"label": "Key", "action": {"type": "hotkey", "keys": "ctrl+a"}},
    {"label": "Multi", "action": {"type": "multi", "steps": [{"type": "system", "cmd": "restart"}]}},
    {"label": "Trackpad", "action": {"type": "trackpad"}},
]}]}


@pytest.fixture
def client(monkeypatch):
    calls = []
    monkeypatch.setattr(actions, "_open", lambda t, *a: calls.append(("open", t)))
    monkeypatch.setattr(actions, "system", lambda c: calls.append(("system", c)) or "ok")
    monkeypatch.setattr(inputs, "send_hotkey", lambda k: calls.append(("hotkey", k)))
    monkeypatch.setattr(inputs, "pointer", lambda *a: calls.append(("pointer", *a)))
    monkeypatch.setattr(actions, "running_processes", lambda: {"explorer.exe"})
    with TestClient(appmod.create_app(cfg.Config(RAW), TOKEN, background=False)) as c:
        c.calls = calls
        yield c


def ask(ws, **msg):
    ws.send_json({"n": 1, **msg})
    return ws.receive_json()


def login(ws, token=TOKEN):
    ws.send_json({"t": "auth", "token": token})
    return ws.receive_json()


def test_press_and_config_hides_commands(client):
    with client.websocket_connect("/ws") as ws:
        conf = login(ws)
        assert "example.com" not in json.dumps(conf)
        assert ask(ws, t="press", id="0-0")["ok"]
    assert client.calls == [("open", "https://example.com")]


@pytest.mark.parametrize("bid", ["0-1", "0-3"])
def test_dangerous_needs_confirmation(client, bid):
    with client.websocket_connect("/ws") as ws:
        login(ws)
        assert not ask(ws, t="press", id=bid)["ok"]
        assert not ask(ws, t="press", id=bid, confirmed="yes")["ok"]
        assert client.calls == []
        r = ask(ws, t="press", id=bid, confirmed=True)
        assert r["ok"] and r["countdown"] == 10


def test_hotkey_blocked_while_game_runs(client, monkeypatch):
    with client.websocket_connect("/ws") as ws:
        login(ws)
        assert ask(ws, t="press", id="0-2")["ok"]
        monkeypatch.setattr(actions, "running_processes", lambda: {"game.exe"})
        r = ask(ws, t="press", id="0-2")
        assert not r["ok"] and "diblokir" in r["msg"]
    assert client.calls == [("hotkey", "ctrl+a")]


@pytest.mark.parametrize("msg", [
    {"t": "press", "id": "9-9"}, {"t": "press", "id": ["x"]}, {"t": "press"}, {"t": "volume", "v": 101},
    {"t": "volume", "v": "50"}, {"t": "volume", "v": True}, {"t": "volume", "v": float("nan")},
    {"t": "media", "cmd": "rm"}, {"t": "zzz"}])
def test_bad_messages_rejected(client, msg):
    with client.websocket_connect("/ws") as ws:
        login(ws)
        assert ask(ws, **msg)["ok"] is False
    assert client.calls == []


def closes_with(client, code, first, **kw):
    with client.websocket_connect("/ws", **kw) as ws:
        ws.send_text(first)
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code == code


@pytest.mark.parametrize("first", ['{"token":"x"}', '{"token":"\\u00e9"}', "[]", "bukan json", "{}"])
def test_bad_auth(client, first):
    closes_with(client, 4401, first)


def test_lockout_after_repeated_failures(client):
    for _ in range(appmod.MAX_FAILS):
        closes_with(client, 4401, "{}")
    with client.websocket_connect("/ws") as ws, pytest.raises(WebSocketDisconnect) as e:
        ws.receive_json()
    assert e.value.code == 4429


def test_foreign_origin_rejected(client):
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws", headers={"origin": "https://evil.test"}):
        pass


def test_pair_api_needs_token(client):
    assert client.get("/api/pair").status_code == 401
    assert client.post("/api/usb-open").status_code == 401
    assert "targets" in client.get("/api/pair", headers={"Authorization": f"Bearer {TOKEN}"}).json()


def test_private_files_not_served(client):
    for p in ("/config.json", "/data/token.txt", "/../config.json", "/%2e%2e/config.json", "/..%5cconfig.json"):
        assert client.get(p).status_code == 404


def test_config_reload_keeps_last_valid(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps(RAW), encoding="utf-8")

    async def go():
        deck = appmod.Deck(cfg.load(path), TOKEN)
        task = asyncio.create_task(deck.config_loop(path))
        await asyncio.sleep(.1)
        path.write_text("{rusak", encoding="utf-8")
        await asyncio.sleep(1.3)
        assert "baris 1" in deck.config_error and deck.conf.pages[0]["name"] == "A"
        path.write_text(json.dumps({"pages": [{"name": "Baru", "buttons": []}]}), encoding="utf-8")
        await asyncio.sleep(1.3)
        assert deck.config_error is None and deck.conf.pages[0]["name"] == "Baru"
        task.cancel()
    asyncio.run(go())


@pytest.mark.parametrize("action", [
    {"type": "shell", "cmd": "x"}, {"type": "app"}, {"type": "url", "url": "C:\\x.exe"}, {"type": "hotkey", "keys": "ctrl+zz"},
    {"type": "system", "cmd": "format"}, {"type": "multi", "steps": [{"type": "multi", "steps": [{"type": "mic"}]}]}, None])
def test_invalid_actions(action):
    with pytest.raises(cfg.ConfigError):
        cfg.Config({"pages": [{"name": "A", "buttons": [{"label": "x", "action": action}]}]})


@pytest.mark.skipif(not cfg.CONFIG_PATH.exists(), reason="belum ada susunan pribadi")
def test_real_config_and_icons():
    conf = cfg.load()
    for item in [b for p in conf.pages for b in p["buttons"]] + conf.pages:
        icon = item["icon"]
        if not re.fullmatch(r"(brand:|img:)?[a-z0-9-]+", icon):
            continue  # emoji atau teks, misalnya "beIN"
        if icon.startswith("img:"):
            path = cfg.IMAGES / f"{icon[4:]}.png"
        else:
            path = cfg.ROOT / "web/icons" / (f"brand/{icon[6:]}.svg" if icon.startswith("brand:") else f"lucide/{icon}.svg")
        assert path.exists(), icon


def test_usb_bridge_states(monkeypatch):
    usb, log = net.UsbBridge(5000), []
    listing = {"v": ""}

    def fake(*a):
        log.append(a)
        out = "List of devices attached\n" + listing["v"] if a == ("devices",) else ""
        return subprocess.CompletedProcess(a, 0, out, "")
    monkeypatch.setattr(net, "find_adb", lambda: None)
    usb.refresh()
    assert usb.status == "no_adb"
    monkeypatch.setattr(net, "find_adb", lambda: "adb")
    monkeypatch.setattr(usb, "_adb", fake)
    for text, status in (("", "none"), ("ABC\tunauthorized\n", "unauthorized"), ("ABC\tdevice\n", "ready")):
        listing["v"] = text
        usb.refresh()
        assert usb.status == status
    assert ("-s", "ABC", "reverse", "tcp:5000", "tcp:5000") in log


def test_missing_task_falls_back(monkeypatch):
    opened = []
    monkeypatch.setattr(actions, "launch_app", lambda a: opened.append(a["path"]))
    name = f"TidakAda{time.time_ns()}"
    assert "UAC" in actions.run_task({"task": name, "fallback": "x.exe"})
    assert opened == ["x.exe"]
    with pytest.raises(actions.ActionError):
        actions.run_task({"task": name})


@pytest.mark.parametrize("app_id,title,titles,name", [
    ("Chrome", "Lagu", ["Lagu - YouTube - Google Chrome"], "YouTube"),
    ("Chrome", "Lagu", ["YouTube Music - Google Chrome"], "YouTube Music"),
    ("Chrome", "Review Netflix", ["Review Netflix - YouTube - Google Chrome"], "YouTube"),
    ("Chrome", "Ep 1", ["Gmail - Google Chrome", "Ep 1 - Bstation - Google Chrome", "Netflix"], "Bstation"),
    ("Chrome", "Ep 23 - Bstation", ["Ep 23 - Bstation - Google Chrome", "Musik - YouTube - Google Chrome"], "Bstation"),
    ("Chrome", "Ep 23 - Bstation", ["Gmail - Google Chrome"], "Bstation"),
    ("Chrome", "Review - Netflix", ["Review - Netflix - YouTube - Google Chrome"], "YouTube"),
    ("SpotifyAB.SpotifyMusic!Spotify", "Lagu", ["YouTube"], "Spotify"),
    ("LainLagi", "x", ["YouTube"], "Video")])
def test_platform_detection(app_id, title, titles, name):
    assert platform.detect(app_id, title, titles)[0] == name


def test_platform_hidden_tab():
    assert platform.detect("Chrome", "Lagu", ["Gmail - Google Chrome"]) is None


def test_live_position():
    assert live_position(10, 100, 5, True) == 15
    assert live_position(10, 100, 5, False) == 10
    assert live_position(98, 100, 5, True) == 100
    assert live_position(10, 100, 5, True, 2.0) == 20


def test_trackpad_moves_scrolls_and_clicks_once(client):
    with client.websocket_connect("/ws") as ws:
        login(ws)
        assert ask(ws, t="press", id="0-4")["ok"]
        assert ask(ws, t="pad", dx=5, dy=-3.6)["ok"]
        assert ask(ws, t="pad", scroll=-120)["ok"]
        assert ask(ws, t="pad", click="right")["ok"]
    assert client.calls == [("pointer", 5, -3, 0, None), ("pointer", 0, 0, -120, None), ("pointer", 0, 0, 0, "right")]


def test_trackpad_blocked_while_game_runs(client, monkeypatch):
    monkeypatch.setattr(actions, "running_processes", lambda: {"game.exe"})
    with client.websocket_connect("/ws") as ws:
        login(ws)
        assert not ask(ws, t="pad", dx=5)["ok"]
        assert not ask(ws, t="pad", click="left")["ok"]
    assert client.calls == []


@pytest.mark.parametrize("bad", [{"dx": "5"}, {"dx": True}, {"dy": 1e9}, {"click": "double"}, {"scroll": None}])
def test_trackpad_rejects_bad_values(client, bad):
    with client.websocket_connect("/ws") as ws:
        login(ws)
        assert not ask(ws, t="pad", **bad)["ok"]
    assert client.calls == []


def test_chrome_account_names(tmp_path):
    state = tmp_path / "Local State"
    state.write_text('{"profile": {"info_cache": {"Profile 1": {"name": "Pribadi"}}}}', encoding="utf-8")
    names = {"chrome": chrome.profiles(state)}
    app = {"type": "app", "path": "C:/x/chrome.exe"}
    assert chrome.account({**app, "args": '--profile-directory="Profile 1" https://a.b'}, names) == "Pribadi"
    assert chrome.account({**app, "args": "--profile-directory=Default https://a.b"}, names) == "Default"
    assert chrome.account({"type": "url", "url": "https://a.b"}, names) == ""
    assert chrome.profiles(tmp_path / "tidak-ada") == {}


LOCAL = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def editor(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({**RAW, "port": 6000}), encoding="utf-8")
    monkeypatch.setattr(cfg, "CONFIG_PATH", path)
    monkeypatch.setattr(cfg, "DATA", tmp_path / "data")
    monkeypatch.setattr(cfg, "ICONS", tmp_path / "data/icons")
    monkeypatch.setattr(actions, "running_processes", lambda: {"explorer.exe"})
    app = appmod.create_app(cfg.load(path), TOKEN, background=False)
    with TestClient(app, client=("127.0.0.1", 1)) as c:
        c.app_, c.path = app, path
        yield c


def test_editor_only_from_this_laptop(editor):
    with TestClient(editor.app_, client=("192.168.1.9", 1)) as phone:
        for method, url in (("GET", "/api/edit"), ("PUT", "/api/edit"), ("GET", "/api/edit/apps"),
                            ("GET", "/api/edit/template/media"), ("POST", "/api/edit/image"),
                            ("POST", "/api/edit/app-icon")):
            assert phone.request(method, url, headers=LOCAL).status_code == 403
            assert editor.request(method, url).status_code == 401


def test_editor_saves_and_updates_phone(editor):
    data = editor.get("/api/edit", headers=LOCAL).json()
    pages = [{"name": "Baru", "icon": "house", "buttons": [
        {"label": "Folder", "action": {"type": "folder", "buttons": [
            {"label": "Isi", "action": {"type": "volume", "cmd": "up"}}]}}]}]
    with editor.websocket_connect("/ws") as ws:
        login(ws)
        r = editor.put("/api/edit", headers=LOCAL, json={"version": data["version"], "pages": pages, "guard": ["X.exe"]})
        assert r.status_code == 200
        assert ws.receive_json()["pages"][0]["buttons"][0]["buttons"][0]["id"] == "0-0-0"
    saved = json.loads(editor.path.read_text(encoding="utf-8"))
    assert saved["port"] == 6000 and saved["pages"] == pages and saved["game_guard"] == ["X.exe"]
    assert len(list((cfg.DATA / "backup").glob("*.json"))) == 1
    stale = editor.put("/api/edit", headers=LOCAL, json={"version": data["version"], "pages": pages, "guard": []})
    assert stale.status_code == 409


@pytest.mark.parametrize("pages", [None, [], "x", [{"name": "A", "buttons": [{"label": "x"}]}], [{"name": ""}], [5],
                                   [{"name": "A", "buttons": [{"label": "x", "action": {"type": "url", "url": 5}}]}],
                                   [{"name": "A", "buttons": 5}], [{"name": "A", "apps": [1]}]])
def test_editor_rejects_invalid(editor, pages):
    before = editor.path.read_text(encoding="utf-8")
    version = editor.get("/api/edit", headers=LOCAL).json()["version"]
    assert editor.put("/api/edit", headers=LOCAL, json={"version": version, "pages": pages}).status_code == 422
    assert editor.path.read_text(encoding="utf-8") == before


def test_editor_images(editor):
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), "red").save(buf, "JPEG")
    icon = editor.post("/api/edit/image", headers=LOCAL, content=buf.getvalue()).json()["icon"]
    assert (cfg.ICONS / f"{icon[5:]}.png").exists()
    assert editor.post("/api/edit/image", headers=LOCAL, content=b"<svg onload=x>").status_code == 422
    for path in (r"\\server\x\a.exe", "D:\\tidak-ada.exe", 5, None):
        assert editor.post("/api/edit/app-icon", headers=LOCAL, json={"path": path}).status_code == 422


def test_url_opens_in_chosen_account(monkeypatch):
    opened = []
    monkeypatch.setattr(actions, "_open", lambda *a: opened.append(a[:2]))
    monkeypatch.setattr(actions.chrome, "executable", lambda b: __file__)
    actions.open_url({"type": "url", "url": "https://youtube.com/", "profile": "Profile 1"})
    assert opened == [(__file__, '--profile-directory="Profile 1" "https://youtube.com/"')]


@pytest.mark.parametrize("change", [{"url": 'https://a.b" --load-extension=x'}, {"url": "https://a.b --x"},
                                    {"url": "file:///c:/x"}, {"profile": 'x" --y'}, {"browser": "cmd"}])
def test_account_url_cannot_add_arguments(change):
    action = {"type": "url", "url": "https://a.b", "profile": "Default", **change}
    with pytest.raises(cfg.ConfigError):
        cfg.Config({"pages": [{"name": "A", "buttons": [{"label": "x", "action": action}]}]})


def test_places_where_actions_are_not_allowed():
    folder = {"type": "folder", "buttons": []}
    for btn in ({"action": {"type": "folder", "buttons": [{"label": "x", "action": folder}]}},
                {"action": {"type": "mic"}, "hold": folder},
                {"action": {"type": "multi", "steps": [folder]}}):
        with pytest.raises(cfg.ConfigError):
            cfg.Config({"pages": [{"name": "A", "buttons": [{"label": "x", **btn}]}]})


def test_hold_action_and_stale_layout(monkeypatch):
    calls = []
    monkeypatch.setattr(actions, "system", lambda c: calls.append(c) or "ok")
    monkeypatch.setattr(actions, "running_processes", lambda: set())
    conf = cfg.Config({"pages": [{"name": "A", "buttons": [
        {"label": "x", "action": {"type": "system", "cmd": "lock"}, "hold": {"type": "system", "cmd": "shutdown"}},
        {"label": "y", "action": {"type": "system", "cmd": "lock"}}]}]})
    with TestClient(appmod.create_app(conf, TOKEN, background=False)) as c, c.websocket_connect("/ws") as ws:
        rev = login(ws)["rev"]
        assert ask(ws, t="press", id="0-0", rev=rev)["ok"]
        assert not ask(ws, t="press", id="0-0", hold=True)["ok"]  # mematikan PC tetap butuh konfirmasi
        assert ask(ws, t="press", id="0-0", hold=True, confirmed=True)["ok"]
        assert not ask(ws, t="press", id="0-1", hold=True)["ok"]
        assert not ask(ws, t="press", id="0-0", rev="lama")["ok"]
    assert calls == ["lock", "shutdown"]


def test_page_follows_front_app():
    conf = cfg.Config({"pages": [{"name": "A"}, {"name": "B", "apps": ["Code.exe"]}]})
    assert conf.front_pages("code.exe") == [1]
    assert conf.front_pages("lain.exe") == conf.front_pages("") == []


def test_builtin_games_stay_guarded():
    assert "genshinimpact.exe" in cfg.Config({"game_guard": [], "pages": [{"name": "A"}]}).guard


def test_templates_build_valid_pages():
    from deck import templates
    apps = [{"name": "Spotify", "appid": "Spotify.App", "process": ""}]
    for name in templates.names():
        cfg.Config({"pages": [templates.build(name, apps)]})
    first = next(b for b in templates.build("media", apps)["buttons"] if b["label"] == "Spotify")
    assert first["action"] == {"type": "app", "appid": "Spotify.App"} and first["process"] == "Spotify.exe"
    assert templates.build("media", [])["buttons"][1]["action"]["type"] == "url"
    cfg.Config(templates.starter([]))


def test_dump_round_trip():
    raw = templates.starter([{"name": "Google Chrome", "appid": "Chrome", "process": "chrome.exe"}])
    assert json.loads(cfg.dump(raw)) == raw


def test_account_photos(tmp_path):
    from PIL import Image
    folder = tmp_path / chrome.BROWSERS["chrome"][1] / "Default"
    folder.mkdir(parents=True)
    Image.new("RGBA", (256, 256), "red").save(folder / chrome.PHOTO)
    found = chrome.photos({"chrome": {"Default": "A", "Profile 1": "B"}}, tmp_path)
    assert list(found) == ["chrome/Default"] and found["chrome/Default"].startswith("data:image/jpeg;base64,")


def test_phone_only_gets_used_photos():
    raw = {"pages": [{"name": "A", "buttons": [
        {"label": "x", "action": {"type": "url", "url": "https://a.b", "profile": "Default"}}]}]}
    conf = cfg.Config(raw)
    conf.photos = {"chrome/Default": "a", "chrome/Profile 1": "b"}
    msg = appmod.Deck(conf, TOKEN).config_msg()
    assert msg["photos"] == {"chrome/Default": "a"} and msg["pages"][0]["buttons"][0]["accountId"] == "chrome/Default"


# --- volume, suara, teks, timer, info, OBS ---
def fake_audio(monkeypatch, delay=0.0, **answers):
    calls, pool = [], ThreadPoolExecutor(1)

    def call(name, *args):
        def run():
            time.sleep(delay)
            calls.append((name, *args))
            return answers.get(name)
        return pool.submit(run)
    monkeypatch.setattr(appmod.audio, "call", call)
    return calls


def test_fast_volume_drag_is_never_dropped(client, monkeypatch):
    calls = fake_audio(monkeypatch, delay=0.05)  # laptop lambat, HP mengirim 60 nilai sekaligus
    with client.websocket_connect("/ws") as ws:
        login(ws)
        for v in range(60):
            ws.send_json({"t": "volume", "v": v, "n": v + 1})
        ws.send_json({"t": "ping"})
        replies = [ws.receive_json() for _ in range(61)]
    assert {r["n"] for r in replies if r["t"] == "result"} == set(range(1, 61))  # semuanya dijawab
    assert all(r["ok"] for r in replies if r["t"] == "result") and calls[-1] == ("set_volume", 59)
    assert len(calls) < 30


def test_mixer_only_touches_listed_apps_and_hides_games(client, monkeypatch):
    calls = fake_audio(monkeypatch, outputs=[], sessions=[(11, 50, False), (12, 70, True)])
    monkeypatch.setattr(appmod.shell, "programs", lambda pids, cache, skip: {11: {"id": "a.exe", "name": "A", "icon": "x"}})
    with client.websocket_connect("/ws") as ws:
        login(ws)
        ws.send_json({"t": "app_volume", "id": "a.exe", "v": 5, "n": 1})
        assert not ws.receive_json()["ok"]  # daftar belum pernah dibuka
        ws.send_json({"t": "sound", "n": 2})
        assert [a["name"] for a in ws.receive_json()["apps"]] == ["A"]
        ws.send_json({"t": "app_volume", "id": "a.exe", "v": 5, "n": 3})
        assert ws.receive_json()["ok"] and calls[-1] == ("set_session", [11], 5, None)
        for bad in ({"id": "b.exe", "v": 5}, {"id": "a.exe", "v": 500}, {"id": ["a.exe"], "v": 5}):
            ws.send_json({"t": "app_volume", "n": 4, **bad})
            assert not ws.receive_json()["ok"]


def test_programs_never_reads_games(monkeypatch):
    class Process:
        def __init__(self, pid): pass
        def name(self): return "StarRail.exe"
        def exe(self): raise AssertionError("game tidak boleh dibaca")
    monkeypatch.setattr(appmod.shell.psutil, "Process", Process)
    assert appmod.shell.programs([1], {}, {"starrail.exe"}) == {}


def test_text_is_only_copied(client, monkeypatch):
    box = []
    monkeypatch.setattr(appmod.clipboard, "write", box.append)
    monkeypatch.setattr(appmod.clipboard, "read", lambda: "dari laptop")
    with client.websocket_connect("/ws") as ws:
        login(ws)
        ws.send_json({"t": "clip_send", "text": "halo", "n": 1})
        assert ws.receive_json()["ok"] and box == ["halo"]
        for bad in ("", 5, None, "x" * 20_001, "a\0b"):
            ws.send_json({"t": "clip_send", "text": bad, "n": 2})
            assert not ws.receive_json()["ok"]
        ws.send_json({"t": "clip_get", "n": 3})
        assert ws.receive_json()["text"] == "dari laptop" and box == ["halo"]


def test_timer_runs_pauses_and_finishes():
    from deck.timer import Timer

    async def go():
        seen = []

        async def changed(m): seen.append(m)
        t = Timer(changed)
        await t.start(0.15, "Teh")
        await t.command("pause")
        await asyncio.sleep(0.2)
        assert t.view()["paused"] and not seen[-1]["done"]
        await t.command("resume")
        await asyncio.sleep(0.25)
        assert seen[-1]["done"] and seen[-1]["label"] == "Teh" and not t.view()["total"]
        with pytest.raises(OSError):
            await t.command("add")
    asyncio.run(go())


@pytest.mark.parametrize("action", [
    {"type": "timer", "minutes": 0}, {"type": "timer", "minutes": True}, {"type": "timer", "minutes": 601},
    {"type": "weather", "city": "Solo"}, {"type": "weather", "city": "Solo", "lat": float("nan"), "lon": 1},
    {"type": "date", "date": "31-12-2026"}, {"type": "obs", "cmd": "scene"}, {"type": "obs", "cmd": "hapus"},
    {"type": "output", "device": 5},
    {"type": "multi", "steps": [{"type": "mixer"}]}, {"type": "multi", "steps": [{"type": "weather", "city": "S", "lat": 1, "lon": 1}]}])
def test_bad_new_actions_rejected(action):
    with pytest.raises(cfg.ConfigError):
        cfg.Config({"pages": [{"name": "A", "buttons": [{"label": "x", "action": action}]}]})


def test_obs_login_and_record():
    import base64, hashlib
    import websockets
    from deck.obs import Obs
    b64 = lambda t: base64.b64encode(hashlib.sha256(t.encode()).digest()).decode()

    async def server(ws):
        await ws.send(json.dumps({"op": 0, "d": {"authentication": {"salt": "s", "challenge": "c"}}}))
        login_ = json.loads(await ws.recv())["d"]["authentication"]
        if login_ != b64(b64("rahasia" + "s") + "c"):
            return await ws.close(4009)
        await ws.send(json.dumps({"op": 2, "d": {}}))
        async for raw in ws:
            d = json.loads(raw)["d"]
            data = {"ToggleRecord": {"outputActive": True}, "GetSceneList": {"scenes": [{"sceneName": "B"}, {"sceneName": "A"}]}}.get(d["requestType"])
            await ws.send(json.dumps({"op": 5, "d": {}}))
            await ws.send(json.dumps({"op": 7, "d": {"requestId": d["requestId"], "requestStatus": {"result": data is not None, "code": 600}, "responseData": data}}))

    async def go():
        async with websockets.serve(server, "127.0.0.1", 0) as s:
            port = s.sockets[0].getsockname()[1]
            obs = Obs(lambda: (port, "rahasia"))
            assert await obs.run({"cmd": "record"}) == "Mulai merekam" and await obs.scenes() == ["A", "B"]
            with pytest.raises(OSError, match="Scene"):
                await obs.run({"cmd": "scene", "scene": "Z"})
            with pytest.raises(OSError, match="menolak"):
                await Obs(lambda: (port, "salah")).run({"cmd": "record"})
    asyncio.run(go())


def test_new_editor_endpoints_are_local_only(client):
    for method, path in (("GET", "outputs"), ("GET", "scenes"), ("GET", "city?name=solo"), ("POST", "browse")):
        assert client.request(method, f"/api/edit/{path}", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 403


def test_app_proof_is_bound_to_this_address(client):
    n = "a" * 32
    lines = client.get(f"/api/app?n={n}").text.split("\n")
    host = client.get("/api/hello").request.url.host
    assert lines[0] == appmod.net.sign(TOKEN, f"deckit-app:{n}:{host}") and TOKEN not in "".join(lines)
    paths = [x.split(" ")[1] for x in lines[2:]]
    assert "/app.js" in paths and "/index.html" in paths and not any("edit" in p or "/icons/" in p for p in paths)
    for bad in ("", "x" * 32, "a" * 31):
        assert client.get(f"/api/app?n={bad}").status_code == 400


def test_newest_apk_is_offered(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "ROOT", tmp_path)
    monkeypatch.setattr(cfg, "INSTALLED", False)
    assert cfg.apk() == (None, 0)
    (tmp_path / "dist").mkdir()
    for v in ("1.2.0", "1.10.0"):
        (tmp_path / f"dist/DecKit-{v}.apk").touch()
    assert cfg.apk()[1] == 11000 and cfg.apk()[0].name == "DecKit-1.10.0.apk"


def test_claim_needs_fresh_invite_from_same_phone(client):
    deck, ask_ = client.app.state.deck, lambda **h: client.post("/api/claim", headers={"Host": "testserver:80", "X-DecKit": "app", **h})
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"t": "app_soon"})  # belum memasukkan token
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    assert not deck.invites and ask_().status_code == 403
    with client.websocket_connect("/ws") as ws:
        login(ws)
        ws.send_json({"t": "app_soon"})
        ask(ws, t="nothing")
    assert list(deck.invites) == ["testclient"]
    assert ask_(Host="jahat.example").status_code == 403 and ask_(**{"X-DecKit": ""}).status_code == 403
    assert ask_().text.split("\n")[0] == TOKEN and ask_().status_code == 403
    deck.invites["testclient"] = time.monotonic() - 1
    assert ask_().status_code == 403
    deck.invites["1.2.3.4"] = time.monotonic() + 9
    assert ask_().status_code == 403


def test_versions_are_shown_without_breaking_save_check(monkeypatch):
    from deck import __version__, editor
    with TestClient(appmod.create_app(cfg.Config(RAW), TOKEN, background=False), base_url="http://localhost:5577", client=("127.0.0.1", 9)) as c:
        with c.websocket_connect("/ws") as ws:
            assert login(ws)["version"] == __version__
        monkeypatch.setattr(editor, "_read", lambda p: ("isi", RAW))
        data = c.get("/api/edit", headers={"Authorization": f"Bearer {TOKEN}"}).json()
        assert data["release"] == __version__ and data["version"] == editor._version("isi")


def test_starter_is_full_and_general():
    from deck import templates
    icons = cfg.ROOT / "web/icons"
    bare = templates.starter([{"name": n, "appid": n, "process": ""} for n in ("Microsoft Edge", "Xbox")])
    assert [p["name"] for p in bare["pages"]] == ["Harian", "Media", "Alat", "Sistem"]
    assert all(len(p["buttons"]) >= 9 for p in bare["pages"])
    gamer = templates.starter([{"name": "Steam", "appid": "s", "process": ""}])
    assert "Gaming" in [p["name"] for p in gamer["pages"]]
    for name in templates.names():
        page = templates._load(name)
        for item in [page, *page["buttons"]]:
            kind, _, icon = item["icon"].rpartition(":")
            assert (icons / (kind or "lucide") / f"{icon}.svg").exists(), item["icon"]
    assert "profile" not in json.dumps(gamer)  # tidak terikat akun siapa pun


def test_presets():
    assert [p["name"] for p in cfg.Config(RAW).presets] == ["Preset 1"]
    second = {"name": "Trek", "preset": 2, "apps": ["Code.exe"], "buttons": []}
    raw = {**RAW, "presets": [{"name": "Utama", "icon": "house"}, {"name": "F1"}], "pages": [{**RAW["pages"][0], "apps": ["Code.exe"]}, second]}
    conf = cfg.Config(raw)
    assert [p["preset"] for p in conf.pages] == [0, 1] and conf.presets[1] == {"name": "F1", "icon": "layers"}
    assert conf.front_pages("code.exe") == [0, 1]
    for bad in ({"presets": [{"name": ""}]}, {"presets": "x"}, {"presets": [{"name": "Satu"}]}, {"pages": [{**second, "preset": True}]}, {"pages": [{**second, "preset": 0}]}):
        with pytest.raises(cfg.ConfigError):
            cfg.Config({**raw, **bad})


def test_presets_saved_only_when_sent(tmp_path, monkeypatch):
    from deck import editor
    monkeypatch.setattr(cfg, "DATA", tmp_path / "data")
    path = tmp_path / "config.json"
    path.write_text(cfg.dump(RAW), encoding="utf-8")
    _, version = editor.save(path, editor._version(path.read_text(encoding="utf-8")), RAW["pages"], [])
    assert "presets" not in json.loads(path.read_text(encoding="utf-8"))
    editor.save(path, version, [*RAW["pages"], {"name": "Trek", "preset": 2, "buttons": []}], [], [{"name": "Utama"}, {"name": "F1"}])
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["pages"][0] == RAW["pages"][0] and len(raw["presets"]) == 2


# --- cuaca dan kota ---
@pytest.fixture
def sky(monkeypatch, tmp_path):
    from deck import weather
    monkeypatch.setattr(weather, "_cache", None)
    monkeypatch.setattr(weather, "STORE", tmp_path / "cuaca.json")
    return weather


def sky_data(*symbols, start=-1):
    now = time.time() // 3600 * 3600
    stamp = lambda n: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + n * 3600))
    return {"properties": {"timeseries": [{"time": stamp(start + n), "data": {"instant": {"details": {"air_temperature": 20.4 + n}},
            "next_1_hours": {"summary": {"symbol_code": s}}}} for n, s in enumerate(symbols)]}}


SKY_HEADERS = {"Expires": "Fri, 01 Jan 2027 07:30:00 GMT", "Date": "Fri, 01 Jan 2027 07:00:00 GMT", "Last-Modified": "Fri, 01 Jan 2027 06:40:27 GMT"}


@pytest.mark.parametrize("query, city, area", [
    ("solo", "Surakarta", "Jawa Tengah"), ("Jogja", "Yogyakarta", "DI Yogyakarta"), ("kota semarang", "Semarang", "Jawa Tengah"),
    ("kuta bali", "Kuta", "Kabupaten Badung, Bali"), ("kab. bandung", "Bandung", "Jawa Barat"), ("tebingtinggi", "Tebingtinggi", "Sumatera Utara"),
    ("Tembalang", "Tembalang", "Kota Semarang, Jawa Tengah"), ("kota baru kalimantan", "Kabupaten Kota Baru", "Kalimantan Selatan"),
    ("singapura", "Singapore", "Singapura"), ("mekah", "Makkah", "Mecca Region, Arab Saudi")])
def test_city_search(sky, query, city, area):
    first = sky.search(query)[0]
    assert (first["city"], first["area"]) == (city, area)
    assert cfg.Config({"pages": [{"name": "A", "buttons": [{"label": "x", "action": {"type": "weather", "city": city, "lat": first["lat"], "lon": first["lon"]}}]}]})


def test_city_search_empty(sky):
    assert sky.search("  ,. ") == [] == sky.search("zzzzzz")


def test_weather_follows_the_hour_and_waits_for_expiry(sky, monkeypatch):
    asked = []
    monkeypatch.setattr(sky, "_fetch", lambda key, modified: asked.append((key, modified)) or (SKY_HEADERS, sky_data("rain", "clearsky_night", "fog")))
    place = (-7.5561, 110.8317)  # tombol lama dengan empat angka di belakang koma tetap jalan
    assert sky.stale(place) and sky.current(place) is None
    sky.refresh(place)
    assert asked == [("-7.56,110.83", "")]
    assert sky.current(place) == {"icon": "moon", "text": "21°", "word": "Cerah"}
    left = sky._cache["-7.56,110.83"]["until"] - time.time()
    assert 1800 <= left <= 1990 and not sky.stale(place)
    monkeypatch.setattr(sky, "_cache", None)  # mulai ulang: datanya dibaca dari berkas
    assert not sky.stale(place) and sky.current(place)["text"] == "21°"
    sky._cache["-7.56,110.83"]["until"] = 0
    sky.refresh(place)
    assert asked[1][1] == SKY_HEADERS["Last-Modified"]


@pytest.mark.parametrize("code, low, high", [(304, 1800, 1990), (429, 3500, 3700), (403, 3500, 3700), (500, 100, 130)])
def test_weather_keeps_old_data_on_refusal(sky, monkeypatch, code, low, high):
    import urllib.error
    place = (1, 2)
    monkeypatch.setattr(sky, "_fetch", lambda *_: (SKY_HEADERS, sky_data("rain", "rain")))
    sky.refresh(place)

    def refuse(*_):
        raise urllib.error.HTTPError("u", code, "", SKY_HEADERS, None)
    monkeypatch.setattr(sky, "_fetch", refuse)
    sky.refresh(place)
    assert sky.current(place)["word"] == "Hujan"
    assert low <= sky._cache["1.00,2.00"]["until"] - time.time() <= high


def test_weather_too_old_is_hidden_and_bad_store_ignored(sky, monkeypatch):
    monkeypatch.setattr(sky, "_fetch", lambda *_: (SKY_HEADERS, sky_data("rain", start=-5)))
    sky.refresh((1, 2))
    assert sky.current((1, 2)) is None
    sky.STORE.write_text("[1]")
    monkeypatch.setattr(sky, "_cache", None)
    assert sky.stale((1, 2))


def test_weather_symbols(sky):
    legend = "clearsky_day fair_night partlycloudy_polartwilight cloudy fog lightrain heavyrainshowers_day lightssleetshowersandthunder_day snow heavysleet rain"
    icons = [sky._look(s)[0] for s in legend.split()]
    assert icons == ["sun", "moon", "cloud-moon", "cloud", "cloud-fog", "cloud-drizzle", "cloud-rain-wind", "cloud-lightning", "cloud-snow", "cloud-hail", "cloud-rain"]
    assert all((cfg.ROOT / f"web/icons/lucide/{i}.svg").exists() for i in icons)


def test_weather_identifies_itself(sky):
    assert re.fullmatch(r"DecKit/[\d.]+ github\.com/AristoBudiman/deckit-tiara", sky.AGENT)


def test_links_hidden_until_filled(tmp_path):
    file = tmp_path / "tautan.json"
    assert cfg.links(file) == {}
    file.write_text('{"dukung": "", "toko": "http://x.id"}')
    assert cfg.links(file) == {}
    file.write_text('{"dukung": "https://trakteer.id/contoh", "toko": "javascript:alert(1)"}')
    assert cfg.links(file) == {"dukung": "https://trakteer.id/contoh"}
    assert set(json.loads(cfg.LINKS_PATH.read_text(encoding="utf-8"))) == {"dukung", "toko"}


# --- Pro ---
# Ditandatangani dengan kunci uji yang tidak dipakai untuk apa pun selain test ini.
KEY = "03a107bff3ce10be1d70dd18e74bc09967e4d6309ba50d5f1ddc8664125531b8"
SAH = "eyJwcm9kdWsiOiJEZWNLaXQgUHJvIiwiZWRpc2kiOjEsInRlcmJpdCI6IjIwMjctMDEtMDEifQ.yQH8lmxrIuQ84rzV-plgDX8UrWB9IzNJI3g3_FzrESW8So2qi6GXLWvt-U3WMZAkJIuXgTwDq25z3bge2sUICw"
LAIN = "eyJwcm9kdWsiOiJQaXRDYWxsIFBybyIsImVkaXNpIjoxLCJ0ZXJiaXQiOiIyMDI3LTAxLTAxIn0.DqV65JyjHvEYgIt3AP4WtgLFhxbzyAvU-HRMMUGlBVRNeQREh1t64ejbvyrc0WoEeW528EzpqrRcozejQ0whCQ"
LAMA = "eyJwcm9kdWsiOiJEZWNLaXQgUHJvIiwiZWRpc2kiOjAsInRlcmJpdCI6IjIwMjctMDEtMDEifQ.PaIlCt2aZDq4YoDWgO00Av3nOsrtflrE4vNXToRJT3nCvkiSPekIs_7zV6qGQxwUZOELsBphjGdcFatIkU9yBw"


@pytest.fixture
def pro(monkeypatch, tmp_path):
    """Lisensi uji dengan kunci uji. Modul Pro tiruan, jadi test ini lulus juga tanpa repo Pro."""
    import types
    from deck import pro as mod
    fake = types.SimpleNamespace(THEMES=[{"id": "uji", "name": "Uji", "about": "", "swatch": ["#000000", "#ffffff", "#ff0000"]}], css=lambda t: f"/*{t}*/",
                                 Live=lambda: types.SimpleNamespace(update=lambda *a: None, tile=lambda c: {"text": "7%", "word": c, "spark": [0.1]}))
    monkeypatch.setattr(mod.Pro, "_load", staticmethod(lambda: fake))
    monkeypatch.setattr(mod, "PUBLIC_KEY", bytes.fromhex(KEY))
    monkeypatch.setattr(mod, "LICENSE_PATH", tmp_path / "p/DecKit-Pro.lisensi")
    monkeypatch.setattr(mod, "CHOICE_PATH", tmp_path / "pro.json")
    return mod


def test_signature_vectors():
    from deck.pro import signed
    key, good = "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"
    assert signed(bytes.fromhex(key), b"\x72", bytes.fromhex(good))
    assert not signed(bytes.fromhex(key), b"\x73", bytes.fromhex(good))
    for i in (0, 31, 32, 63):
        bad = bytearray.fromhex(good)
        bad[i] ^= 1
        assert not signed(bytes.fromhex(key), b"\x72", bytes(bad))


def test_license_reading(pro):
    assert pro.read(SAH) == {"edition": 1, "issued": "2027-01-01"}
    assert pro.read(f"  {SAH[:50]}\r\n{SAH[50:]}\n") == pro.read(SAH)
    for text, word in [("", "bukan lisensi"), ("halo", "bukan lisensi"), (None, "bukan lisensi"), (SAH[:-1], "bukan lisensi"), (LAIN, "PitCall Pro"),
                       (LAMA, "lisensi baru"), ("A" + SAH[1:], "rusak"), (SAH[:-4] + "AAAA", "rusak")]:
        with pytest.raises(pro.LicenseError, match=word):
            pro.read(text)


def test_real_key_is_not_the_test_key():
    from deck import pro as mod
    assert mod.PUBLIC_KEY.hex() != KEY
    with pytest.raises(mod.LicenseError):
        mod.read(SAH)


def test_pro_turns_on_and_survives_restart(pro):
    p = pro.Pro()
    assert not p.active and p.css() == "" and p.tile("cpu")["text"] == "Pro"
    assert p.pages([{"name": "A", "color": "#112233"}]) == [{"name": "A"}]
    with pytest.raises(pro.LicenseError):
        p.choose("uji")
    p.install(SAH)
    p.choose("uji")
    p.sample(1, 2, None)
    assert p.active and p.css() == "/*uji*/" and p.tile("cpu")["text"] == "7%" and p.pages([{"color": "#112233"}]) == [{"color": "#112233"}]
    again = pro.Pro()
    assert again.active and again.theme == "uji"
    with pytest.raises(pro.LicenseError):
        again.install("salah")
    assert again.active  # kode yang salah tidak mencabut yang sudah ada
    pro.LICENSE_PATH.write_text("rusak")
    assert not pro.Pro().active


def test_free_without_module(pro, monkeypatch):
    monkeypatch.setattr(pro.Pro, "_load", staticmethod(lambda: None))
    p = pro.Pro()
    p.install(SAH)
    assert not p.active and p.view()["available"] is False and p.tile("net")["text"] == "Pro"


@pytest.fixture
def editor_pro(pro, monkeypatch, tmp_path):
    path = tmp_path / "config.json"
    raw = {"pages": [{"name": "A", "color": "#c2410c", "buttons": [{"label": "CPU", "action": {"type": "stat", "cmd": "cpu"}}]}]}
    path.write_text(cfg.dump(raw), encoding="utf-8")
    monkeypatch.setattr(cfg, "CONFIG_PATH", path)
    with TestClient(appmod.create_app(cfg.Config(raw), TOKEN, background=False), client=("127.0.0.1", 5000)) as c:
        yield c


def test_pro_from_the_editor(editor_pro):
    auth = {"Authorization": f"Bearer {TOKEN}"}
    assert editor_pro.get("/api/edit", headers=auth).json()["pro"]["active"] is False
    bad = editor_pro.post("/api/edit/pro", headers=auth, json={"code": LAIN})
    assert bad.status_code == 422 and "PitCall" in bad.json()["detail"]
    with editor_pro.websocket_connect("/ws") as ws:
        assert "color" not in login(ws)["pages"][0]
        assert editor_pro.post("/api/edit/pro", headers=auth, json={"code": SAH}).json()["active"]
        now = ws.receive_json()
        assert now["pages"][0]["color"] == "#c2410c" and now["css"] == ""
        editor_pro.post("/api/edit/pro", headers=auth, json={"theme": "uji"})
        assert ws.receive_json()["css"] == "/*uji*/"
        editor_pro.request("DELETE", "/api/edit/pro", headers=auth)
        assert "color" not in ws.receive_json()["pages"][0]


def test_license_only_from_the_laptop(pro, tmp_path):
    with TestClient(appmod.create_app(cfg.Config(RAW), TOKEN, background=False), client=("192.168.1.9", 5000)) as c:
        auth = {"Authorization": f"Bearer {TOKEN}"}
        assert c.post("/api/edit/pro", headers=auth, json={"code": SAH}).status_code == 403
        assert c.request("DELETE", "/api/edit/pro", headers=auth).status_code == 403
    assert not pro.LICENSE_PATH.exists()


@pytest.mark.parametrize("page", [{"color": "merah"}, {"color": "#FFF"}, {"color": "#12345g"}, {"color": 5}])
def test_bad_tab_color(page):
    with pytest.raises(cfg.ConfigError):
        cfg.Config({"pages": [{"name": "A", "buttons": [], **page}]})


# --- susunan jendela dan aturan otomatis ---
WINDOW = {"name": "Word", "process": "winword.exe", "action": {"type": "app", "appid": "Word"}, "screen": 0, "box": [0, 0, .5, 1]}
LAYOUT = {"type": "layout", "windows": [WINDOW]}
RULE = {"id": "abcd1", "on": True, "when": {"type": "battery", "below": 20}, "do": {"type": "notify", "text": "Colok"}}


def one(action, **top):
    return cfg.Config({"pages": [{"name": "A", "buttons": [{"label": "x", "action": action}]}], **top})


def test_old_layouts_load_unchanged():
    conf = cfg.Config(RAW)
    assert conf.rules == [] and conf.rules_paused is False


@pytest.mark.parametrize("change", [{"box": [0, 0, 1.5, 1]}, {"box": [.6, 0, .6, 1]}, {"box": [0, 0, 0, 1]}, {"box": [0, 0, True, 1]}, {"box": "penuh"}, {"screen": -1}, {"screen": 1.5},
                                    {"max": 1}, {"process": 5}, {"action": {"type": "hotkey", "keys": "a"}}, {"action": {"type": "app"}}, {"action": None},
                                    {"action": {"type": "url", "url": "file:///c:/x"}}, {"action": {"type": "url", "url": "https://a.b/\" --x"}}])
def test_bad_window_layouts(change):
    one(LAYOUT)
    with pytest.raises(cfg.ConfigError):
        one({"type": "layout", "windows": [{**WINDOW, **change}]})


def test_window_layout_limits():
    for windows in ([], [WINDOW] * (cfg.MAX_WINDOWS + 1), "x", [5]):
        with pytest.raises(cfg.ConfigError):
            one({"type": "layout", "windows": windows})


@pytest.mark.parametrize("change", [
    {"id": "A!"}, {"on": 1}, {"when": None}, {"when": {"type": "bulan"}}, {"when": {"type": "time", "at": "25:00", "days": [0]}}, {"when": {"type": "time", "at": "08:00", "days": []}},
    {"when": {"type": "time", "at": "08:00", "days": [7]}}, {"when": {"type": "battery", "below": 100}}, {"when": {"type": "battery", "below": True}}, {"when": {"type": "power"}},
    {"when": {"type": "program", "process": " ", "open": True}}, {"do": None}, {"do": {"type": "notify"}}, {"do": {"type": "folder", "buttons": []}}, {"do": {"type": "trackpad"}},
    *({"do": {"type": "system", "cmd": c}} for c in ("sleep", "restart", "shutdown")), {"do": {"type": "multi", "steps": [{"type": "system", "cmd": "shutdown"}]}},
    {"do": {"type": "app", "path": r"C:\Windows\System32\shutdown.exe", "args": "/s"}}, {"do": {"type": "task", "task": "x", "fallback": "%windir%\\system32\\SHUTDOWN.EXE"}}])
def test_bad_rules(change):
    assert one(LAYOUT, rules=[RULE]).rules == [RULE]
    with pytest.raises(cfg.ConfigError):
        one(LAYOUT, rules=[{**RULE, **change}])


def test_rule_lists():
    for top in ({"rules": {}}, {"rules": [RULE, RULE]}, {"rules_paused": "ya"}, {"rules": [{**RULE, "id": f"abcd{i}"} for i in range(cfg.MAX_RULES + 1)]}):
        with pytest.raises(cfg.ConfigError):
            one(LAYOUT, **top)
    with pytest.raises(cfg.ConfigError):
        one({"type": "notify", "text": "x"})  # pesan hanya untuk aturan
    with pytest.raises(cfg.ConfigError):
        one({"type": "multi", "steps": [{"type": "notify", "text": "x"}]})


class FakeRules:
    def __init__(self, read, run, notify, guarded, path):
        self.read, self.run, self.notify, self.log, self.pokes = read, run, notify, {}, 0

    def poke(self):
        self.pokes += 1

    async def fire(self, rule):
        return {"ok": True, "text": str(await self.notify(rule["do"]["text"]))}


@pytest.fixture
def layouts(editor_pro, pro, monkeypatch):
    """Editor dengan modul Pro tiruan yang punya susunan dan aturan. Lisensinya belum dipasang."""
    import types
    ran = []

    class Blocked(Exception):
        pass

    class Layouts:
        def __init__(self, *_):
            pass

        def run(self, windows, blocked, protected):
            if blocked():
                raise Blocked
            ran.append((windows, protected))
            return True, "Jendela sudah di tempatnya"
    deck = editor_pro.app.state.deck
    module = types.SimpleNamespace(**vars(deck.pro.module), aturan=types.SimpleNamespace(Rules=FakeRules),
                                   jendela=types.SimpleNamespace(Layouts=Layouts, Blocked=Blocked, view=lambda: [], capture=lambda apps, name: {"screens": [], "windows": []}))
    monkeypatch.setattr(deck.pro, "module", module)
    deck.rules = deck.pro.rules(lambda: deck.conf, deck.runner, deck.tell)
    monkeypatch.setattr(actions, "running_processes", lambda: {"explorer.exe"})
    editor_pro.ran, editor_pro.deck = ran, deck
    return editor_pro


AUTH = {"Authorization": f"Bearer {TOKEN}"}


def test_layout_and_rules_stay_saved_without_license(layouts):
    now = layouts.get("/api/edit", headers=AUTH).json()
    pages = [{"name": "A", "buttons": [{"label": "Skripsi", "action": LAYOUT}]}]
    saved = layouts.put("/api/edit", headers=AUTH, json={"version": now["version"], "pages": pages, "rules": [RULE], "rules_paused": False})
    assert saved.status_code == 200 and layouts.deck.rules.pokes == 1
    assert layouts.deck.rules.read() == ([RULE], True)  # tanpa lisensi: tersimpan, tidak berjalan
    with layouts.websocket_connect("/ws") as ws:
        assert "winword" not in json.dumps(login(ws))
        r = ask(ws, t="press", id="0-0")
        assert not r["ok"] and "DecKit Pro" in r["msg"]
    for path in ("/windows", "/rules"):
        assert layouts.get(f"/api/edit{path}", headers=AUTH).status_code == 402
    assert layouts.post("/api/edit/try", headers=AUTH, json={"rule": RULE}).status_code == 402
    layouts.post("/api/edit/pro", headers=AUTH, json={"code": SAH})
    assert layouts.deck.rules.read() == ([RULE], False)
    with layouts.websocket_connect("/ws") as ws:
        login(ws)
        assert ask(ws, t="press", id="0-0")["ok"]
    assert layouts.ran == [([WINDOW], layouts.deck.conf.guard)]
    # editor versi lama yang tidak mengirim aturan tidak menghapusnya
    version = layouts.get("/api/edit", headers=AUTH).json()["version"]
    layouts.put("/api/edit", headers=AUTH, json={"version": version, "pages": pages})
    assert layouts.get("/api/edit", headers=AUTH).json()["rules"] == [RULE]


def test_layout_blocked_while_game_runs(layouts, monkeypatch):
    layouts.post("/api/edit/pro", headers=AUTH, json={"code": SAH})
    monkeypatch.setattr(actions, "running_processes", lambda: {"starrail.exe"})
    r = layouts.post("/api/edit/try", headers=AUTH, json={"windows": [WINDOW]}).json()
    assert r == {"ok": False, "text": "Susunan jendela diblokir selama game berjalan"} and layouts.ran == []
    assert layouts.get("/api/edit/windows", headers=AUTH).status_code == 409
    seen = iter([{"explorer.exe"}])
    monkeypatch.setattr(actions, "running_processes", lambda: next(seen, {"starrail.exe"}))  # game mulai saat menata
    assert "game mulai" in layouts.post("/api/edit/try", headers=AUTH, json={"windows": [WINDOW]}).json()["text"] and layouts.ran == []


def test_rule_message_reaches_open_phones(layouts):
    layouts.post("/api/edit/pro", headers=AUTH, json={"code": SAH})
    assert layouts.post("/api/edit/try", headers=AUTH, json={"rule": RULE}).json()["text"] == "0"
    with layouts.websocket_connect("/ws") as ws:
        login(ws)
        assert layouts.post("/api/edit/try", headers=AUTH, json={"rule": RULE}).json()["text"] == "1"
        assert ws.receive_json() == {"t": "notice", "text": "Colok"}
    assert layouts.post("/api/edit/try", headers=AUTH, json={"rule": {**RULE, "do": {"type": "system", "cmd": "sleep"}}}).status_code == 422


def test_rules_and_layouts_only_from_the_laptop(pro):
    with TestClient(appmod.create_app(cfg.Config(RAW), TOKEN, background=False), client=("192.168.1.9", 5000)) as c:
        for method, path in (("GET", "windows"), ("GET", "rules"), ("POST", "try"), ("POST", "process"), ("PUT", "")):
            assert c.request(method, f"/api/edit/{path}".rstrip("/"), headers=AUTH, json={}).status_code == 403
        with c.websocket_connect("/ws") as ws:
            login(ws)
            for msg in ({"t": "rules"}, {"t": "layout", "windows": [WINDOW]}, {"t": "notice", "text": "x"}):
                assert not ask(ws, **msg)["ok"]


def test_pro_editor_script_missing_in_free_version(client):
    client.app.state.deck.pro.module = None
    assert client.get("/edit-pro.js").status_code == 404
