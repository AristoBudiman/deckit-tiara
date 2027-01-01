import { setIcon, makeTile, setPhotos, lightDismiss, el, theme, tint } from "/ui.js";
const $ = (s) => document.querySelector(s);
document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme:dark)").matches ? "dark" : "light";
document.querySelectorAll("[data-icon]").forEach((x) => setIcon(x, x.dataset.icon));
document.querySelectorAll("[data-close]").forEach((b) => { b.onclick = () => b.closest("dialog").close(); });

lightDismiss();

/* ---------- server ---------- */
const hash = new URLSearchParams(location.hash.slice(1)).get("t");
if (hash) { localStorage.setItem("token", hash); history.replaceState(null, "", "/edit"); }
const auth = { Authorization: `Bearer ${hash || localStorage.getItem("token") || ""}` };
async function api(path = "", options = {}) {
  let r;
  try { r = await fetch(`/api/edit${path}`, { ...options, headers: auth }); } catch { throw new Error("DecKit di laptop tidak berjalan. Buka lagi DecKit."); }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(body.detail || "Terjadi kesalahan"), { code: r.status });
  return body;
}
function stop(title, text) { $("#app").hidden = true; $("#stop").hidden = false; $("#stop h1").textContent = title; $("#stop p").textContent = text; }

/* ---------- isi pustaka ---------- */
const cmd = (type, c) => ({ type, cmd: c }), key = (keys) => ({ type: "hotkey", keys });
// [kelompok, nama, ikon, aksi, langkah pertama yang perlu dipilih]
const FUNCTIONS = [
  ["alat", "Folder", "folder", { type: "folder", buttons: [] }], ["alat", "File atau program", "file-symlink", { type: "app" }, "file"], ["alat", "Beberapa aksi", "rocket", { type: "multi", steps: [] }, "step"], ["alat", "Susunan jendela", "layout-panel-left", { type: "layout", windows: [] }, "layout"], ["alat", "Shortcut keyboard", "keyboard", key("ctrl+c")],
  ["alat", "Timer", "timer", { type: "timer", minutes: 25 }], ["alat", "Cuaca", "cloud-sun", { type: "weather" }, "city"], ["alat", "Hitung hari", "calendar-days", { type: "date" }, "date"], ["alat", "Kirim teks", "send", { type: "clip" }], ["alat", "Trackpad", "touchpad", { type: "trackpad" }],
  ["alat", "Screenshot", "scan", key("win+shift+s")], ["alat", "Rekam layar", "video", key("win+alt+r")], ["alat", "Salin", "copy", key("ctrl+c")], ["alat", "Tempel", "clipboard-paste", key("ctrl+v")], ["alat", "Urungkan", "undo-2", key("ctrl+z")], ["alat", "Tutup jendela", "x", key("alt+f4")], ["alat", "Emoji", "smile", key("win+period")],
  ["suara", "Putar / Jeda", "play", cmd("media", "playpause")], ["suara", "Sebelumnya", "skip-back", cmd("media", "prev")], ["suara", "Berikutnya", "skip-forward", cmd("media", "next")], ["suara", "Mundur video", "rotate-ccw", cmd("media", "back")], ["suara", "Maju video", "rotate-cw", cmd("media", "forward")],
  ["suara", "Volume +", "volume-2", cmd("volume", "up")], ["suara", "Volume -", "volume-1", cmd("volume", "down")], ["suara", "Bisukan", "volume-x", cmd("volume", "mute")], ["suara", "Mikrofon", "mic", { type: "mic" }], ["suara", "Volume aplikasi", "sliders-vertical", { type: "mixer" }], ["suara", "Ganti speaker", "headphones", { type: "output" }],
  ["laptop", "Prosesor", "cpu", cmd("stat", "cpu"), "pro"], ["laptop", "Memori", "memory-stick", cmd("stat", "ram"), "pro"], ["laptop", "Baterai", "battery-charging", cmd("stat", "battery"), "pro"], ["laptop", "Jaringan", "activity", cmd("stat", "net"), "pro"],
  ["laptop", "Kunci laptop", "lock", cmd("system", "lock")], ["laptop", "Matikan layar", "monitor-off", cmd("system", "monitor_off")], ["laptop", "Tidur", "moon", cmd("system", "sleep")], ["laptop", "Mulai ulang", "rotate-ccw", cmd("system", "restart")], ["laptop", "Matikan laptop", "power", cmd("system", "shutdown")],
  ["laptop", "Bluetooth", "bluetooth", { type: "bluetooth" }], ["laptop", "Lihat desktop", "app-window", key("win+d")], ["laptop", "Semua jendela", "layers", key("win+tab")], ["laptop", "Pengaturan", "settings", { type: "url", url: "ms-settings:" }],
  ["obs", "Rekam di OBS", "circle-dot", cmd("obs", "record")], ["obs", "Siaran langsung", "radio", cmd("obs", "stream")], ["obs", "Ganti scene", "clapperboard", cmd("obs", "scene"), "scene"], ["obs", "Simpan replay", "history", cmd("obs", "replay")],
];
const FUNCS = FUNCTIONS.map(([group, label, icon, action, first]) => ({ group, label, icon, action, first }));
const GROUPS = [["app", "Aplikasi", "app-window"], ["situs", "Situs", "globe"], ["suara", "Suara", "music"], ["alat", "Alat", "sparkles"], ["laptop", "Laptop", "monitor"], ["obs", "OBS", "clapperboard"]];
const TYPE = { app: "app-window", url: "globe", hotkey: "keyboard", volume: "volume-2", mic: "mic", media: "play", system: "monitor-cog", multi: "rocket", bluetooth: "bluetooth", trackpad: "touchpad", folder: "folder", task: "app-window", mixer: "sliders-vertical", output: "headphones", clip: "send", timer: "timer", weather: "cloud-sun", date: "calendar-days", obs: "clapperboard", stat: "activity", layout: "layout-panel-left", notify: "bell-ring" };
const NAMES = { mic: "Nyala-matikan mikrofon", bluetooth: "Nyala-matikan Bluetooth", trackpad: "Buka trackpad di HP", folder: "Buka folder", mixer: "Atur volume tiap aplikasi", clip: "Kirim teks HP dan laptop" };
const CMDS = { volume: { up: "Naikkan volume", down: "Turunkan volume", mute: "Bisukan suara" }, media: { playpause: "Putar atau jeda", next: "Berikutnya", prev: "Sebelumnya", back: "Mundur beberapa detik", forward: "Maju beberapa detik" }, system: { lock: "Kunci laptop", monitor_off: "Matikan layar", sleep: "Tidur", restart: "Mulai ulang", shutdown: "Matikan laptop" }, obs: { record: "Mulai atau hentikan rekaman", stream: "Mulai atau hentikan siaran", replay: "Simpan replay", scene: "Ganti scene" } };
const LIVE = ["weather", "date", "stat"], PANELS = ["trackpad", "mixer", "clip"];
const BANNED = { button: [], child: ["folder"], hold: ["folder", ...LIVE], step: ["folder", "multi", ...PANELS, ...LIVE], rule: ["folder", ...PANELS, ...LIVE] };
const OFF = ["sleep", "restart", "shutdown"]; // tidak pernah boleh dijalankan aturan otomatis
const isPro = (x) => ["pro", "layout"].includes(x.first);
const MODS = ["ctrl", "shift", "alt", "win"];
const CODES = { Enter: "enter", NumpadEnter: "enter", Escape: "esc", Tab: "tab", Space: "space", Backspace: "backspace", Delete: "delete", Insert: "insert", Home: "home", End: "end", PageUp: "pageup", PageDown: "pagedown", ArrowLeft: "left", ArrowUp: "up", ArrowRight: "right", ArrowDown: "down", PrintScreen: "printscreen", Equal: "plus", Minus: "minus", Comma: "comma", Period: "period", Slash: "slash", Semicolon: "semicolon", Backquote: "backtick" };
const SIGNS = { left: "←", up: "↑", right: "→", down: "↓", plus: "+", minus: "-", comma: ",", period: ".", slash: "/", semicolon: ";", backtick: "`", printscreen: "Print Screen", pageup: "Page Up", pagedown: "Page Down", space: "Spasi" };
const GAMES = { "genshinimpact.exe": "Genshin Impact", "yuanshen.exe": "Genshin Impact (versi Tiongkok)", "starrail.exe": "Honkai: Star Rail", "zenlesszonezero.exe": "Zenless Zone Zero", "bh3.exe": "Honkai Impact 3rd", "petitplanet.exe": "Petit Planet" };
const SITES = [["YouTube", "youtube", "www.youtube.com"], ["YT Music", "youtubemusic", "music.youtube.com"], ["Gmail", "gmail", "mail.google.com"], ["Google Drive", "googledrive", "drive.google.com"], ["Google Docs", "googledocs", "docs.google.com/document"], ["Google Meet", "googlemeet", "meet.google.com"], ["Classroom", "googleclassroom", "classroom.google.com"], ["Colab", "googlecolab", "colab.research.google.com"], ["Gemini", "googlegemini", "gemini.google.com/app"], ["Claude", "claude", "claude.ai"], ["Canva", "canva", "www.canva.com"], ["Figma", "figma", "www.figma.com"], ["Notion", "notion", "www.notion.so"], ["Trello", "trello", "trello.com"], ["GitHub", "github", "github.com"], ["WhatsApp Web", "whatsapp", "web.whatsapp.com"], ["Instagram", "instagram", "www.instagram.com"], ["TikTok", "tiktok", "www.tiktok.com"], ["X", "x", "x.com"], ["Facebook", "facebook", "www.facebook.com"], ["Reddit", "reddit", "www.reddit.com"], ["Netflix", "netflix", "www.netflix.com"], ["Bstation", "bilibili", "www.bilibili.tv/id"], ["Twitch", "twitch", "www.twitch.tv"], ["Spotify Web", "spotify", "open.spotify.com"], ["Shopee", "shopee", "shopee.co.id"]].map(([label, icon, url]) => ({ label, icon: `brand:${icon}`, action: { type: "url", url: `https://${url}${url.includes("/") ? "" : "/"}` }, note: url }));
const KATA = { rumah: "house", musik: "music", kamera: "camera", buku: "book", surat: "mail", pesan: "message", kunci: "lock", jam: "clock", kalender: "calendar", gambar: "image", foto: "image", video: "video", uang: "banknote", belanja: "shopping", lampu: "lamp", api: "flame", bintang: "star", hati: "heart", orang: "user", kerja: "briefcase", sekolah: "school", kuliah: "graduation", catatan: "notebook", unduh: "download", awan: "cloud", matahari: "sun", bulan: "moon", makan: "utensils", kopi: "coffee", mobil: "car", peta: "map", suara: "volume", tulis: "pen", hapus: "trash", cari: "search", waktu: "timer", robot: "bot", kode: "code", folder: "folder" };

