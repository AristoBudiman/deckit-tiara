import { setIcon, makeTile, setPhotos, lightDismiss, el, theme, tint, spark } from "/ui.js";
const $ = (s) => document.querySelector(s);
const store = {
  get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* mode privat */ } },
  del: (k) => { try { localStorage.removeItem(k); } catch { /* mode privat */ } },
};
const app = window.DecKitApp || null; // aplikasi Android; null di browser biasa
document.querySelectorAll("[data-icon]").forEach((el) => setIcon(el, el.dataset.icon));

/* ---------- preferensi HP ---------- */
const prefs = { haptic: true, effects: true, wake: true, dim: "3", theme: "auto", speed: "1.6", follow: true, media: "on" };
try { Object.assign(prefs, JSON.parse(store.get("prefs") || "{}")); } catch { /* pakai bawaan */ }
const calm = matchMedia("(prefers-reduced-motion:reduce)"), night = matchMedia("(prefers-color-scheme:dark)");
const lively = () => prefs.effects && !calm.matches;
const buzz = (p) => { if (prefs.haptic && navigator.vibrate) navigator.vibrate(p); };
let wakeLock = null;
async function keepAwake() {
  if (app) return app.awake(prefs.wake);
  if (!navigator.wakeLock) return;
  if (prefs.wake && !wakeLock && document.visibilityState === "visible") {
    try {
      wakeLock = await navigator.wakeLock.request("screen");
      wakeLock.addEventListener("release", () => { wakeLock = null; });
    } catch { /* baterai lemah: sistem menolak */ }
  } else if (!prefs.wake && wakeLock) wakeLock.release();
}
function applyPrefs() {
  document.body.classList.toggle("fx", prefs.effects);
  document.documentElement.dataset.theme = prefs.theme === "auto" ? (night.matches ? "dark" : "light") : prefs.theme;
  document.querySelector("meta[name=theme-color]").content = getComputedStyle(document.documentElement).getPropertyValue("--g").trim();
  store.set("prefs", JSON.stringify(prefs));
  keepAwake();
}
document.querySelectorAll("[data-pref]").forEach((el) => {
  const k = el.dataset.pref;
  if (el.type === "checkbox") el.checked = prefs[k]; else el.value = prefs[k];
  el.addEventListener("change", () => { prefs[k] = el.type === "checkbox" ? el.checked : el.value; applyPrefs(); placeMedia(true); paintTab(); buzz(10); });
});
night.addEventListener("change", () => { applyPrefs(); paintTab(); });
$("#wake-note").textContent = navigator.wakeLock || app ? "" : "Hanya tersedia lewat USB atau HTTPS";
if (!navigator.wakeLock && !app) $("[data-pref=wake]").disabled = true;
$("#open-settings").onclick = () => $("#settings").showModal();
lightDismiss();
document.querySelectorAll("[data-close]").forEach((b) => { b.onclick = () => b.closest("dialog").close(); });
$("#open-editor").onclick = () => { $("#settings").close(); send({ t: "open_editor" }, (r) => toast(r.msg, r.ok)); };
$("#fullscreen").hidden = !!app;
$("#fullscreen").onclick = async () => {
  $("#settings").close();
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen({ navigationUI: "hide" });
  } catch { toast("Browser ini tidak mendukung layar penuh", false); }
};

/* ---------- riak air: cincin dari titik sentuh, dan ikon di sekitarnya ikut terombang-ambing ---------- */
const water = $("#water");
function ripple(x, y, source) {
  if (!lively()) return;
  for (let k = 0; k < 2; k++) {
    const ring = document.createElement("i");
    ring.style.left = `${x}px`; ring.style.top = `${y}px`; ring.style.animationDelay = `${k * 130}ms`;
    ring.onanimationend = () => ring.remove();
    water.append(ring);
  }
  while (water.children.length > 8) water.firstChild.remove();
  for (const key of grid.children) {
    if (key === source) continue;
    const box = key.getBoundingClientRect(), dx = box.left + box.width / 2 - x, dy = box.top + box.height / 2 - y;
    const far = Math.hypot(dx, dy) || 1, force = 1 - far / 380;
    if (force <= 0) continue;
    key.firstChild.animate([{ transform: "none" }, { transform: `translate(${(dx / far) * force * 13}px,${(dy / far) * force * 13}px) scale(${1 - force * 0.09})` }, { transform: `translate(${(-dx / far) * force * 4}px,${(-dy / far) * force * 4}px) scale(${1 + force * 0.04})` }, { transform: "none" }],
      { duration: 560, delay: far * 0.85, easing: "ease-in-out" });
  }
}

/* ---------- toast ---------- */
function toast(text, ok = true, opts = {}) {
  const el = document.createElement("div");
  el.className = "toast" + (ok ? "" : " bad");
  const icon = document.createElement("i"); icon.className = "i"; setIcon(icon, ok ? "check" : "triangle-alert");
  const label = document.createElement("span"); label.textContent = text;
  el.append(icon, label);
  if (opts.button) { const b = document.createElement("button"); b.textContent = opts.button; b.onclick = () => { opts.onclick(); bye(); }; el.append(b); }
  const box = $("#toasts");
  while (box.children.length > 1 && !opts.button) { const old = [...box.children].find((c) => !c.querySelector("button")); if (!old) break; old.remove(); }
  box.append(el);
  if (!opts.button) el.onclick = () => bye();
  const bye = () => { el.classList.add("bye"); setTimeout(() => el.remove(), 220); };
  const timer = setTimeout(bye, opts.ms || (ok ? 1700 : 3600));
  return { label, bye: () => { clearTimeout(timer); bye(); } };
}
let pending = null;
function countdown(text, seconds) {
  pending?.stop();
  let left = seconds;
  const view = toast(`${text} dalam ${left} detik`, false, { ms: seconds * 1000, button: "Batal", onclick: () => { stop(); send({ t: "cancel_shutdown" }, (r) => toast(r.msg, r.ok)); } });
  const timer = setInterval(() => { left -= 1; if (left <= 0) return stop(); view.label.textContent = `${text} dalam ${left} detik`; buzz(15); }, 1000);
  const stop = () => { clearInterval(timer); view.bye(); pending = null; };
  pending = { stop };
}

