# Catatan pengembangan

| Folder | Isi |
|---|---|
| `deck/` | Program di laptop (Python, FastAPI) |
| `web/` | Tampilan HP, editor, dan halaman QR |
| `android/` | Aplikasi Android |
| `installer/` | Pemasang dan penghapus untuk Windows |
| `templates/` | Tab siap pakai dan susunan awal |
| `tests/` | Tes otomatis |
| `data/` | Susunan, token, dan kunci milik pembuat. Tidak ikut ke Git. |
| `dist/` | Hasil bangun. Tidak ikut ke Git, pemasangnya dibagikan lewat halaman Releases. |

## Menjalankan dari kode

Butuh Windows 11, Python 3.13, dan Git. Tutup dulu DecKit yang terpasang, karena keduanya memakai port yang sama.

```powershell
py -3 -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -r requirements.txt pytest httpx
```

```powershell
.venv\Scripts\python -m deck
```

Tes:

```powershell
.venv\Scripts\python -m pytest -q tests
```

## Membuat pemasang

```powershell
.venv\Scripts\python android\build.py
```

```powershell
.venv\Scripts\python installer\build.py
```

Hasilnya `dist/DecKit-Setup.exe`, sudah berisi Python. Modul Pro diambil dari `../tiara-pro` bila folder itu ada; tanpa folder itu, atau dengan `--gratis`, hasilnya versi gratis. Tautan dukungan dan toko ada di `deck/tautan.json`. Naikkan nomor di `deck/__init__.py` dan catat di `CHANGELOG.md` dulu.
Berkas ini belum ditandatangani secara digital, jadi Windows SmartScreen bisa memperingatkan saat dibuka di laptop lain.
Versi terpasang menyimpan susunan tombol di `%APPDATA%\DecKit`, sehingga tidak hilang saat diperbarui.

## Aplikasi Android

Kodenya di `android/`, dibuat tanpa Android Studio. Butuh JDK 17 dan Android SDK (`platforms;android-35`,
`build-tools;35.0.1`) di `~/android-sdk`. Aplikasinya ikut di dalam pemasang laptop dan diunduh HP dari `/download/DecKit.apk`.

- Tampilan disalin dari laptop, jadi perubahan `web/` tidak butuh aplikasi baru. Perubahan di `android/`
  butuh `__android_version__` baru di `deck/__init__.py`.
- Laptop mengumumkan alamatnya di Wi-Fi setiap 3 detik (UDP 5577). Sebelum HP mengirim token, laptop harus membuktikan bahwa
  ia memegang token yang sama (`/api/app`). Kalau salah satunya diubah, `Link.java` dan `deck/app.py` harus diubah bersama.
- **Cadangkan `data/android-key.jks` dan `data/android-key.txt`.** Tanpa keduanya, aplikasi yang sudah terpasang tidak bisa
  diperbarui dan harus dihapus dulu. Jangan pernah meng-commit atau membagikannya.

## Isi config.json

Kalau ada salah tulis, HP menampilkan barisnya dan susunan lama tetap dipakai. Hanya `port` dan `network` yang butuh
mulai ulang.

```json
{"label": "Notepad", "icon": "notebook-pen", "process": "Notepad.exe",
 "action": {"type": "app", "path": "C:\\Windows\\notepad.exe"}}
```

| `type` | Isi |
|---|---|
| `app` | `path` ke file, atau `appid` dari perintah PowerShell `Get-StartApps`. `args` opsional untuk `path`. |
| `url` | `url`: `https://...`, `steam://...`, `ms-settings:...`. Untuk akun tertentu tambahkan `browser` (`chrome`, `edge`, `brave`) dan `profile` (nama folder profil, misalnya `Profile 1`). |
| `mixer`, `clip` | tidak ada. Membuka panel Suara atau Kirim teks di HP. |
| `output` | `device` (opsional). Kosong berarti bergantian ke speaker berikutnya. |
| `timer` | `minutes`: 1 sampai 600 |
| `weather` | `city`, `lat`, `lon`. Data dari [MET Norway](https://api.met.no), yang hanya menerima koordinatnya. Aturan pemakaiannya dijalankan di `deck/weather.py`. Nama kota dicari di `deck/kota.tsv.gz`, yang dibuat dengan `installer/kota.py`. |
| `date` | `date`: `2027-01-10` |
| `obs` | `cmd`: `record`, `stream`, `replay`, `scene`. Untuk `scene` tambahkan `scene`. Nyalakan dulu di OBS: Tools, WebSocket Server Settings. |
| `stat` | `cmd`: `cpu`, `ram`, `battery`, `net`. Angkanya tampil bila DecKit Pro aktif. |
| `layout` | `windows`: daftar `{"action", "process", "name", "screen", "box", "max"}`. `action` berjenis `app` atau `url`, `box` berisi `[x, y, lebar, tinggi]` dalam bagian area kerja layar (0 sampai 1), `screen` 0 berarti layar utama. Berjalan bila DecKit Pro aktif, dan diblokir seperti `hotkey`. |
| `folder` | `buttons`: daftar tombol di dalamnya. Folder tidak bisa berisi folder lagi. |
| `hotkey` | `keys`: misalnya `ctrl+shift+m`. Diblokir selama game di `game_guard` berjalan. |
| `volume` | `cmd`: `up`, `down`, `mute` |
| `mic` | Nyalakan atau matikan mikrofon untuk semua aplikasi |
| `bluetooth` | Nyalakan atau matikan Bluetooth |
| `trackpad` | Buka trackpad di HP: geser, ketuk untuk klik, dua jari untuk menggulir atau klik kanan. Diblokir seperti `hotkey`. |
| `media` | `cmd`: `playpause`, `next`, `prev`, `back`, `forward`. Dua terakhir melompat 5-15 detik sesuai platform (`deck/platform.py`). |
| `system` | `cmd`: `lock`, `monitor_off`, `sleep`, `restart`, `shutdown` |
| `task` | `task`: nama di Task Scheduler. `fallback`: file yang dibuka kalau task belum ada. |
| `multi` | `steps`: daftar aksi. Tiap langkah boleh punya `delay` dalam milidetik. |

- `icon`: nama dari `web/icons/lucide`, `brand:nama` dari `web/icons/brand`, `img:nama` untuk PNG di `data/img`, `file:nama` untuk gambar dari editor, emoji, atau teks pendek seperti `beIN`.
- `process`: nama proses di Task Manager. Lampu tombol menyala saat aplikasinya berjalan.
- `hold`: aksi kedua saat tombol ditahan, bentuknya sama dengan `action`, dengan `label` sebagai namanya.
- `presets`: daftar `{"name", "icon"}`. `preset` (di tab): nomor preset mulai dari 1. Tab tanpa `preset` masuk ke yang
  pertama, jadi susunan lama tetap berlaku. HP mengingat sendiri preset yang dibuka.
- `apps` (di tab): daftar program yang membuat tab ini muncul sendiri.
- `rules`: aturan otomatis, `{"id", "on", "when", "do"}`. `when`: `{"type": "time", "at": "08:00", "days": [0, 1]}` (0 = Senin), `{"type": "battery", "below": 20}`,
  `{"type": "power", "plugged": true}`, atau `{"type": "program", "process": "x.exe", "open": true}`. `do`: aksi biasa, atau `{"type": "notify", "text": "..."}`. `rules_paused`
  menghentikan semuanya. Berjalan bila DecKit Pro aktif.
- `confirm`: `true` untuk meminta konfirmasi. Tidur, mulai ulang, dan matikan selalu memintanya.