/* ---------- keadaan ---------- */
let info = null, doc = null, version = "", apps = null, extraPro = null; // extraPro: layar susunan dan aturan dari modul Pro
let page = 0, folder = null, chosen = null, about = false; // folder dan chosen: nomor urut, atau null. about: panel nama tab
const past = [], future = [];
const current = () => doc.pages[page];
const presetOf = (p) => (p.preset || 1) - 1, preset = () => presetOf(current());
const tabsIn = (n) => doc.pages.flatMap((p, i) => (presetOf(p) === n ? [i] : []));
const place = (p, n) => { if (n) p.preset = n + 1; else delete p.preset; return p; };
const pageButtons = (p) => (p.buttons ??= []);
const list = () => (folder === null ? pageButtons(current()) : (pageButtons(current())[folder].action.buttons ??= []));
const names = () => [...new Set(Object.values(info.accounts).flatMap(Object.values))];
const accountOf = (a) => (a.type === "url" && a.profile ? info.accounts[a.browser || "chrome"]?.[a.profile] || a.profile : "");
const view = (b) => ({ label: b.label, icon: b.icon || "", kind: LIVE.includes(b.action.type) ? "" : b.action.type, account: accountOf(b.action), accountId: b.action.profile ? `${b.action.browser || "chrome"}/${b.action.profile}` : "", hold: b.hold, buttons: b.action.buttons?.map(view) });
const tileOf = (b) => makeTile(view(b), names());
const clone = (v) => JSON.parse(JSON.stringify(v));

let timer = 0, busy = false, dirty = false;
function status(text, bad = false) { $("#status").textContent = text; $("#status").classList.toggle("bad", bad); }
// Setiap perubahan disimpan sendiri dan langsung terlihat di HP.
function commit(keepPanel = false) {
  const now = JSON.stringify(doc);
  if (past.at(-1) !== now) { past.push(now); if (past.length > 80) past.shift(); future.length = 0; }
  queue(); draw(keepPanel);
}
function queue() { dirty = true; status("Menyimpan…"); clearTimeout(timer); timer = setTimeout(save, 600); }
async function save() {
  if (busy) return;
  clearTimeout(timer); busy = true; dirty = false;
  try {
    ({ version } = await api("", { method: "PUT", body: JSON.stringify({ version, ...doc }) }));
    if (!dirty) status("Tersimpan");
  } catch (e) { if (!dirty) status(`Belum tersimpan. ${e.message}`, true); }
  busy = false;
  if (dirty) save();
}
addEventListener("beforeunload", (e) => { if (dirty || busy) e.preventDefault(); });
function travel(from) {
  if (from === past ? past.length < 2 : !future.length) return;
  if (from === past) future.push(past.pop()); else past.push(future.pop());
  doc = JSON.parse(past.at(-1));
  page = Math.min(page, doc.pages.length - 1);
  if (folder !== null && current().buttons?.[folder]?.action.type !== "folder") folder = null;
  if (chosen !== null && !list()[chosen]) chosen = null;
  queue(); draw();
}
$("#undo").onclick = () => travel(past);
$("#redo").onclick = () => travel(future);
addEventListener("keydown", (e) => {
  if (e.target.closest("input,select,dialog")) return;
  const k = e.key.toLowerCase();
  if (e.ctrlKey && k === "z") { e.preventDefault(); travel(past); }
  else if (e.ctrlKey && k === "y") { e.preventDefault(); travel(future); }
  else if (e.key === "Delete" && chosen !== null) remove();
  else if (e.key === "Escape") { chosen = null; about = false; draw(); }
});

/* ---------- pemberitahuan ---------- */
function snack(text, button, onclick) {
  const box = el("div", button ? "toast" : "toast bad", text), bye = () => box.remove();
  if (button) { const b = el("button", "", button); b.onclick = () => { bye(); onclick(); }; box.append(b); }
  $("#toasts").replaceChildren(box); setTimeout(bye, 6000);
}
const guarded = (work) => async (...a) => { try { return await work(...a); } catch (e) { snack(e.message); return null; } };