/* ---------- koneksi ---------- */
const fromHash = new URLSearchParams(location.hash.slice(1)).get("t");
if (fromHash) { store.set("token", fromHash); history.replaceState(null, "", location.pathname); }
let token = app ? app.paired() : fromHash || store.get("token");
let ws = null, seq = 0, heard = 0, retry = 0, retryTimer = 0;
const waiting = new Map();
// Di aplikasi Android, sambungannya dipegang aplikasi: ia yang mencari laptop dan menyimpan token.
class AppSocket {
  constructor() { this.readyState = 0; app.open(); }
  send(text) { app.send(text); }
  close() { if (this.readyState < 3) { this.readyState = 3; app.close(); } }
}
window.deckitApp = (what, value) => {
  if (what === "open" && ws) { ws.readyState = 1; heard = Date.now(); }
  else if (what === "message") ws?.onmessage({ data: value });
  else if (what === "close" && ws) { ws.readyState = 3; ws.onclose({ code: value }); }
  else if (what === "pause") { ws = null; setLink(false); failWaiting(); }
  else if (what === "resume") { retry = 0; connect(); }
  else if (what === "nearby") $("#join").hidden = !app.scan && !value;
  else if (what === "update") offerUpdate(value);
  else if (what === "updateFailed") toast("Belum berhasil diperbarui", false);
  else if (what === "back") {
    const open = document.querySelector("dialog[open]");
    if (open) open.close(); else if (!$("#back").hidden) $("#back").click(); else return false;
    return true;
  }
  return false;
};
function setLink(on) { document.body.dataset.link = on ? "on" : "off"; }
function failWaiting() {
  for (const [, w] of waiting) { clearTimeout(w.timer); w.done({ ok: false, msg: "Koneksi ke laptop terputus" }); }
  waiting.clear();
}
function connect() {
  clearTimeout(retryTimer);
  if (!token) { $("#gate").hidden = false; return; }
  if (ws && ws.readyState < 2) return;
  const sock = ws = app ? new AppSocket() : new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  heard = Date.now();
  if (!app) sock.onopen = () => sock.send(JSON.stringify({ t: "auth", token }));
  sock.onmessage = (e) => { if (sock === ws) { heard = Date.now(); receive(JSON.parse(e.data)); } };
  sock.onclose = (e) => {
    if (sock !== ws) return;
    ws = null; setLink(false); failWaiting();
    if (e.code === 4401) { store.del("token"); store.del("deck"); token = null; $("#gate").hidden = false; return; }
    retryTimer = setTimeout(connect, e.code === 4429 ? 30000 : Math.min(500 * 2 ** retry++, 5000));
  };
}
function send(msg, done) {
  if (!ws || ws.readyState !== 1 || document.body.dataset.link !== "on") { done?.({ ok: false, msg: "Laptop belum tersambung" }); return; }
  msg.n = ++seq;
  if (done) waiting.set(msg.n, { done, timer: setTimeout(() => { waiting.delete(msg.n); done({ ok: false, msg: "Laptop tidak merespons" }); }, 45000) });
  ws.send(JSON.stringify(msg));
}
setInterval(() => {
  if (!ws || ws.readyState !== 1) return;
  if (Date.now() - heard > 12000) { const dead = ws; ws = null; dead.close(); setLink(false); failWaiting(); connect(); return; }
  ws.send('{"t":"ping"}');
}, 4000);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") { retry = 0; connect(); keepAwake(); } });
addEventListener("online", connect);

const handlers = {
  config(m) {
    retry = 0; setLink(true); $("#gate").hidden = true;
    const deck = JSON.stringify({ pages: m.pages, presets: m.presets, rev: m.rev, accounts: m.accounts || [], photos: m.photos || {}, css: m.css || "" });
    if (deck !== painted) { paintDeck(deck); store.set("deck", deck); }
    offerApp(m.apk);
    showVersions(m.version, m.apk);
    setTimer(m.timer);
    if (m.error) toast(m.error, false, { ms: 8000 });
  },
  timer(m) { setTimer(m); },
  notice(m) { chime(); buzz([120, 80, 120]); toast(m.text, true, { ms: 12000 }); },
  sound(m) { const w = waiting.get(m.n); if (w) { clearTimeout(w.timer); waiting.delete(m.n); } paintSound(m); },
  state(m) { state = m; followApp(); paintState(); },
  art(m) { art.hidden = !m.src; $("#art-empty").hidden = !!m.src; if (m.src) { art.src = m.src; art.style.animation = "none"; void art.offsetWidth; art.style.animation = ""; } else art.removeAttribute("src"); },
  level(m) { level = m.v; paintFader(); },
  result(m) { const w = waiting.get(m.n); if (w) { clearTimeout(w.timer); waiting.delete(m.n); w.done(m); } },
};
// Susunan terakhir disimpan di HP, jadi tombolnya tetap tampil saat laptop mati.
let painted = "";
function paintDeck(text) {
  const m = JSON.parse(text), open = folder;
  theme(m.css); painted = text; pages = m.pages; rev = m.rev; accounts = m.accounts; setPhotos(m.photos);
  presets = m.presets || [{ name: "", icon: "layers" }];
  const at = Number(store.get("page")) || 0;
  usePreset(Math.min(Number(store.get("preset")) || 0, presets.length - 1), at, 0); applyPrefs();
  const again = open && pages[page]?.buttons.find((b) => b.id === open.id && b.buttons);
  if (again) openFolder(again);
  if (app) for (const name of new Set(text.match(/(img|file):[a-z0-9-]+/g))) new Image().src = `/icons/${name.replace(":", "/")}.png`; // simpan ikon semua tab
}

