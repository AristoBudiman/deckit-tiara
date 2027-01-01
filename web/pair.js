document.documentElement.dataset.theme = matchMedia("(prefers-color-scheme:dark)").matches ? "dark" : "light";
const $ = (s) => document.querySelector(s);
const hash = new URLSearchParams(location.hash.slice(1)).get("t");
if (hash) { localStorage.setItem("token", hash); history.replaceState(null, "", "/pair"); }
const auth = { Authorization: `Bearer ${hash || localStorage.getItem("token") || ""}` };
const names = { wifi: ["wifi", "Wi-Fi"], tailscale: ["globe", "Tailscale"], usb: ["usb", "Kabel USB"] };
const usbText = {
  no_adb: "Kabel USB butuh adb dari Google di laptop ini.",
  none: "Colokkan HP, lalu aktifkan USB debugging di Opsi Pengembang.",
  unauthorized: "Lihat layar HP dan ketuk Izinkan pada pesan USB debugging.",
  error: "adb bermasalah. Cabut lalu colok lagi kabelnya.",
  ready: "HP terdeteksi. Klik tombol di bawah, deck akan terbuka di HP.",
};
let picked = null, data = null;
const mask = (el, n) => { el.style.maskImage = el.style.webkitMaskImage = `url(/icons/lucide/${n}.svg)`; };
mask($("#usb-art .i"), "usb");
function paint() {
  const kinds = data.network === "lan" ? ["wifi", "tailscale", "usb"] : ["usb"];
  if (!kinds.includes(picked)) picked = kinds[0];
  $(".tabs").replaceChildren(...kinds.map((k) => {
    const b = document.createElement("button"), i = document.createElement("i");
    b.setAttribute("role", "tab"); b.setAttribute("aria-selected", k === picked);
    i.className = "i"; mask(i, names[k][0]); b.append(i, names[k][1]);
    b.onclick = () => { picked = k; paint(); };
    return b;
  }));
  const target = data.targets.find((t) => t.kind === picked);
  $("#qr").hidden = !target; $("#usb-art").hidden = !!target; mask($("#usb-art .i"), names[picked][0]);
  $("#usb").hidden = picked !== "usb" || data.usb !== "ready";
  if (target) {
    const src = `data:image/svg+xml,${encodeURIComponent(target.qr)}`;
    if ($("#qr").src !== src) $("#qr").src = src;
    $("#hint").textContent = picked === "wifi" ? `HP dan laptop harus di Wi-Fi yang sama. Alamat: ${target.url}. Beda jaringan? Pilih Tailscale.` : `Aktifkan Tailscale di HP dengan akun yang sama. Alamat: ${target.url}`;
  } else if (picked === "usb") $("#hint").textContent = usbText[data.usb];
  else if (picked === "wifi") $("#hint").textContent = "Laptop belum tersambung ke jaringan.";
  else {
    const link = Object.assign(document.createElement("a"), { href: "https://tailscale.com/download", target: "_blank", rel: "noreferrer", textContent: "Pasang Tailscale" });
    $("#hint").replaceChildren(link, " di laptop dan HP, lalu masuk dengan akun yang sama. Setelah itu HP bisa mengendalikan laptop dari jaringan mana pun, termasuk data seluler. QR-nya muncul di sini sendiri.");
  }
  $("#count").textContent = data.clients ? `${data.clients} perangkat tersambung` : "Belum ada perangkat tersambung";
}
async function load() {
  try {
    const r = await fetch("/api/pair", { headers: auth });
    if (r.status === 401) { $("#hint").textContent = "Buka halaman ini lewat ikon DecKit di taskbar."; return; }
    const next = await r.json();
    if (JSON.stringify(next) !== JSON.stringify(data)) { data = next; paint(); }
  } catch { $("#hint").textContent = "DecKit sedang tidak berjalan. Buka DecKit lagi."; data = null; }
}
$("#usb").onclick = async () => { const r = await fetch("/api/usb-open", { method: "POST", headers: auth }); if (!r.ok) $("#hint").textContent = (await r.json()).detail; };
load(); setInterval(load, 2000);