/* ---------- papan ---------- */
function draw(keepPanel = false) { drawTabs(); drawKeys(); if (!keepPanel) drawPanel(); $("#undo").disabled = past.length < 2; $("#redo").disabled = !future.length; }
function go(p, f = null) { page = p; folder = f; chosen = null; about = false; draw(); }
let drag = null; // {tab} | {key} | {item}: tab, tombol di papan, atau isi pustaka yang sedang diseret
function dragging(node, what, name) {
  node.draggable = true;
  node.ondragstart = (e) => { drag = what; e.dataTransfer.setData("text/plain", name); e.dataTransfer.effectAllowed = "copyMove"; node.classList.add("drag"); document.body.classList.toggle("adding", !!what.item); };
  node.ondragend = () => { drag = null; node.classList.remove("drag"); document.body.classList.remove("adding"); };
}
function drawTabs() {
  tint(document.documentElement, info.pro.active ? current()?.color : null);
  const now = doc.presets[preset()];
  setIcon($("#preset .i"), now.icon, now.name); $("#preset span").textContent = now.name;
  $("#tablist").replaceChildren(...tabsIn(preset()).map((i) => {
    const p = doc.pages[i], b = el("button"), icon = el("i", "i");
    setIcon(icon, p.icon || "layout-grid", p.name); b.append(icon, el("span", "", p.name)); b.title = p.name;
    b.setAttribute("aria-current", i === page); dragging(b, { tab: i }, p.name);
    b.onclick = () => go(i);
    b.ondblclick = () => { about = true; draw(); };
    b.ondragover = (e) => { if (drag && (drag.tab ?? (drag.item ? -1 : page)) !== i) { e.preventDefault(); b.classList.add("into"); } };
    b.ondragleave = () => b.classList.remove("into");
    b.ondrop = (e) => {
      e.preventDefault(); b.classList.remove("into");
      if (drag.item) { const item = drag.item; go(i); return add(item); }
      if (drag.tab !== undefined) { const open = current(); doc.pages.splice(i, 0, ...doc.pages.splice(drag.tab, 1)); page = doc.pages.indexOf(open); }
      else { pageButtons(doc.pages[i]).push(...list().splice(drag.key, 1)); chosen = null; }
      drag = null; commit();
    };
    return b;
  }));
}
const marks = ["before", "after", "into"];
let fresh = null; // tombol yang baru ditambah, untuk animasi
function drawKeys() {
  $("#where h1").textContent = folder === null ? current().name : pageButtons(current())[folder].label;
  $("#up").hidden = folder === null;
  const keys = list().map((b, i) => {
    const k = el("button", "key"), del = el("span", "del"), x = el("i", "i");
    k.append(tileOf(b), el("span", b.label.length > 15 ? "name long" : "name", b.label));
    const account = accountOf(b.action); if (account) k.append(el("span", "acct", account));
    k.setAttribute("aria-pressed", i === chosen); if (b !== fresh) k.style.animation = "none";
    dragging(k, { key: i }, b.label);
    setIcon(x, "x"); del.append(x); del.title = "Hapus"; del.onclick = (e) => { e.stopPropagation(); chosen = i; remove(); }; k.append(del);
    k.onclick = () => { chosen = i; about = false; draw(); };
    k.ondblclick = () => { if (b.action.type === "folder") go(page, i); };
    // Lepas di tengah tombol lain untuk membuat folder, seperti di layar HP.
    const joins = () => folder === null && (drag.item ? drag.item.action.type : list()[drag.key]?.action.type) !== "folder";
    const spot = (e) => { const r = k.getBoundingClientRect(), at = (e.clientX - r.left) / r.width; return joins() && at > 0.28 && at < 0.72 ? "into" : at < 0.5 ? "before" : "after"; };
    k.ondragover = (e) => { if (!drag || drag.tab !== undefined || drag.key === i) return; e.preventDefault(); e.stopPropagation(); k.classList.remove(...marks); k.classList.add(spot(e)); };
    k.ondragleave = () => k.classList.remove(...marks);
    k.ondrop = async (e) => {
      if (!drag || drag.tab !== undefined) return;
      e.preventDefault(); e.stopPropagation(); k.classList.remove(...marks);
      const where = spot(e), { item, key: from } = drag, all = list(); drag = null;
      const moved = item ? await prepare(item, folder === null ? "button" : "child") : all.splice(from, 1)[0];
      if (!moved) return;
      const at = all.indexOf(b);
      if (where !== "into") { all.splice(at + (where === "after" ? 1 : 0), 0, moved); chosen = needsLook(moved) ? all.indexOf(moved) : null; }
      else if (b.action.type === "folder") { (b.action.buttons ??= []).push(moved); chosen = null; }
      else { all[at] = { label: "Folder", icon: "", action: { type: "folder", buttons: [b, moved] } }; chosen = at; }
      fresh = moved; about = false; commit();
    };
    return k;
  });
  const plus = el("button", "key plus"), tile = el("span", "tile"), icon = el("i", "i");
  setIcon(icon, "plus"); tile.append(icon); plus.append(tile, el("span", "name", "Tambah")); plus.style.animation = "none";
  plus.onclick = () => { chosen = null; about = false; draw(); const q = $("#panel input"); q?.focus(); $("#panel").animate([{ transform: "none" }, { transform: "translateX(-10px)" }, { transform: "none" }], 260); };
  $("#keys").replaceChildren(...keys, plus); fresh = null;
}
$("#keys").ondragover = (e) => { if (drag && drag.tab === undefined) e.preventDefault(); };
$("#keys").ondrop = (e) => { if (!drag || drag.tab !== undefined) return; e.preventDefault(); const { item, key: from } = drag; drag = null; if (item) return add(item); list().push(...list().splice(from, 1)); chosen = null; commit(); };
$("#keys").onclick = (e) => { if (e.target.id === "keys") { chosen = null; about = false; draw(); } };
$("#up").onclick = () => go(page);
$("#where").onclick = () => { if (folder === null) about = true; else { chosen = folder; folder = null; } if (about) chosen = null; draw(); $("#panel .top input")?.select(); };
function remove() { const name = list()[chosen].label; list().splice(chosen, 1); chosen = null; commit(); snack(`${name} dihapus`, "Urungkan", () => travel(past)); }