/* ---------- aplikasi Android ---------- */
const offer = $("#offer");
function showOffer(title, later, href, main, onclick) {
  if (document.querySelector("dialog[open]")) return false;
  const button = offer.querySelector("button:not([data-close])");
  offer.querySelector("h2").textContent = title; offer.querySelector("[data-close]").textContent = later;
  $("#offer-get").hidden = $("#offer-open").hidden = !href; button.hidden = !!href;
  if (href) $("#offer-open").href = href; else { button.textContent = main; button.onclick = () => { offer.close(); onclick(); }; }
  offer.showModal();
  return true;
}
// Versi: 10203 berarti 1.2.3. Aplikasi lama belum bisa menyebutkan versinya sendiri.
const named = (v) => `${Math.floor(v / 10000)}.${Math.floor(v / 100) % 100}.${v % 100}`;
const mine = !app ? 0 : app.version ? app.version() : app.scan ? 10200 : 10100;
let offered = 0;
function startUpdate() {
  $("#settings").close();
  toast("Mengunduh. DecKit akan tertutup setelah diperbarui, lalu buka lagi", true, { ms: 7000 });
  app.update();
}
$("#update").onclick = startUpdate;
function offerUpdate(version) {
  if (!app || version <= mine) return;
  $("#update").hidden = false; $("#open-settings").classList.add("news");
  if (offered !== version && showOffer("Versi baru siap", "Nanti", null, `Perbarui ke ${named(version)}`, startUpdate)) offered = version;
}
function showVersions(laptop, newest) {
  $("#about small").textContent = !app ? `Laptop ${laptop}` : `Laptop ${laptop} · Aplikasi ${named(mine)}${newest > mine ? "" : ", sudah terbaru"}`;
  offerUpdate(newest);
}
let wantApp = !!fromHash || location.hash === "#app";
if (location.hash === "#app") history.replaceState(null, "", location.pathname);
function offerApp(version) {
  if (app || !version || !/Android/.test(navigator.userAgent) || !/^\d+(\.\d+){3}:\d+$/.test(location.host)) return;
  const href = `intent://pair?a=${location.host}&t=${encodeURIComponent(token)}#Intent;scheme=deckit;package=app.deckit.remote;S.browser_fallback_url=${encodeURIComponent(`${location.origin}/download/DecKit.apk`)};end`;
  const show = () => showOffer("Pakai aplikasi DecKit", "Lanjut di browser", href);
  $("#offer-get").href = "/download/DecKit.apk";
  for (const a of [$("#offer-get"), $("#offer-open")]) a.onclick = () => send({ t: "app_soon" }); // aplikasi yang baru dipasang boleh langsung tersambung
  $("#get-app").hidden = false; $("#get-app").onclick = () => { $("#settings").close(); show(); };
  if (wantApp) { wantApp = false; show(); }
}
if (app?.scan) {
  $("#join").hidden = $("#rescan").hidden = false;
  $("#how").textContent = "Di laptop, buka DecKit dan klik Sambungkan HP.";
  $("#join").onclick = () => app.scan();
  $("#rescan").onclick = () => { $("#settings").close(); app.scan(); };
} else if (app) { $("#join span").textContent = "Sambungkan"; $("#join").hidden = !app.nearby(); $("#join").onclick = () => app.join(); } // aplikasi 1.1.0

const receive = (m) => handlers[m.t]?.(m);

/* ---------- halaman & tombol ---------- */
const dim = $("#dim"), art = $("#art"), grid = $("#grid"), rail = $("#rail");
let presets = [], preset = 0, pages = [], page = 0, state = {}, level = 0, rev = "", folder = null, accounts = [];
const shown = () => (folder ? folder.buttons : pages[page]?.buttons || []);
const pill = document.createElement("i");
pill.id = "pill";
function movePill() {
  const on = rail.querySelector("[aria-current=true]"); if (!on) return;
  pill.style.width = `${on.offsetWidth}px`; pill.style.height = `${on.offsetHeight}px`;
  pill.style.transform = `translate(${on.offsetLeft}px,${on.offsetTop}px)`;
}
function buildRail() {
  rail.replaceChildren(pill, ...tabs().map((j) => {
    const q = pages[j];
    const b = document.createElement("button"), ic = document.createElement("i"), name = document.createElement("span");
    ic.className = "i"; setIcon(ic, q.icon, q.name); name.textContent = q.name; b.append(ic, name); b.dataset.page = j;
    b.onclick = () => { if (j !== page || !pad.hidden || folder) { buzz(8); homePage = null; showPage(j, j > page ? 1 : -1); } };
    return b;
  }));
}
new ResizeObserver(movePill).observe(rail);
// Preset: kumpulan tab. HP mengingat sendiri preset dan tab terakhirnya.
const tabs = () => pages.flatMap((p, i) => ((p.preset || 0) === preset ? [i] : []));
function usePreset(n, at, dir) {
  preset = n; store.set("preset", n);
  const many = presets.length > 1, b = $("#preset");
  document.body.classList.toggle("many", many); b.hidden = !many;
  setIcon(b.firstChild, presets[n].icon, presets[n].name); b.querySelector("span").textContent = presets[n].name; b.setAttribute("aria-label", `Preset ${presets[n].name}. Ganti preset`);
  buildRail();
  const mine = tabs(); at ??= Number(store.get(`page-${n}`));
  if (mine.length) showPage(mine.includes(at) ? at : mine[0], dir);
  else { page = -1; folder = null; togglePad(false); fill(dir); }
}
$("#preset").onclick = () => {
  buzz(8);
  $("#presets div").replaceChildren(...presets.map((p, n) => {
    const b = el("button"); b.append(makeTile({ kind: "", icon: p.icon, label: p.name }), el("span", "", p.name)); b.setAttribute("aria-pressed", n === preset);
    b.onclick = () => { buzz(12); $("#presets").close(); if (n !== preset) { homePage = null; usePreset(n, null, n > preset ? 1 : -1); } };
    return b;
  }));
  $("#presets").showModal();
};
function setHeading(text) {
  const el = $("#page-name"); if (el.textContent === text) return;
  el.textContent = text; el.classList.remove("swap"); void el.offsetWidth; el.classList.add("swap");
}
function showPage(i, dir) {
  if (!pages[i]) return;
  page = i; folder = null; store.set("page", i); store.set(`page-${preset}`, i);
  togglePad(false);
  [...rail.querySelectorAll("button")].forEach((b) => b.setAttribute("aria-current", Number(b.dataset.page) === i));
  rail.querySelector("[aria-current=true]").scrollIntoView({ block: "nearest", inline: "nearest" });
  movePill(); paintTab();
  fill(dir);
}
function paintTab() { tint(document.documentElement, pages[page]?.color); paintFader(); }
function fill(dir) {
  grid.style.setProperty("--dir", dir);
  const keys = shown().map(makeKey);
  grid.replaceChildren(...(keys.length ? keys : [el("p", "empty", `${folder ? "Folder" : page < 0 ? "Preset" : "Tab"} ini masih kosong. Isi lewat "Atur tombol" di laptop.`)]));
  grid.scrollTop = 0;
  $("#back").hidden = !folder;
  layout(); paintState();
}
function openFolder(b) { togglePad(false); folder = b; setHeading(b.label); fill(0); }
function closeFolder() { folder = null; setHeading(pages[page].name); fill(0); }
$("#back").onclick = () => { buzz(8); if (!pad.hidden) togglePad(false); else closeFolder(); };

