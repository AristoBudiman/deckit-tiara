// Dipakai bersama oleh deck di HP dan editor di laptop.
/* ---------- ikon ---------- */
export function setIcon(el, name, label = "") {
  if (el.dataset.now === name) return;
  el.dataset.now = name;
  const ok = /^(brand:|img:|file:)?[a-z0-9-]+$/.test(name);
  el.classList.remove("pic"); el.style.backgroundImage = "";
  const letter = () => { el.classList.remove("pic"); el.style.backgroundImage = ""; el.classList.add("text"); el.style.maskImage = el.style.webkitMaskImage = "none"; el.textContent = ok || !name ? (label[0] || "?").toUpperCase() : name; };
  if (!ok) return letter(); // emoji atau teks bebas
  const pic = /^(img|file):/.test(name);
  const url = pic ? `/icons/${name.replace(":", "/")}.png` : name.startsWith("brand:") ? `/icons/brand/${name.slice(6)}.svg` : `/icons/lucide/${name}.svg`;
  el.classList.remove("text"); el.textContent = "";
  el.classList.toggle("pic", pic);
  el.style.maskImage = el.style.webkitMaskImage = pic ? "none" : `url(${url})`;
  if (pic) el.style.backgroundImage = `url(${url})`;
  const probe = new Image();
  probe.onerror = () => { if (el.dataset.now === name) letter(); };
  probe.src = url;
}
// Warna asli merek untuk latar ikonnya. Ikon lain memakai warna tema.
const BRAND = { steam: "#1b4a78", f1: "#e10600", ea: "#e5372c", discord: "#5865f2", obsstudio: "#3b3a3f", nvidia: "#5a8f00", claude: "#cf6a48", youtube: "#ff0033", youtubemusic: "#e0002d", spotify: "#148a3f", netflix: "#c8070f", canva: "#0097a7", googlechrome: "#1a73e8", bilibili: "#0a94c9", googledocs: "#2b6de0", googlecolab: "#d97706", googlegemini: "#3b6fe0", googledrive: "#1e7d46", googleclassroom: "#137a44", googlemeet: "#00806a", gmail: "#d93025", github: "#24292f", whatsapp: "#128c4a", telegram: "#1f8fc9", figma: "#c0391b", tiktok: "#161616", vlcmediaplayer: "#e06c00", postgresql: "#336791", docker: "#1d63ed", twitch: "#7c3aed", epicgames: "#2b2b2e", valorant: "#e0404c", instagram: "#c72c73", facebook: "#1866d6", reddit: "#e03d00", zoom: "#1f6fe5", line: "#05a344" };
export const ACCOUNTS = ["#2f6fde", "#c2410c", "#15803d", "#8b3fc4", "#b0245a", "#0f766e"];
// Huruf pembeda akun, dari kata terakhir namanya: "Rani" jadi R, "Rani Kantor" dan "Rani Kuliah" jadi Ka dan Ku.
function initial(name, others) {
  const short = (s, n) => { const w = s.trim().split(/\s+/).pop(); return w.slice(0, n).toLowerCase(); };
  const clash = others.some((o) => o !== name && short(o, 1) === short(name, 1));
  const text = short(name, clash ? 2 : 1) || "?";
  return text[0].toUpperCase() + text.slice(1);
}
export function el(tag, cls = "", text = "") { const x = document.createElement(tag); if (cls) x.className = cls; x.textContent = text; return x; }

function paintTile(tile, b) {
  const icon = el("i", "i");
  setIcon(icon, b.icon, b.label);
  if (b.icon.startsWith("brand:")) { tile.style.setProperty("--b", BRAND[b.icon.slice(6)] || "#4b4b52"); tile.style.setProperty("--f", "#fff"); }
  tile.append(icon);
}
let photos = {};
export const setPhotos = (all) => { photos = all || {}; };
// Ketuk di luar jendela kecil untuk menutupnya, seperti aplikasi HP pada umumnya.
export function lightDismiss() {
  let outside = false;
  const beyond = (e, d) => { const r = d.getBoundingClientRect(); return e.target === d && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom); };
  for (const d of document.querySelectorAll("dialog")) {
    d.addEventListener("pointerdown", (e) => { outside = beyond(e, d); });
    d.addEventListener("click", (e) => { if (outside && beyond(e, d)) d.close(); outside = false; });
  }
}
/* ---------- warna dan gerak tambahan ---------- */
const parts = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const light = (c) => { const [r, g, b] = c.map((v) => { const x = v / 255; return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const contrast = (x, y) => { const [a, b] = [light(x), light(y)].sort((m, n) => n - m); return (a + 0.05) / (b + 0.05); };
// Warna tab pilihan pemakai, digelapkan atau diterangkan sampai tetap terbaca di atas ubin.
export function tint(root, color) {
  for (const k of ["--a", "--on"]) root.style.removeProperty(k);
  if (!color) return;
  const style = getComputedStyle(root), base = parts(style.getPropertyValue("--c").trim().replace(/^#(.)(.)(.)$/, "#$1$1$2$2$3$3")), to = light(base) > 0.3 ? 0 : 255;
  let c = parts(color); for (let i = 0; i < 20 && contrast(c, base) < 4.5; i++) c = c.map((v) => Math.round(v + (to - v) * 0.12));
  root.style.setProperty("--a", `rgb(${c.join()})`); root.style.setProperty("--on", contrast(c, [255, 255, 255]) >= 4.5 ? "#fff" : "#10181c");
}
export function theme(css) { let s = document.getElementById("theme-css"); if (!css) return s?.remove(); if (!s) { s = document.createElement("style"); s.id = "theme-css"; document.head.append(s); } if (s.textContent !== css) s.textContent = css; }
// Grafik kecil di belakang angka: nilai 0 sampai 1, yang terbaru di kanan.
export function spark(tile, values) {
  let s = tile.querySelector("svg.spark"); if (!values?.length) return s?.remove();
  if (!s) { s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.classList.add("spark"); s.setAttribute("viewBox", "0 0 100 100"); s.setAttribute("preserveAspectRatio", "none"); s.append(document.createElementNS(s.namespaceURI, "path")); tile.prepend(s); }
  const step = 100 / Math.max(1, values.length - 1); s.firstChild.setAttribute("d", `M0 100${values.map((v, i) => `L${(i * step).toFixed(1)} ${(100 - v * 62).toFixed(1)}`).join("")}L100 100Z`);
}
// Ubin ikon sebuah tombol. Folder menampilkan isinya, tombol web menampilkan lencana akun.
export function makeTile(b, accounts = []) {
  const tile = el("span", "tile");
  if (b.kind === "folder" && !b.icon && b.buttons?.length) {
    tile.classList.add("folder");
    for (const child of (b.buttons || []).slice(0, 4)) { const mini = el("span", "mini"); paintTile(mini, child); tile.append(mini); }
  } else paintTile(tile, b.icon || b.kind !== "folder" ? b : { ...b, icon: "folder" });
  if (b.account) {
    const photo = photos[b.accountId], badge = el("span", "badge", photo ? "" : initial(b.account, accounts));
    if (photo) { const img = el("img"); img.src = photo; img.alt = ""; img.draggable = false; badge.classList.add("photo"); badge.append(img); }
    badge.style.background = ACCOUNTS[Math.max(0, accounts.indexOf(b.account)) % ACCOUNTS.length];
    tile.append(badge);
  }
  if (["weather", "date", "stat"].includes(b.kind)) { tile.classList.add("info"); tile.append(el("b", "", "–")); }
  if (b.hold) tile.append(el("span", "more"));
  return tile;
}