/* ---------- menambah isi ---------- */
// Tombol yang masih perlu dilihat pengaturannya setelah ditambah. Sisanya langsung jadi.
const needsLook = (b) => ["hotkey", "timer", "multi", "folder", "layout"].includes(b.action.type) || (b.action.type === "url" && /^http/.test(b.action.url) && names().length > 1);
const appIcon = async (what) => { try { return (await api("/app-icon", { method: "POST", body: JSON.stringify(what) })).icon; } catch { return "app-window"; } };
// Lengkapi dulu yang wajib dipilih, supaya tombol yang masuk ke papan selalu sudah berfungsi.
const prepare = guarded(async (item) => {
  if (isPro(item) && !(info.pro.active && extraPro)) { openPro(); return null; }
  const b = { label: item.label, icon: item.action.type === "folder" ? "" : item.icon, action: clone(item.action) };
  if (item.process) b.process = item.process;
  if (item.app) b.icon = await appIcon({ appid: item.app });
  if (item.first === "file") {
    const { path } = await api("/browse", { method: "POST" }); if (!path) return null;
    const file = path.split(/[\\/]/).pop();
    Object.assign(b, { label: file.replace(/\.\w+$/, "").slice(0, 40) || file, icon: await appIcon({ path }), action: { type: "app", path } });
    if (/\.exe$/i.test(file)) b.process = file;
  } else if (item.first === "step") { const step = await pick("step"); if (!step) return null; b.action.steps.push(step.action); }
  else if (item.first === "layout") { const windows = await extraPro.edit([]); if (!windows) return null; b.action.windows = windows; }
  else if (item.first === "city") { const c = await pickCity(); if (!c) return null; b.label = c.city; Object.assign(b.action, { city: c.city, lat: c.lat, lon: c.lon }); }
  else if (item.first === "date") { const d = await pickDate(); if (!d) return null; b.label = d.label; b.action.date = d.date; }
  else if (item.first === "scene") { const scene = await pickScene(); if (!scene) return null; b.label = scene.slice(0, 40); b.action.scene = scene; }
  if (b.action.type === "timer") b.label = `${b.action.minutes} menit`;
  return b;
});
async function add(item) {
  const b = await prepare(item); if (!b) return;
  list().push(b); fresh = b; chosen = needsLook(b) ? list().length - 1 : null; about = false; commit(chosen === null);
  $("#keys").lastChild.previousSibling?.scrollIntoView({ block: "nearest" });
}
const matches = (q, ...words) => words.some((w) => w?.toLowerCase().includes(q));
function fromAddress(raw) {
  if (!/^(https?:\/\/|[\w-]+(\.[\w-]+)+(\/|$|\?))\S*$/i.test(raw) || /\.exe$/i.test(raw)) return null;
  const url = /^https?:/i.test(raw) ? raw : `https://${raw}`, host = (URL.canParse(url) ? new URL(url).hostname : raw).replace(/^www\./, ""), word = host.split(".").slice(0, -1).join(".") || host;
  const icon = info.icons.brand.find((n) => word.replaceAll(".", "").includes(n) && n.length > 1);
  return { label: word[0].toUpperCase() + word.slice(1), icon: icon ? `brand:${icon}` : "globe", action: { type: "url", url } };
}
// Ikon asli aplikasi diambil hanya saat barisnya terlihat.
const seen = new Map();
let line3 = Promise.resolve();
const watcher = new IntersectionObserver((rows) => { for (const r of rows) if (r.isIntersecting) { watcher.unobserve(r.target); const { appid } = r.target.dataset; if (!seen.has(appid)) seen.set(appid, line3 = line3.then(() => (r.target.isConnected ? api("/app-icon", { method: "POST", body: JSON.stringify({ appid, preview: true }) }).then((x) => x.src, () => "") : (seen.delete(appid), "")))); seen.get(appid).then((src) => { if (src) paintSrc(r.target, src); }); } });
function paintSrc(node, src) { const i = node.querySelector(".tile .i"); i.className = "i pic"; i.style.cssText = `background-image:url(${src});background-size:70%;-webkit-mask:none;mask:none`; }
function drawer(item, use) {
  const b = el("button"); b.append(makeTile({ kind: "", icon: item.icon, label: item.label }), el("span", "", item.label)); b.title = item.label;
  if (isPro(item) && !info.pro.active) b.firstChild.append(el("em", "pro", "Pro"));
  b.onclick = () => use(item); if (use === add) dragging(b, { item }, item.label);
  if (item.app) { b.dataset.appid = item.app; watcher.observe(b); }
  return b;
}
let group = "app";
function library(q, place, use) {
  const raw = q.trim(), word = raw.toLowerCase(), ok = (x) => !BANNED[place].includes(x.action.type) && !(place === "rule" && x.action.type === "system" && OFF.includes(x.action.cmd)) && (!isPro(x) || info.pro.available), out = [];
  const part = (title, items) => { if (items.length) { const box = el("div", "drawer"); box.append(...items.map((x) => drawer(x, use))); if (title) out.push(el("h3", "", title)); out.push(box); } };
  const programs = (apps || []).map((x) => ({ label: x.name, icon: "app-window", app: x.appid, process: x.process, action: { type: "app", appid: x.appid } }));
  if (!word) {
    if (group === "app") { if (!apps) out.push(el("p", "note", "Mencari aplikasi…")); part("", programs); } else part("", group === "situs" ? SITES : FUNCS.filter((x) => x.group === group && ok(x)));
    return out;
  }
  const site = fromAddress(raw); if (site) part("", [site]);
  part("", [...FUNCS.filter((x) => ok(x) && matches(word, x.label)), ...SITES.filter((x) => matches(word, x.label)), ...programs.filter((x) => matches(word, x.label)).slice(0, 60)]);
  if (!out.length) out.push(el("p", "note", "Tidak ada. Untuk situs, ketik alamatnya, misalnya contoh.com"));
  return out;
}
function chooser(place, use) { // pencarian, kelompok, dan isinya. Dipakai di panel kanan dan di jendela pilih.
  const q = el("input", "search"), nav = el("nav", "groups"), box = el("div", "items");
  Object.assign(q, { type: "search", placeholder: "Cari atau ketik alamat situs", autocomplete: "off", spellcheck: false });
  const paint = () => {
    nav.hidden = !!q.value.trim();
    nav.replaceChildren(...GROUPS.map(([id, name, icon]) => { const b = el("button"), i = el("i", "i"); setIcon(i, icon); b.append(i, el("span", "", name)); b.setAttribute("aria-pressed", id === group); b.onclick = () => { group = id; box.scrollTop = 0; paint(); }; return b; }));
    box.replaceChildren(...library(q.value, place, use));
  };
  q.oninput = paint; q.onkeydown = (e) => { if (e.key === "Enter") box.querySelector(".drawer button")?.click(); };
  paint(); if (!apps) loadApps().then(() => { if (box.isConnected) paint(); });
  return [q, nav, box];
}
let loading = null;
function loadApps() { return (loading ??= api("/apps").then((x) => { apps = x; }, () => { apps = []; })); }