// Pindah tab mengikuti program di layar laptop, lalu kembali saat programnya ditinggalkan.
let front = null, homePage = null;
function followApp() {
  const next = (state.front || []).find((i) => (pages[i]?.preset || 0) === preset) ?? null;
  if (next === front) return;
  front = next;
  if (!prefs.follow || document.querySelector("dialog[open]") || !pad.hidden) return;
  if (next !== null && next !== page && pages[next]) { homePage ??= page; showPage(next, next > page ? 1 : -1); }
  else if (next === null && homePage !== null) { const back = homePage; homePage = null; showPage(back, back > page ? 1 : -1); }
}
function makeKey(b, n) {
  const key = el("button", "key"), tile = makeTile(b, accounts);
  key.dataset.id = b.id; key.style.setProperty("--n", n);
  tile.append(el("span", "mark"));
  key.append(tile, el("span", b.label.length > 13 ? "name long" : "name", b.label));
  if (b.account) key.append(el("span", "acct", b.account));
  if (b.hold) key.setAttribute("aria-description", `Tahan: ${b.hold.label}`);
  const run = (what, hold) => {
    if (document.body.dataset.link !== "on" && what.kind !== "folder") { toast("Laptop belum tersambung", false); key.classList.add("fail"); setTimeout(() => key.classList.remove("fail"), 520); return; }
    const box = tile.getBoundingClientRect();
    ripple(box.left + box.width / 2, box.top + box.height / 2, key);
    if (PANELS[what.kind]) PANELS[what.kind]();
    else if (what.kind === "timer" && timer?.total && timer.label === what.label) openTimer();
    else if (what.kind === "folder") openFolder(b);
    else if (what.confirm) askConfirm({ ...what, icon: b.icon }, () => press({ ...what, id: b.id }, key, true, hold));
    else press({ ...what, id: b.id }, key, false, hold);
  };
  let holdTimer = 0, held = false;
  const release = () => { clearTimeout(holdTimer); key.classList.remove("down", "holding"); };
  key.addEventListener("pointerdown", (e) => {
    const box = tile.getBoundingClientRect(), x = (e.clientX - box.left) / box.width - 0.5, y = (e.clientY - box.top) / box.height - 0.5;
    const lean = (v) => `${Math.max(-1, Math.min(1, v * 2)) * 14}deg`;
    key.style.setProperty("--rx", lean(-y)); key.style.setProperty("--ry", lean(x));
    key.classList.add("down"); buzz(12); held = false;
    if (b.hold) { key.classList.add("holding"); holdTimer = setTimeout(() => { release(); if (swiped || !key.isConnected) return; held = true; buzz([15, 30, 25]); run(b.hold, true); }, 480); }
  });
  for (const ev of ["pointerup", "pointercancel", "pointerleave"]) key.addEventListener(ev, release);
  key.onclick = () => {
    if (swiped || held) { held = false; return; }
    run(b, false);
  };
  return key;
}
function press(b, key, confirmed, hold) {
  const quick = ["volume", "media"].includes(b.kind); // boleh diketuk beruntun
  if (!quick && key.classList.contains("busy")) return;
  if (!quick) key.classList.add("busy");
  send({ t: "press", id: b.id, rev, confirmed, hold }, (r) => {
    key.classList.remove("busy", "ok", "fail"); void key.offsetWidth;
    key.classList.add(r.ok ? "ok" : "fail"); setTimeout(() => key.classList.remove("ok", "fail"), 520);
    buzz(r.ok ? 8 : [30, 50, 30]);
    if (r.ok && r.countdown) countdown(r.msg, r.countdown);
    // Windows tidak mengizinkan jendela baru menutupi game yang berjalan sebagai admin.
    else if (r.ok && state.guard && ["app", "url", "multi"].includes(b.kind)) toast(`${b.label} dibuka. Kalau tidak terlihat, tekan Alt+Tab di laptop`, true, { ms: 4500 });
    else if (r.msg) toast(r.ok && !["volume", "mic", "media", "hotkey", "bluetooth", "output", "obs"].includes(b.kind) && r.msg ? `${b.label}: ${r.msg}` : r.msg, r.ok);
  });
}
function layout() {
  const count = shown().length, w = grid.clientWidth, h = grid.clientHeight, gap = 4;
  if (!w) return;
  if (!count) { grid.style.setProperty("--cols", 1); grid.style.setProperty("--row", "auto"); grid.style.alignContent = "center"; return; }
  const label = shown().some((b) => b.account) ? 42 : 28;
  let best = null;
  for (let cols = 3; cols <= 9; cols++) {
    const rows = Math.ceil(count / cols), cw = (w - gap * (cols - 1)) / cols, rh = (h - gap * (rows - 1)) / rows;
    if (cw < 76 && best) break;
    const icon = Math.min(cw - 20, rh - label - 8, w > 900 ? 92 : 68);
    if (!best || icon > best.icon + 1) best = { cols, icon, rh };
  }
  const size = Math.max(best.icon, 48), over = best.icon < 48;
  if (over) best.cols = Math.max(3, Math.min(6, Math.floor(w / 84)));
  // Kalau tidak muat, baris terakhir sengaja terlihat sebagian supaya jelas bisa digulir.
  const full = Math.max(1, Math.floor(h / (size + label) - 0.4)), peek = Math.max(size + label, h / (full + 0.4));
  grid.style.setProperty("--cols", best.cols); grid.style.setProperty("--ic", `${size}px`);
  const row = over ? peek : Math.min(best.rh, size + label + 34);
  grid.style.setProperty("--row", `${row}px`); grid.style.setProperty("--top", `${Math.max(4, (row - size - label) / 2)}px`);
  grid.style.alignContent = over ? "start" : "center";
}
new ResizeObserver(layout).observe(grid);