/* ---------- potongan formulir ---------- */
function line(text, icon, onclick, cls = "") { const b = el("button", `line ${cls}`), i = el("i", "i"); setIcon(i, icon); b.append(i, el("span", "", text)); b.onclick = onclick; return b; }
function field(label, input) { const l = el("label", "field", label); l.append(input); return l; }
function text(value, change, attrs = {}) { const i = el("input"); Object.assign(i, { value, autocomplete: "off", spellcheck: false }); for (const [k, v] of Object.entries(attrs)) i.setAttribute(k, v); i.oninput = () => change(i.value); return i; }
function choice(options, value, change) { const s = el("select"); for (const [v, t] of options) { const o = el("option", "", t); o.value = v; s.append(o); } s.value = value; s.onchange = () => change(s.value); return s; }
function toggle(label, on, change) { const r = el("label", "row"), i = el("input", "switch"); i.type = "checkbox"; i.checked = on; i.onchange = () => change(i.checked); r.append(el("span", "", label), i); return r; }
function chips(options, value, change) { const box = el("div", "chips"); for (const [v, t] of options) { const b = el("button", "", t); b.setAttribute("aria-pressed", v === value); b.onclick = () => change(v); box.append(b); } return box; }
const inRule = () => $("#picker").open; // pilihan aksi di dalam jendela kecil hanya ada untuk aturan
const put = (o, k, v) => { if (v) o[k] = v; else delete o[k]; };
const programName = (exe) => GAMES[exe.toLowerCase()] || apps?.find((x) => x.process?.toLowerCase() === exe.toLowerCase())?.name || exe.replace(/\.exe$/i, "");
const keyName = (k) => SIGNS[k] || (k.length < 4 && k !== "esc" && k !== "tab" && !MODS.includes(k) ? k.toUpperCase() : k[0].toUpperCase() + k.slice(1));
const appName = (a) => apps?.find((x) => x.appid === a.appid)?.name || (a.path || a.appid || "").split(/[\\/!]/).pop();
function describe(a) {
  if (a.type === "app") return `Buka ${appName(a) || "file"}`;
  if (a.type === "url") return `Buka ${a.url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "")}`;
  if (a.type === "hotkey") return a.keys.split("+").map((k) => keyName(k.trim().toLowerCase())).join(" + ");
  if (a.type === "obs" && a.cmd === "scene") return `Scene ${a.scene}`;
  if (CMDS[a.type]) return CMDS[a.type][a.cmd];
  if (a.type === "multi") return `${a.steps.length} aksi`;
  if (a.type === "layout") return `Tata ${a.windows.length} jendela`;
  if (a.type === "notify") return "Beri tahu di HP";
  if (a.type === "timer") return `Timer ${a.minutes} menit`;
  if (a.type === "weather") return `Cuaca ${a.city}`;
  if (a.type === "stat") return { cpu: "Pemakaian prosesor", ram: "Pemakaian memori", battery: "Sisa baterai", net: "Kecepatan jaringan" }[a.cmd];
  if (a.type === "date") return new Date(`${a.date}T00:00`).toLocaleDateString("id-ID", { day: "numeric", month: "long", year: "numeric" });
  if (a.type === "output") return outs?.find((d) => d.id === a.device)?.name || (a.device ? "Pindah speaker" : "Ganti speaker bergantian");
  return a.type === "task" ? "Buka program" : NAMES[a.type];
}
let outs = null;
function accountPicker(a, change) {
  const box = el("div", "people"), options = [["", "", "Biasa"]];
  for (const [browser, all] of Object.entries(info.accounts)) for (const [id, name] of Object.entries(all)) options.push([browser, id, name]);
  const several = new Set(options.map((o) => o[0]).filter(Boolean)).size > 1;
  for (const [browser, id, name] of options) {
    const b = el("button"), face = el("span", "face"), src = info.photos[`${browser}/${id}`];
    if (src) { const img = el("img"); img.src = src; img.alt = ""; face.append(img); } else if (id) face.textContent = name[0].toUpperCase(); else { const i = el("i", "i"); setIcon(i, "globe"); face.append(i); }
    b.append(face, el("span", "", name)); if (several && id) b.append(el("small", "", info.browsers[browser]));
    b.setAttribute("aria-pressed", id ? a.profile === id && (a.browser || "chrome") === browser : !a.profile);
    b.onclick = () => { put(a, "browser", browser); put(a, "profile", id); change(true); }; box.append(b);
  }
  return box;
}
function recorder(a, change) {
  const box = el("button", "keycaps"), parts = a.keys.toLowerCase().split("+").map((s) => s.trim()), mods = parts.filter((p) => MODS.includes(p)), main = parts.find((p) => !MODS.includes(p));
  const show = (all) => box.replaceChildren(...all.map((k) => el("kbd", "", keyName(k))));
  show(parts);
  const write = (m, k) => { a.keys = [...MODS.filter((x) => m.includes(x)), ...(k ? [k] : [])].join("+"); change(true); $("#panel .keycaps")?.focus(); };
  const name = (e) => (/^Key[A-Z]$/.test(e.code) ? e.code[3].toLowerCase() : /^Digit\d$/.test(e.code) ? e.code[5] : /^F\d+$/.test(e.code) ? e.code.toLowerCase() : CODES[e.code]);
  const held = (e) => [e.ctrlKey && "ctrl", e.shiftKey && "shift", e.altKey && "alt", e.metaKey && "win"].filter(Boolean);
  box.onkeydown = (e) => { if (e.code === "Tab" && !held(e).length) return; e.preventDefault(); e.stopPropagation(); if (e.repeat) return; const k = name(e); if (k) write(held(e), k); else if (held(e).length) show(held(e)); };
  box.onkeyup = (e) => { if (e.code === "PrintScreen") write(held(e), "printscreen"); else if (!held(e).length) show(parts); };
  box.onblur = () => show(parts);
  const extra = el("div", "chips");
  for (const m of MODS) { const b = el("button", "", keyName(m)), on = mods.includes(m); b.setAttribute("aria-pressed", on); b.disabled = on && parts.length === 1; b.onclick = () => write(on ? mods.filter((x) => x !== m) : [...mods, m], main); extra.append(b); }
  return [field("Klik, lalu tekan tombol di keyboard", box), extra];
}
// Isian untuk satu aksi. change(true) berarti panel harus digambar ulang.
function fields(a, change, b) {
  const out = [], rename = (old, now) => { if (b && b.label === old) b.label = now.slice(0, 40); };
  if (a.type === "url") {
    if (/^https?:/.test(a.url) && names().length) out.push(accountPicker(a, change));
    out.push(field("Alamat", text(a.url, (v) => { a.url = /^[a-z][a-z0-9+.-]+:/i.test(v.trim()) || !v.trim() ? v.trim() : `https://${v.trim()}`; change(); }, { inputmode: "url" })));
  } else if (a.type === "app" && !a.appid) {
    out.push(line("Pilih file lain", "folder-open", guarded(async () => { const { path } = await api("/browse", { method: "POST" }); if (path) { a.path = path; if (b) put(b, "process", /\.exe$/i.test(path) && path.split(/[\\/]/).pop()); change(true); } })));
  } else if (a.type === "hotkey") out.push(...recorder(a, change));
  else if (a.type === "layout") out.push(...(extraPro?.layoutFields(a, change) || [line("Kenali DecKit Pro", "sparkles", () => openPro())]));
  else if (CMDS[a.type] && a.type !== "obs") out.push(chips(Object.entries(CMDS[a.type]).filter(([c]) => !(a.type === "system" && inRule() && OFF.includes(c))), a.cmd, (v) => { a.cmd = v; change(true); }));
  else if (a.type === "obs" && a.cmd === "scene") out.push(line("Pilih scene lain", "clapperboard", guarded(async () => { const s = await pickScene(); if (s) { rename(a.scene, s); a.scene = s; change(true); } })));
  else if (a.type === "timer") {
    const set = (v) => { rename(`${a.minutes} menit`, `${v} menit`); a.minutes = v; change(true); };
    out.push(chips([5, 10, 15, 25, 45, 60].map((n) => [n, `${n}`]), a.minutes, set), field("Menit", Object.assign(text(String(a.minutes), () => {}, { type: "number", min: 1, max: 600 }), { onchange: (e) => set(Math.min(600, Math.max(1, Math.round(Number(e.target.value)) || 25))) })));
  } else if (a.type === "weather") out.push(line("Ganti kota", "map-pin", async () => { const c = await pickCity(); if (c) { rename(a.city, c.city); Object.assign(a, { city: c.city, lat: c.lat, lon: c.lon }); change(true); } }));
  else if (a.type === "date") out.push(field("Tanggal", Object.assign(text(a.date, (v) => { if (v) { a.date = v; change(); } }, { type: "date" }))));
  else if (a.type === "output") {
    if (!outs) guarded(() => api("/outputs"))().then((x) => { outs = x || []; if (chosen !== null) drawPanel(); });
    out.push(chips([["", "Bergantian"], ...(outs || []).map((d) => [d.id, d.name])], a.device || "", (v) => { put(a, "device", v); change(true); }));
  } else if (a.type === "multi") {
    a.steps.forEach((s, i) => {
      const box = el("div", "step"), top = el("div"), icon = el("i", "i"); setIcon(icon, TYPE[s.type]);
      const mini = (ic, label, off, fn) => { const x = el("button"), g = el("i", "i"); setIcon(g, ic); x.append(g); x.setAttribute("aria-label", label); x.title = label; x.disabled = off; x.onclick = () => { fn(); change(true); }; return x; };
      const swap = (d) => () => { [a.steps[i], a.steps[i + d]] = [a.steps[i + d], a.steps[i]]; };
      top.append(icon, el("span", "", describe(s)), mini("chevron-up", "Naikkan", !i, swap(-1)), mini("chevron-down", "Turunkan", i === a.steps.length - 1, swap(1)), mini("x", "Hapus", a.steps.length < 2, () => a.steps.splice(i, 1)));
      const wait = [0, 1, 2, 3, 5, 10], now = (s.delay || 0) / 1000; if (!wait.includes(now)) wait.push(now);
      box.append(top); if (["url", "hotkey", "output", "timer", "layout"].includes(s.type)) box.append(...fields(s, change));
      if (i) box.append(choice(wait.map((n) => [String(n), n ? `Tunggu ${n} detik dulu` : "Langsung"]), String(now), (v) => { put(s, "delay", Number(v) * 1000); change(); }));
      out.push(box);
    });
    out.push(line("Tambah aksi", "plus", async () => { const x = await pick("step"); if (x) { a.steps.push(x.action); change(true); } }));
  }
  return out;
}
function summary(a, swap, drop) {
  const box = el("div", "what"), icon = el("i", "i"); setIcon(icon, TYPE[a.type]); box.append(icon, el("span", "", describe(a)));
  const b = el("button", "", "Ganti"); b.onclick = swap; box.append(b);
  if (drop) { const x = el("button"), i = el("i", "i"); setIcon(i, "x"); x.append(i); x.setAttribute("aria-label", "Hapus"); x.onclick = drop; box.append(x); }
  return box;
}