let swipe = null, swiped = false;
$("#stage").addEventListener("pointerdown", (e) => { swiped = false; if (!pad.hidden) return; swipe = { x: e.clientX, y: e.clientY }; });
$("#stage").addEventListener("pointermove", (e) => {
  if (!swipe || !e.buttons) return;
  const dx = e.clientX - swipe.x, dy = e.clientY - swipe.y;
  if (Math.abs(dx) > 55 && Math.abs(dx) > Math.abs(dy) * 1.6) {
    swipe = null; swiped = true; setTimeout(() => { swiped = false; }, 400);
    const all = tabs(), next = all[all.indexOf(page) + (dx < 0 ? 1 : -1)];
    if (folder) { buzz(8); closeFolder(); }
    else if (pages[next]) { homePage = null; buzz(8); showPage(next, dx < 0 ? 1 : -1); }
  }
});
for (const ev of ["pointerup", "pointercancel"]) addEventListener(ev, () => { swipe = null; });

/* ---------- trackpad ---------- */
const pad = $("#pad"), surface = $("#surface"), bead = $("#bead"), fingers = new Map();
let gesture = null, moveX = 0, moveY = 0, wheel = 0, padTimer = 0;
function togglePad(open) {
  const same = pad.hidden === !open;
  pad.hidden = !open; grid.inert = open; grid.style.visibility = open ? "hidden" : "";
  $("#open-pad").setAttribute("aria-pressed", open);
  setHeading(open ? "Trackpad" : folder?.label || pages[page]?.name || "");
  $("#back").hidden = !open && !folder;
  if (!open) { fingers.clear(); gesture = null; surface.classList.remove("on", "two"); }
  if (!same) buzz(8);
}
$("#open-pad").onclick = () => togglePad(pad.hidden);
$("#close-pad").onclick = () => togglePad(false);
// Gerakan dikumpulkan dulu supaya jaringan tidak kebanjiran pesan.
function flushPad() {
  padTimer = 0;
  const dx = Math.trunc(moveX), dy = Math.trunc(moveY), scroll = Math.trunc(wheel);
  moveX -= dx; moveY -= dy; wheel -= scroll;
  if ((dx || dy || scroll) && ws?.readyState === 1 && !state.guard) ws.send(JSON.stringify({ t: "pad", dx, dy, scroll }));
}
const queuePad = () => { if (!padTimer) padTimer = setTimeout(flushPad, 16); };
function padClick(click) {
  clearTimeout(padTimer); flushPad(); buzz(click === "left" ? 12 : [10, 40, 10]);
  send({ t: "pad", click }, quiet);
}
function placeBead(e) {
  const box = surface.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top;
  bead.style.transform = `translate(${x}px,${y}px)`;
  surface.style.setProperty("--x", `${x}px`); surface.style.setProperty("--y", `${y}px`);
}
surface.addEventListener("pointerdown", (e) => {
  if (state.guard) return;
  surface.setPointerCapture(e.pointerId);
  fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (fingers.size === 1) { gesture = { t: performance.now(), path: 0, most: 1, x: e.clientX, y: e.clientY }; placeBead(e); }
  else if (gesture) gesture.most = Math.max(gesture.most, fingers.size);
  surface.classList.add("on"); surface.classList.toggle("two", fingers.size > 1);
});
surface.addEventListener("pointermove", (e) => {
  const last = fingers.get(e.pointerId); if (!last || !gesture) return;
  const dx = e.clientX - last.x, dy = e.clientY - last.y;
  last.x = e.clientX; last.y = e.clientY; gesture.path += Math.hypot(dx, dy);
  if (gesture.path < 6) return; // jari yang sekadar mengetuk selalu sedikit bergeser
  if (gesture.most > 1) wheel += (dy / fingers.size) * 5;
  else { moveX += dx * prefs.speed; moveY += dy * prefs.speed; }
  placeBead(e); queuePad();
});
for (const ev of ["pointerup", "pointercancel"]) surface.addEventListener(ev, (e) => {
  if (!fingers.delete(e.pointerId) || fingers.size) return;
  surface.classList.remove("on", "two");
  if (ev === "pointerup" && gesture && gesture.path < 6 && performance.now() - gesture.t < 300) { ripple(gesture.x, gesture.y); padClick(gesture.most > 1 ? "right" : "left"); }
  gesture = null;
});
document.querySelectorAll("[data-click]").forEach((b) => { b.onclick = () => padClick(b.dataset.click); });