/* ---------- panel kanan ---------- */
let shownPanel = "";
function drawPanel() {
  const panel = $("#panel"), top = panel.scrollTop, now = chosen !== null ? "key" : about ? "tab" : "lib";
  if (now === "lib" && shownPanel === "lib") return; // jangan ganggu pencarian yang sedang berjalan
  const open = panel.querySelector("details")?.open;
  panel.className = `is-${now}`;
  panel.replaceChildren(...(now === "key" ? keyPanel(list()[chosen]) : now === "tab" ? pagePanel() : chooser(folder === null ? "button" : "child", add)).filter(Boolean));
  if (now === shownPanel) { panel.scrollTop = top; const d = panel.querySelector("details"); if (d) d.open = open; }
  else panel.animate([{ opacity: 0, transform: "translateX(14px)" }, { opacity: 1, transform: "none" }], { duration: 180, easing: "ease-out" });
  shownPanel = now;
}
function bar(...right) { const box = el("div", "bar"), done = line("Selesai", "check", () => { chosen = null; about = false; draw(); }); box.append(done, ...right); return box; }
function mini(icon, label, onclick, cls = "") { const b = el("button", `ghost ${cls}`), i = el("i", "i"); setIcon(i, icon); b.append(i); b.title = label; b.setAttribute("aria-label", label); b.onclick = onclick; return b; }
function heading(tile, name, change, choose) {
  const box = el("div", "top"), edit = el("button", "swap"), pen = el("span", "pen"), ink = el("i", "i"); setIcon(ink, "pencil"); pen.append(ink);
  edit.append(tile, pen); edit.title = "Ganti ikon"; edit.setAttribute("aria-label", "Ganti ikon"); edit.onclick = choose;
  const input = text(name, change, { maxlength: 40, "aria-label": "Nama" }); box.append(edit, input); return box;
}
function keyPanel(b) {
  const a = b.action, change = (all) => commit(!all), place = folder === null ? "button" : "child";
  const swap = async () => { const x = await pick(place); if (!x) return; if (a.buttons?.length && !confirm("Isi folder ini akan ikut terhapus. Lanjutkan?")) return; delete b.process; Object.assign(b, x); commit(); };
  const out = [bar(mini("copy", "Duplikat", () => { list().splice(chosen + 1, 0, clone(b)); chosen += 1; fresh = list()[chosen]; commit(); }), mini("trash-2", "Hapus", remove, "bad")),
    heading(tileOf(b), b.label, (v) => { b.label = v; change(); }, async () => { const icon = await pickIcon(a); if (icon !== null) { b.icon = icon; commit(); } })];
  if (a.type === "folder") return [...out, line("Buka folder", "folder-open", () => go(page, chosen))];
  out.push(summary(a, swap), ...fields(a, change, b));
  if (a.type === "url" && a.profile) {
    const mine = (x) => `${x.browser || "chrome"}/${x.profile}`, same = list().filter((x) => x.action.url === a.url).map((x) => mine(x.action)), rest = Object.keys(info.accounts[a.browser || "chrome"] || {}).filter((p) => !same.includes(`${a.browser || "chrome"}/${p}`));
    if (rest.length) out.push(line("Buat untuk semua akun", "users", () => { list().splice(chosen + 1, 0, ...rest.map((profile) => ({ ...clone(b), action: { ...clone(a), profile } }))); commit(); }));
  }
  if (LIVE.includes(a.type)) return out;
  const more = el("details"), hold = async () => { const x = await pick("hold"); if (x) { b.hold = { ...x.action, label: x.label }; commit(); } };
  more.open = !!b.hold; more.append(el("summary", "", "Lainnya"));
  if (b.hold) more.append(el("h3", "", "Kalau ditahan"), summary(b.hold, hold, () => { delete b.hold; commit(); }), ...fields(b.hold, change));
  else more.append(line("Aksi kedua saat ditahan", "plus", hold));
  more.append(toggle("Tanya dulu sebelum jalan", !!b.confirm, (v) => { put(b, "confirm", v); commit(); }));
  return [...out, more];
}
function programs(items, locked, change) {
  const box = el("div", "chips");
  for (const name of locked) { const b = el("button", "", programName(name)), i = el("i", "i"); setIcon(i, "lock"); b.append(i); b.disabled = true; b.title = name; box.append(b); }
  items.forEach((name, i) => { const b = el("button", "", programName(name)), x = el("i", "i"); setIcon(x, "x"); b.append(x); b.title = name; b.setAttribute("aria-label", `Hapus ${programName(name)}`); b.onclick = () => { items.splice(i, 1); change(); }; box.append(b); });
  return box;
}
const addProgram = (items, change) => line("Tambah aplikasi", "plus", async () => { const exe = await pickProgram(); if (exe && !items.some((x) => x.toLowerCase() === exe.toLowerCase())) items.push(exe); if (exe) change(); });
function pagePanel() {
  const p = current(), linked = [...(p.apps || [])], relink = () => { put(p, "apps", linked.length ? linked : null); commit(); };
  const out = [bar(mini("download", "Simpan sebagai berkas", exportPage), tabsIn(preset()).length > 1 && mini("trash-2", "Hapus tab", () => { const n = preset(); doc.pages.splice(page, 1); page = tabsIn(n).findLast((i) => i < page) ?? tabsIn(n)[0]; about = false; commit(); snack(`${p.name} dihapus`, "Urungkan", () => travel(past)); }, "bad")),
    heading(makeTile({ label: p.name, icon: p.icon || "layout-grid" }), p.name, (v) => { p.name = v; commit(true); }, async () => { const icon = await pickIcon(); if (icon !== null) { p.icon = icon || "layout-grid"; commit(); } }),
    ...(info.pro.available ? [el("h3", "", "Warna tab"), colors(p)] : []),
    el("h3", "", "Muncul otomatis saat membuka")];
  if (linked.length) out.push(programs(linked, [], relink));
  out.push(addProgram(linked, relink));
  if (doc.presets.length > 1 && tabsIn(preset()).length > 1) out.push(el("h3", "", "Preset"), chips(doc.presets.map((x, i) => [i, x.name]), preset(), (n) => { place(p, n); commit(); }));
  return out;
}