/* ---------- konfirmasi tahan ---------- */
const dlg = $("#confirm"), hold = $("#hold");
let holdTimer = 0, onHeld = null;
function askConfirm(b, go) {
  onHeld = go;
  setIcon($("#confirm-icon"), b.icon, b.label);
  $("#confirm-title").textContent = `${b.label}?`;
  $("#confirm-text").textContent = ["shutdown", "restart"].includes(b.cmd) ? "Simpan dulu pekerjaanmu. Ada jeda 10 detik untuk membatalkan." : b.cmd === "sleep" ? "HP akan terputus sampai PC dibangunkan lagi." : "Aksi ini langsung dijalankan di PC.";
  dlg.showModal();
}
const holdStart = (e) => { if (e.repeat || holdTimer) return; hold.classList.add("on"); buzz(15); holdTimer = setTimeout(() => { holdStop(); dlg.close(); buzz([20, 30, 40]); onHeld?.(); }, 900); };
const holdStop = () => { clearTimeout(holdTimer); holdTimer = 0; hold.classList.remove("on"); };
hold.addEventListener("pointerdown", holdStart);
for (const ev of ["pointerup", "pointerleave", "pointercancel", "blur"]) hold.addEventListener(ev, holdStop);
hold.addEventListener("keydown", (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); holdStart(e); } });
hold.addEventListener("keyup", holdStop);
hold.addEventListener("contextmenu", (e) => e.preventDefault());
dlg.addEventListener("close", holdStop);

/* ---------- status ---------- */
const fader = $("#fader"), curve = $("#fader canvas"), pen = curve.getContext("2d");
let dragVol = null, dragUntil = 0, swell = 0, phase = 0, waving = 0;
const shownVol = () => (dragVol !== null && (fader.classList.contains("drag") || Date.now() < dragUntil) ? dragVol : state.volume ?? 0);
// Bagian yang terisi menjadi ombak, tingginya mengikuti suara yang sedang diputar.
function drawWave() {
  const d = Math.min(devicePixelRatio || 1, 2), w = fader.clientWidth, hh = fader.clientHeight, css = getComputedStyle(fader);
  if (curve.width !== Math.round(w * d) || curve.height !== Math.round(hh * d)) { curve.width = Math.round(w * d); curve.height = Math.round(hh * d); }
  pen.setTransform(d, 0, 0, d, 0, 0); pen.clearRect(0, 0, w, hh);
  const mid = hh / 2, knob = 10 + (w - 20) * (shownVol() / 100), dragging = fader.classList.contains("drag");
  pen.lineCap = "round"; pen.lineWidth = 5;
  pen.strokeStyle = css.getPropertyValue("--l"); pen.beginPath(); pen.moveTo(Math.min(knob + 8, w - 4), mid); pen.lineTo(w - 4, mid); pen.stroke();
  pen.strokeStyle = css.getPropertyValue(state.muted ? "--l" : "--a"); pen.beginPath(); pen.moveTo(4, mid);
  for (let x = 4; x <= knob; x += 2) pen.lineTo(x, mid + Math.sin(x / 6.5 - phase) * swell * Math.min(1, (x - 4) / 14, (knob - x) / 14));
  pen.stroke();
  pen.fillStyle = css.getPropertyValue(state.muted ? "--s" : "--p"); pen.beginPath(); pen.arc(knob, mid, dragging ? 11 : 9, 0, 7); pen.fill();
}
let skip = false;
function waveLoop() {
  waving = 0;
  skip = !skip; // setengah laju layar sudah halus dan lebih hemat baterai
  if (skip && swell) { waving = requestAnimationFrame(waveLoop); return; }
  const live = lively() && state.media?.playing && !state.muted && document.visibilityState === "visible" && dim.hidden;
  const goal = live ? 1.6 + Math.sqrt(level) * 6 : 0;
  swell += (goal - swell) * 0.26; phase += 0.26;
  if (!live && swell < 0.1) swell = 0;
  drawWave();
  if (live || swell) waving = requestAnimationFrame(waveLoop);
}
function paintFader() { if (!waving) waving = requestAnimationFrame(waveLoop); }
new ResizeObserver(paintFader).observe(fader);
function paintState() {
  const s = state, running = new Set(s.running || []);
  $("#cpu").textContent = s.cpu == null ? "–" : `${s.cpu}%`;
  $("#ram").textContent = s.ram == null ? "–" : `${s.ram}%`;
  $("#bat-box").hidden = s.battery == null; $("#bat").textContent = `${s.battery}%`;
  setIcon($("#bat-icon"), s.plugged ? "battery-charging" : "battery");
  $("#guard").hidden = !s.guard;
  const m = s.media, title = $("#title"), text = m ? m.title : "Belum ada media";
  if (title.firstChild.textContent !== text) {
    title.firstChild.textContent = text; title.classList.remove("long");
    const over = title.firstChild.offsetWidth - title.clientWidth;
    if (over > 2) { title.style.setProperty("--shift", `${-over}px`); title.style.setProperty("--t9", `${4 + over / 18}s`); title.classList.add("long"); }
  }
  $("#artist").textContent = m ? m.artist : "Putar sesuatu di laptop";
  $("#progress").style.setProperty("--p1", m && m.duration ? Math.min(m.position / m.duration, 1) : 0);
  document.querySelectorAll(".seek").forEach((b) => { b.disabled = !m?.seek; if (m?.seek) b.querySelector("b").textContent = m.seek; });
  setIcon($("#play .i"), m?.playing ? "pause" : "play"); $("#play").classList.toggle("playing", !!m?.playing);
  placeMedia();
  surface.classList.toggle("locked", !!s.guard);
  $("#pad-title").textContent = s.guard ? "Terkunci selama game berjalan" : "Geser untuk menggerakkan kursor";
  $("#pad-text").textContent = s.guard ? "Supaya akun game kamu tetap aman" : "Ketuk untuk klik. Dua jari untuk menggulir atau klik kanan.";
  $("#volume").classList.toggle("muted", !!s.muted);
  setIcon($("#mute .i"), s.muted ? "volume-x" : "volume-2");
  $("#vol").textContent = s.volume == null ? "–" : Math.round(shownVol());
  fader.setAttribute("aria-valuenow", Math.round(shownVol()));
  paintFader();
  for (const b of shown()) {
    const key = grid.querySelector(`[data-id="${b.id}"]`); if (!key) continue;
    key.classList.toggle("running", running.has(b.id));
    key.classList.toggle("locked", ["hotkey", "trackpad"].includes(b.kind) && !!s.guard);
    const icon = key.querySelector(".tile > .i"); if (!icon) continue;
    const live = s.info?.[b.id];
    if (live) { key.querySelector(".tile > b").textContent = live.text; if (live.icon) setIcon(icon, live.icon); if (live.word) key.setAttribute("aria-label", `${b.label}: ${live.text} ${live.word}`); }
    if (["date", "stat"].includes(b.kind) && live) { const t = key.querySelector(".tile"); t.dataset.word = live.word; if (b.kind === "stat") spark(t, live.spark); }
    if (b.kind === "mic") { key.classList.toggle("off", !!s.mic_muted); setIcon(icon, s.mic_muted ? "mic-off" : b.icon, b.label); }
    if (b.kind === "volume" && b.cmd === "mute") key.classList.toggle("off", !!s.muted);
    if (b.kind === "media" && b.cmd === "playpause") setIcon(icon, m?.playing ? "pause" : b.icon, b.label);
  }
}
const quiet = (r) => { if (!r.ok) { toast(r.msg, false); buzz([30, 50, 30]); } };
document.querySelectorAll("[data-media]").forEach((b) => { b.onclick = () => {
  buzz(12);
  const box = b.getBoundingClientRect(), cmd = b.dataset.media;
  ripple(box.left + box.width / 2, box.top + box.height / 2);
  if (["back", "forward"].includes(cmd)) { b.classList.add(`spin-${cmd}`); setTimeout(() => b.classList.remove(`spin-${cmd}`), 200); }
  send({ t: "media", cmd: b.dataset.media }, quiet); }; });