/* ---------- jendela pilih ---------- */
const dlg = $("#picker"), find = $("#find"), results = $("#results"), extra = $("#extra");
let settle = null;
function openPicker(title, hint, paint) {
  $("#picker h2").textContent = title; find.placeholder = hint; find.value = ""; find.hidden = !hint; extra.replaceChildren(); results.className = "";
  find.oninput = paint; settle?.(null); paint(); if (!dlg.open) dlg.showModal(); if (hint) find.focus();
  return new Promise((done) => { settle = done; });
}
// Hasil diserahkan langsung, karena peristiwa "close" bisa datang setelah dialog berikutnya terbuka.
const finish = (v) => { const done = settle; settle = null; dlg.close(); done?.(v); };
dlg.addEventListener("close", () => { if (!dlg.open && settle) finish(null); });
async function pick(place) {
  const wait = openPicker({ step: "Tambah aksi", hold: "Kalau ditahan", rule: "Lakukan apa?" }[place] || "Ganti isi tombol", "", () => {});
  results.className = "choose"; results.replaceChildren(...chooser(place, (x) => finish(x))); results.querySelector("input").focus();
  const item = await wait; return item && prepare(item);
}
function rows(items, use) { const box = el("div", "rows"); for (const x of items) { const b = el("button"), t = el("span", "", x.label); if (x.icon) { const i = el("i", "i"); setIcon(i, x.icon); b.append(i); } if (x.note) t.append(el("small", "", x.note)); b.append(t); b.onclick = () => use(x); box.append(b); } return box; }
function pickCity() {
  let wait = 0;
  const from = el("p", "note", "Cuaca dari MET Norway, daftar kota dari GeoNames. Keduanya CC BY 4.0.");
  const choice = openPicker("Cuaca di mana?", "Ketik nama kota", () => { clearTimeout(wait); const q = find.value.trim(); if (q.length < 2) return results.replaceChildren(); wait = setTimeout(guarded(async () => { const found = await api(`/city?name=${encodeURIComponent(q)}`); if (find.value.trim() === q) results.replaceChildren(found.length ? rows(found.map((c) => ({ ...c, label: c.city, note: c.area, icon: "map-pin" })), finish) : el("p", "note", "Kota tidak ditemukan. Coba nama kecamatan atau kabupatennya.")); }), 200); });
  extra.append(from); return choice;
}
function pickDate() {
  const day = text(new Date(Date.now() + 30 * 864e5).toISOString().slice(0, 10), () => {}, { type: "date" }), name = text("", () => {}, { placeholder: "Misalnya UAS atau liburan", maxlength: 40 });
  const ok = line("Tambah", "check", () => { if (!day.value) return day.focus(); finish({ date: day.value, label: name.value.trim() || "Hitung hari" }); }, "main");
  const wait = openPicker("Hitung mundur ke hari apa?", "", () => results.replaceChildren(field("Nama", name), field("Tanggal", day), ok)); name.focus(); name.onkeydown = (e) => { if (e.key === "Enter") ok.click(); }; return wait;
}
const pickScene = guarded(async () => { const all = await api("/scenes"); return openPicker("Pilih scene", "", () => results.replaceChildren(rows(all.map((label) => ({ label, icon: "clapperboard" })), (x) => finish(x.label)))); });
async function pickProgram() {
  await loadApps();
  const known = apps.filter((x) => x.process).map((x) => ({ label: x.name, exe: x.process, icon: "app-window" })), have = new Set(known.map((x) => x.exe.toLowerCase()));
  const all = [...known, ...info.processes.filter((p) => !have.has(p)).map((p) => ({ label: programName(p), exe: p, icon: "app-window", note: "Sedang berjalan" }))];
  return openPicker("Pilih aplikasi", "Cari aplikasi", () => { const q = find.value.trim().toLowerCase(); results.replaceChildren(rows(all.filter((x) => matches(q, x.label, x.exe)).slice(0, 200), (x) => finish(x.exe))); });
}
function pickIcon(action) {
  const paint = () => {
    const q = find.value.trim().toLowerCase(), word = KATA[q] || q, out = [];
    const grid = (title, all) => { if (!all.length) return; const box = el("div", "icons"); box.append(...all.map((icon) => { const b = el("button"); b.append(makeTile({ kind: "", icon, label: "" })); b.title = icon.replace(/^\w+:/, ""); b.setAttribute("aria-label", b.title); b.onclick = () => finish(icon); return b; })); out.push(el("h3", "", title), box); };
    if (q && q.length <= 4) grid("Teks atau emoji", [/^[a-z0-9-]+$/.test(find.value.trim()) ? find.value.trim().toUpperCase() : find.value.trim()]);
    if (!q) grid("Pernah dipakai", [...new Set(doc.pages.flatMap((p) => pageButtons(p).flatMap((b) => [b, ...(b.action.buttons || [])])).map((b) => b.icon).filter((i) => /^(img|file):/.test(i || "")))]);
    grid("Simbol", info.icons.lucide.filter((n) => n.includes(word)).sort((x, y) => x.indexOf(word) - y.indexOf(word) || x.length - y.length).slice(0, 96));
    grid("Merek", info.icons.brand.filter((n) => n.includes(word)).map((n) => `brand:${n}`));
    results.replaceChildren(...out);
  };
  const wait = openPicker("Pilih ikon", "Cari, atau ketik emoji", paint);
  extra.append(line("Pakai foto", "image-up", () => chooseFile("image/png,image/jpeg,image/webp,image/gif,image/bmp", async (f) => finish((await api("/image", { method: "POST", body: f })).icon))));
  if (action?.type === "app") extra.append(line("Ikon asli", "app-window", guarded(async () => finish((await api("/app-icon", { method: "POST", body: JSON.stringify(action) })).icon))));
  if (action?.type === "folder") extra.append(line("Tampilkan isinya", "layout-grid", () => finish("")));
  return wait;
}
function chooseFile(accept, use) {
  const input = $("#file"); input.accept = accept; input.value = "";
  input.onchange = guarded(async () => { if (input.files[0]) await use(input.files[0]); });
  input.click();
}

/* ---------- preset ---------- */
const blank = (n) => place({ name: "Tab baru", icon: "layout-grid", buttons: [] }, n);
function goPreset(n) { let to = tabsIn(n)[0]; if (to === undefined) { to = doc.pages.push(blank(n)) - 1; commit(); } go(to); }
$("#preset").onclick = () => {
  const paint = () => {
    const box = el("div", "starts"), n = preset(), mine = doc.presets[n];
    const item = (name, icon, onclick) => { const b = el("button"); b.append(makeTile({ kind: "", icon, label: name }), el("span", "", name)); b.onclick = onclick; box.append(b); return b; };
    doc.presets.forEach((p, i) => item(p.name, p.icon, () => { goPreset(i); finish(null); }).setAttribute("aria-pressed", i === n));
    item("Tambah", "plus", () => { const next = doc.presets.push({ name: `Preset ${doc.presets.length + 1}`, icon: "layers" }) - 1; doc.pages.push(blank(next)); page = doc.pages.length - 1; folder = chosen = null; about = false; commit(); paint(); results.querySelector(".field input").select(); });
    const name = text(mine.name, (v) => { if (!v.trim()) return; mine.name = v; box.children[n].lastChild.textContent = v; commit(true); }, { maxlength: 24 });
    name.onkeydown = (e) => { if (e.key === "Enter") finish(null); };
    const out = [box, field("Nama preset ini", name), line("Ganti ikon", "pencil", async () => { const icon = await pickIcon(); if (icon) { mine.icon = icon; commit(); } $("#preset").click(); })];
    if (doc.presets.length > 1) out.push(line("Hapus preset ini", "trash-2", () => {
      doc.pages = doc.pages.filter((p) => presetOf(p) !== n).map((p) => (presetOf(p) > n ? place(p, presetOf(p) - 1) : p));
      doc.presets.splice(n, 1); page = 0; folder = chosen = null; about = false;
      if (!doc.pages.length) doc.pages.push(blank(0));
      page = tabsIn(Math.max(0, n - 1))[0] ?? 0; commit(); finish(null); snack(`${mine.name} dihapus`, "Urungkan", () => travel(past));
    }, "bad"));
    results.replaceChildren(...out);
  };
  openPicker("Preset", "", paint);
};