$("#mute").onclick = () => { buzz(12); send({ t: "mute" }, quiet); };

// Kirim nilai terbaru hanya setelah laptop menjawab yang sebelumnya, jadi perintah tidak pernah menumpuk.
function latest(make) {
  let next = null, waitingFor = false;
  const go = () => {
    if (waitingFor || next === null) return;
    const v = next; next = null; waitingFor = true;
    send(make(v), (r) => { waitingFor = false; if (!r.ok) next = null; quiet(r); go(); });
  };
  return (v) => { next = v; go(); };
}
const sendVolume = latest((v) => ({ t: "volume", v }));
function setVolume(v) {
  v = Math.max(0, Math.min(100, Math.round(v)));
  if (dragVol !== v && v % 5 === 0) buzz(4);
  dragVol = v; dragUntil = Date.now() + 1300; $("#vol").textContent = v; fader.setAttribute("aria-valuenow", v); paintFader();
  sendVolume(v);
}
const volAt = (e) => { const r = fader.getBoundingClientRect(); return ((e.clientX - r.left) / r.width) * 100; };
fader.addEventListener("pointerdown", (e) => { fader.setPointerCapture(e.pointerId); fader.classList.add("drag"); setVolume(volAt(e)); });
fader.addEventListener("pointermove", (e) => { if (fader.classList.contains("drag")) setVolume(volAt(e)); });
for (const ev of ["pointerup", "pointercancel"]) fader.addEventListener(ev, () => { fader.classList.remove("drag"); paintFader(); });
fader.addEventListener("keydown", (e) => { const d = { ArrowUp: 4, ArrowRight: 4, ArrowDown: -4, ArrowLeft: -4 }[e.key]; if (d) { e.preventDefault(); setVolume(shownVol() + d); } });

/* ---------- kotak media: tampil, sembunyi, atau hanya saat ada media ---------- */
let mediaSeen = -Infinity;
function placeMedia(now) {
  if (state.media) mediaSeen = performance.now();
  // Jeda beberapa detik supaya kotaknya tidak berkedip saat lagu berganti.
  const hide = prefs.media === "off" || (prefs.media === "auto" && !state.media && (now || performance.now() - mediaSeen > 8000));
  if (hide === document.body.classList.contains("no-media")) return;
  document.body.classList.toggle("no-media", hide);
  $("#bar-sound").hidden = !hide;
  if (hide) $("#sound h2").after($("#volume")); else $("#console").append($("#volume")); // volume utama pindah ke panel Suara
  paintFader();
}
$("#bar-sound").onclick = () => { buzz(8); openSound(); };

/* ---------- panel Suara ---------- */
const sound = $("#sound");
function openSound() { if (!sound.open) sound.showModal(); refreshSound(); }
function refreshSound() { send({ t: "sound" }, (r) => { if (!r.ok) { sound.close(); quiet(r); } }); }
$("#open-sound").onclick = () => { buzz(8); openSound(); };
function paintSound(m) {
  $("#outputs").replaceChildren(...(m.outputs.length > 1 ? m.outputs : []).map((d) => {
    const b = el("button"), ic = el("i", "i"), short = d.name.replace(/\s*\(.*\)$/, "");
    setIcon(ic, /head|ear|buds|airpods|phone/i.test(d.name) ? "headphones" : /nvidia|hdmi|display|monitor/i.test(d.name) ? "monitor" : "speaker");
    b.append(ic, el("span", "", m.outputs.filter((x) => x.name.startsWith(short)).length > 1 ? d.name : short)); b.setAttribute("aria-pressed", d.on);
    b.onclick = () => { buzz(12); send({ t: "output", id: d.id }, (r) => { quiet(r); refreshSound(); }); };
    return b;
  }));
  $("#mixer").replaceChildren(...m.apps.map((a) => {
    const row = el("div", "track"), mute = el("button"), range = el("input"), push = latest((v) => ({ t: "app_volume", id: a.id, v }));
    mute.append(makeTile({ kind: "", icon: a.icon, label: a.name })); mute.setAttribute("aria-label", `Bisukan ${a.name}`);
    Object.assign(range, { type: "range", min: 0, max: 100, value: a.volume }); range.setAttribute("aria-label", a.name);
    const paint = () => { row.classList.toggle("muted", a.muted); range.style.setProperty("--v", `${range.value}%`); };
    mute.onclick = () => { buzz(12); a.muted = !a.muted; paint(); send({ t: "app_volume", id: a.id, muted: a.muted }, quiet); };
    range.oninput = () => { a.muted = false; paint(); push(Number(range.value)); };
    const right = el("div"); right.append(el("span", "", a.name), range); row.append(mute, right); paint(); return row;
  }), ...(m.apps.length ? [] : [el("p", "", "Belum ada aplikasi yang bersuara")]));
}

/* ---------- kirim teks ---------- */
const clip = $("#clip"), clipText = $("#clip-text"), isLink = (t) => /^https?:\/\/\S+$/.test(t.trim());
function openClip() { $("#clip-got").hidden = true; clipText.value = ""; clip.showModal(); }
$("#open-clip").onclick = () => { buzz(8); openClip(); };
clipText.oninput = () => { $("#clip-got").hidden = true; };
$("#clip-send").onclick = () => {
  if (!clipText.value.trim()) return clipText.focus();
  send({ t: "clip_send", text: clipText.value }, (r) => { toast(r.msg, r.ok); buzz(r.ok ? 8 : [30, 50, 30]); if (r.ok) clip.close(); });
};
$("#clip-get").onclick = () => send({ t: "clip_get" }, (r) => {
  if (!r.ok) return quiet(r);
  clipText.value = r.text; $("#clip-got").hidden = false; $("#clip-open").hidden = !isLink(r.text);
  if (isLink(r.text)) $("#clip-open").href = r.text.trim();
});
$("#clip-copy").onclick = async () => {
  // navigator.clipboard hanya ada di HTTPS, jadi alamat Wi-Fi biasa memakai cara lama.
  let ok = false;
  if (app) { app.copy(clipText.value); ok = true; }
  else try { await navigator.clipboard.writeText(clipText.value); ok = true; } catch { clipText.focus(); clipText.select(); ok = document.execCommand("copy"); }
  toast(ok ? "Tersalin di HP" : "Tekan lama teksnya untuk menyalin", ok); if (ok) clip.close();
};

/* ---------- timer ---------- */
let timer = null;
const timeDlg = $("#time"), left = () => (timer.paused ? timer.left : Math.max(0, timer.left - (performance.now() - timer.at) / 1000));
const mmss = (s) => { s = Math.ceil(s); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; return `${h ? `${h}:${String(m).padStart(2, "0")}` : m}:${String(s % 60).padStart(2, "0")}`; };
function setTimer(m) {
  if (!m) return;
  timer = { ...m, at: performance.now() };
  if (m.done) { chime(); buzz([200, 100, 200, 100, 400]); dim.hidden = true; toast(`${m.label} selesai`, true, { ms: 8000 }); }
  if (!m.total && timeDlg.open) timeDlg.close();
  paintTimer();
}
function paintTimer() {
  const on = !!timer?.total, text = on ? mmss(left()) : "";
  $("#timer").hidden = !on; $("#timer b").textContent = text; $("#timer").classList.toggle("paused", on && timer.paused);
  if (!on) return;
  $("#dial b").textContent = text; $("#time h2").textContent = timer.label; $("#arc").style.strokeDashoffset = 1 - left() / timer.total;
  setIcon($("#time-toggle .i"), timer.paused ? "play" : "pause"); $("#time-toggle span").textContent = timer.paused ? "Lanjut" : "Jeda";
}
function openTimer() { paintTimer(); timeDlg.showModal(); }
$("#timer").onclick = () => { buzz(8); openTimer(); };
$("#time-toggle").onclick = () => { buzz(12); send({ t: "timer", cmd: timer.paused ? "resume" : "pause" }, quiet); };
document.querySelectorAll("[data-timer]").forEach((b) => { b.onclick = () => { buzz(12); send({ t: "timer", cmd: b.dataset.timer }, quiet); }; });
let speaker = null;
addEventListener("pointerdown", () => { speaker ??= new AudioContext(); if (speaker.state === "suspended") speaker.resume(); }); // browser baru boleh berbunyi setelah disentuh
function chime() {
  if (speaker?.state !== "running") return;
  [659, 784, 988, 784, 988].forEach((hz, i) => {
    const o = speaker.createOscillator(), g = speaker.createGain(), t = speaker.currentTime + i * 0.24;
    o.frequency.value = hz; g.gain.setValueAtTime(0.25, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.5); o.connect(g).connect(speaker.destination); o.start(t); o.stop(t + 0.5);
  });
}
const PANELS = { trackpad: () => togglePad(true), mixer: openSound, clip: openClip };

/* ---------- jam & mode redup ---------- */
let active = Date.now(), minute = "";
function tick() {
  const t = new Date().toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" }).replace(".", ":");
  $("#clock").textContent = t; paintTimer();
  if (prefs.dim !== "0" && dim.hidden && Date.now() - active > prefs.dim * 60000 && !document.querySelector("dialog[open]")) dim.hidden = false;
  if (!dim.hidden) {
    dim.querySelector("b").textContent = t;
    dim.querySelector("small").textContent = state.media?.playing ? `${state.media.title} · ${state.media.artist}` : "Sentuh untuk membuka";
    if (minute !== t) { minute = t; dim.style.setProperty("--dx", `${8 + Math.random() * 42}%`); dim.style.setProperty("--dy", `${10 + Math.random() * 60}%`); }
  }
}
addEventListener("pointerdown", () => { active = Date.now(); }, true);
addEventListener("keydown", () => { active = Date.now(); dim.hidden = true; }, true);
dim.onclick = () => { dim.hidden = true; };
setInterval(tick, 1000); tick();
setInterval(() => placeMedia(), 2000);
addEventListener("contextmenu", (e) => { if (e.target.closest("#deck")) e.preventDefault(); });

applyPrefs();
const last = token && store.get("deck");
placeMedia(true);
if (last) try { paintDeck(last); } catch { store.del("deck"); }
connect();