/* ---------- tab baru, simpan berkas, dan game ---------- */
$("#add-tab").onclick = async () => {
  const paint = () => {
    const box = el("div", "starts"), item = (name, icon, onclick) => { const b = el("button"); b.append(makeTile({ kind: "", icon, label: name }), el("span", "", name)); b.onclick = onclick; box.append(b); };
    item("Kosong", "plus", () => finish({ name: "Tab baru", icon: "layout-grid", buttons: [] }));
    for (const t of info.templates) item(t.name, t.icon, guarded(async () => finish(await api(`/template/${t.id}`))));
    item("Dari berkas", "upload", () => chooseFile(".json,application/json", async (f) => {
      let data; try { data = JSON.parse(await f.text()); } catch { /* ditangani di bawah */ }
      if (data?.deckit !== "tab" || !data.page?.name) throw new Error("Berkas ini bukan tab DecKit");
      if (confirm(`Tambahkan tab "${data.page.name}"? Tombolnya bisa membuka program di laptopmu. Lanjutkan hanya kalau kamu percaya pembuatnya.`)) finish(data.page);
    }));
    results.replaceChildren(box);
  };
  const made = await openPicker("Tambah tab", "", paint); if (!made) return;
  doc.pages.push(place(made, preset())); page = doc.pages.length - 1; folder = chosen = null; about = !made.buttons?.length; commit(); $("#panel .top input")?.select();
};
function exportPage() {
  const a = el("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify({ deckit: "tab", page: { ...current(), preset: undefined } }, null, 2)], { type: "application/json" }));
  a.download = `deckit-${current().name.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.json`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
$("#open-guard").onclick = () => {
  const own = () => doc.guard.filter((g) => !info.default_guard.some((d) => d.toLowerCase() === g.toLowerCase()));
  const paint = () => { const items = own(), change = () => { doc.guard = items; commit(); reopen(); };
    results.replaceChildren(el("p", "note", "Keyboard dan trackpad dari HP terkunci selama game ini berjalan, supaya akunmu aman."), programs(items, info.default_guard, change), addProgram(items, change)); };
  const reopen = () => openPicker("Game yang dilindungi", "", paint);
  reopen();
};

/* ---------- Pro ---------- */
const COLORS = ["#0a6683", "#2f6fde", "#7a4bd0", "#b0245a", "#c2410c", "#9a6b00", "#3f7d20", "#0f766e", "#5b6470"];
function colors(p) {
  const box = el("div", "swatches"), set = (v) => { if (!info.pro.active) return openPro(); put(p, "color", v); commit(); };
  const none = el("button", "none"); none.title = "Ikut tema"; none.setAttribute("aria-label", "Ikut tema"); none.setAttribute("aria-pressed", !p.color); none.onclick = () => set(null); box.append(none);
  for (const c of COLORS) { const b = el("button"); b.style.background = c; b.setAttribute("aria-label", `Warna ${c}`); b.setAttribute("aria-pressed", p.color === c); b.onclick = () => set(c); box.append(b); }
  if (info.pro.active) { const own = el("label", COLORS.includes(p.color) || !p.color ? "" : "on"), i = el("input"); i.type = "color"; i.value = p.color || "#0a6683"; i.title = "Warna lain"; i.onchange = () => set(i.value); own.append(i); box.append(own); }
  return box;
}
// Alat editor yang dipinjamkan ke layar Pro. Modulnya tidak ada di versi gratis.
async function loadPro() {
  if (!info.pro.available) return;
  $("#rules").hidden = false;
  try {
    const { default: setup } = await import("/edit-pro.js");
    extraPro = setup({ el, api, line, field, text, chips, toggle, mini, choice, clone, openPicker, finish, results, extra, guarded, setIcon, snack, find, rows, fromAddress, sites: SITES, programName, describe, summary, fields, pick, pickProgram, loadApps, openPro,
      apps: () => apps || [], doc: () => doc, commit, active: () => info.pro.active });
  } catch { /* layar tambahan tidak bisa dimuat; sisanya tetap jalan */ }
}
$("#rules").onclick = guarded(async () => { if (info.pro.active && extraPro) { await loadApps(); await extraPro.rules(); } else openPro(); });
const proCall = async (options) => { info.pro = await api("/pro", options); theme(info.pro.css); draw(); };
function openPro() {
  const paint = () => {
    const pro = info.pro, out = [];
    if (pro.active) out.push(el("p", "note", "DecKit Pro aktif di laptop ini. Terima kasih sudah mendukung."));
    else out.push(el("p", "note", "Semua yang ada di DecKit tetap gratis. Pro menambah lima hal ini, sekali beli, tanpa akun dan tanpa langganan."));
    if (!pro.active && (doc.rules.length || JSON.stringify(doc.pages).includes('"layout"'))) out.push(el("p", "note", "Susunan jendela dan aturan yang sudah kamu buat tetap tersimpan, dan berjalan lagi begitu Pro aktif."));
    const list = el("ul", "gains"); for (const [icon, name, text] of [["layout-panel-left", "Susunan jendela", "Satu tombol membuka beberapa aplikasi, masing-masing langsung di tempatnya. Word di kiri, browser di kanan, musik di layar kedua."], ["workflow", "Aturan otomatis", "Saat baterai menipis, beri tahu di HP. Saat jam delapan, buka semua untuk kerja. Kamu yang menentukan."], ["palette", "Empat tema baru", "Bentuk, huruf, dan rasa menekannya ikut berubah."], ["paintbrush", "Warna tiap tab", "Kuliah biru, gaming merah. Terlihat sekilas dari jauh."], ["activity", "Info laptop yang hidup", "Prosesor, memori, baterai, dan jaringan di tombolnya, lengkap dengan grafik kecil."]]) { const li = el("li"), i = el("i", "i"), t = el("span", "", name); setIcon(i, icon); t.append(el("small", "", text)); li.append(i, t); list.append(li); }
    if (!pro.active) out.push(list);
    const box = el("div", "themes"), use = guarded(async (id) => { if (!pro.active) return; await proCall({ method: "POST", body: JSON.stringify({ theme: id }) }); paint(); });
    for (const t of [{ id: "", name: "Beranda", about: "Tema bawaan", swatch: ["#eff3f2", "#ffffff", "#0a6683"] }, ...pro.themes]) { const b = el("button"), s = el("span", "sample"); s.style.background = t.swatch[0]; for (const c of t.swatch.slice(1)) { const d = el("i"); d.style.background = c; s.append(d); } const n = el("span", "", t.name); n.append(el("small", "", t.about)); b.append(s, n); b.disabled = !pro.active; b.setAttribute("aria-pressed", pro.active && pro.theme === t.id); b.onclick = () => use(t.id); box.append(b); }
    out.push(el("h3", "", "Tema"), box);
    if (pro.active) out.push(el("p", "note", "Susunan jendela ada di kelompok Alat, info laptop di kelompok Laptop, dan warna tab di pengaturan tab."), line("Lepas lisensi dari laptop ini", "log-out", guarded(async () => { await proCall({ method: "DELETE" }); paint(); })));
    else {
      if (info.links.toko) out.push(Object.assign(outside("Lihat DecKit Pro di toko", "shopping-bag", info.links.toko), { className: "line main" }));
      const code = text("", () => {}, { placeholder: "Tempel kode lisensi", maxlength: 4000 }), install = guarded(async (t) => { await proCall({ method: "POST", body: JSON.stringify({ code: t }) }); paint(); snack("DecKit Pro aktif"); });
      out.push(el("h3", "", "Sudah punya lisensi?"), line("Pilih berkas lisensi", "file-key", () => chooseFile(".lisensi,text/plain", async (f) => install((await f.text()).slice(0, 4000)))), field("Atau tempel kodenya", code), line("Aktifkan", "check", () => (code.value.trim() ? install(code.value) : code.focus())));
    }
    results.replaceChildren(...out);
  };
  return openPicker("DecKit Pro", "", paint);
}

/* ---------- tentang ---------- */
function outside(text, icon, url) { const a = el("a", "line"), i = el("i", "i"); setIcon(i, icon); a.append(i, el("span", "", text)); a.href = url; a.target = "_blank"; a.rel = "noreferrer"; return a; }
$("#version").onclick = () => openPicker("Tentang DecKit", "", () => {
  const box = el("div", "about"); box.append(el("p", "", `DecKit ${info.release}, oleh Tiara.`));
  if (info.links.dukung) { const give = outside("Traktir pembuatnya", "coffee", info.links.dukung); give.className = "line main give"; box.append(give, el("p", "note", "DecKit tetap gratis, dengan atau tanpa traktiran.")); }
  if (info.pro.available) box.append(el("p", "", info.pro.active ? "DecKit Pro aktif di laptop ini." : "Ada juga DecKit Pro: susunan jendela, aturan otomatis, tema baru, dan info laptop yang hidup."), line(info.pro.active ? "Atur DecKit Pro" : "Kenali DecKit Pro", "sparkles", () => openPro()));
  box.append(el("p", "note", "Cuaca dari MET Norway dan daftar kota dari GeoNames, keduanya CC BY 4.0."));
  results.replaceChildren(box);
});

/* ---------- mulai ---------- */
try {
  info = await api();
  setPhotos(info.photos); ({ version } = info); doc = { pages: info.pages, guard: info.guard, presets: info.presets, rules: info.rules, rules_paused: info.rules_paused };
  theme(info.pro.css); $("#link-phone").classList.toggle("main", !info.linked);
  $("#version").textContent = `Versi ${info.release}`;
  if (info.links.dukung) { $("#support").href = info.links.dukung; $("#support").hidden = false; }
  await loadPro();
  past.push(JSON.stringify(doc)); $("#app").hidden = false; draw(); loadApps().then(() => draw(chosen === null));
} catch (e) {
  if (e.code === 401) stop("Buka dari taskbar", 'Klik ikon DecKit di pojok kanan bawah layar.');
  else stop(e.code === 403 ? "Buka di laptop" : "Belum bisa dibuka", e.message);
}
