# Panduan lengkap

Cara memasang, mengatur tombol, dan mengatasi masalah. Untuk gambaran singkat, lihat [halaman utama](../README.md).

## Mulai

1. Buka `DecKit-Setup.exe`, lalu klik **Pasang**. Kalau Windows meminta izin, pilih Yes supaya HP bisa tersambung.
2. Klik **Buka DecKit**, lalu pindai QR dengan kamera HP.
3. Di HP, ketuk **Pasang atau perbarui**, atau **Lanjut di browser**.

Untuk menampilkan QR lagi atau menutup server, klik ikon DecKit di pojok kanan bawah taskbar.

## Pilih koneksi

| Tempat | Pakai | Caranya |
|---|---|---|
| Rumah, kos | Wi-Fi | Pindai QR. Jaringan di Windows harus berjenis Private. |
| Kampus, kafe | Kabel USB | Aktifkan USB debugging di HP, colokkan, lalu klik "Buka di HP sekarang" di halaman QR. |
| Beda jaringan, data seluler | Tailscale | Lihat [Pakai dari jaringan berbeda](#pakai-dari-jaringan-berbeda). |

Aplikasi Android menemukan laptop sendiri kalau alamatnya berubah. Di browser, pindai ulang QR.

Lewat Wi-Fi biasa, data tidak dienkripsi. Di jaringan umum pakai USB atau Tailscale. Kalau hanya memakai USB,
ubah `"network"` menjadi `"local"` dan mulai ulang server supaya tertutup dari jaringan.

**Layar penuh:** buka ikon gerigi lalu "Layar penuh". Lewat USB, menu Chrome "Tambahkan ke layar utama" juga
membuka deck tanpa bilah alamat, dan layar bisa tetap menyala.

## Pakai dari jaringan berbeda

Normalnya HP dan laptop harus di Wi-Fi yang sama. Dengan [Tailscale](https://tailscale.com/download), HP bisa
mengendalikan laptop dari mana saja: Wi-Fi kampus, hotspot, atau data seluler.

Tailscale membuat jaringan pribadi yang terenkripsi antara perangkatmu sendiri. Port router tidak perlu dibuka, dan
orang lain di internet tidak bisa melihat DecKit.

### Cara memasang

1. Pasang Tailscale di laptop, lalu masuk dengan akunmu.
2. Pasang Tailscale di HP dari Play Store, masuk dengan **akun yang sama**, lalu nyalakan.
3. Di laptop, buka DecKit, klik **Sambungkan HP**, lalu pilih **Tailscale**.
4. Pindai QR-nya. Alamat ini tetap sama walau pindah jaringan, jadi cukup sekali.

Kalau HP tidak bisa membuka alamatnya, jalankan lagi `DecKit-Setup.exe` dan setujui permintaan izin Windows.

### Yang perlu diketahui

- Laptop harus menyala dan tidak tidur. DecKit tidak bisa membangunkan laptop.
- Android hanya menjalankan satu VPN sekaligus, jadi VPN lain perlu dimatikan dulu.
- Paket gratisnya untuk pemakaian pribadi, bukan komersial. Batasnya ada di [halaman harga](https://tailscale.com/pricing).
- Jangan membuka port DecKit ke internet lewat router. Sambungannya tidak terenkripsi tanpa Tailscale.

## Mengatur tombol

Klik kanan ikon DecKit di taskbar, lalu pilih **Atur tombol**. Bisa juga dari HP: ikon gerigi, "Atur tombol di laptop".
Perubahan tersimpan sendiri dan langsung muncul di HP.

- **Tambah tombol:** klik atau seret dari daftar di kanan. Untuk situs, ketik alamatnya.
- **Pilih akun:** klik foto akunnya. "Buat untuk semua akun" membuat satu tombol per akun.
- **Folder:** seret satu tombol ke tengah tombol lain, seperti di layar HP.
- **Aksi kedua saat ditahan:** ada di "Lainnya". Tandanya titik kecil di pojok ikon.
- **Nama, ikon, dan tab otomatis:** klik nama tab di atas.
- **Preset:** klik tombol di bawah logo untuk menambah, mengganti, atau menamai preset. Kalau ada lebih dari satu, tombol
  yang sama muncul di HP.
- **Salah ubah:** tekan Ctrl+Z. Cadangan lama juga ada di `data/backup`.

Editor hanya bisa dibuka di laptop yang menjalankan DecKit.

## DecKit Pro

Semua yang sudah ada di DecKit tetap gratis. Pro menambah susunan jendela, aturan otomatis, empat tema, warna untuk tiap tab, dan tombol info laptop: prosesor, memori, baterai, dan jaringan.

1. Di editor, klik nomor versi di kiri bawah, lalu **Kenali DecKit Pro**.
2. Klik **Pilih berkas lisensi**, atau tempel kodenya lalu klik **Aktifkan**. Langsung aktif, tanpa internet dan tanpa memulai ulang.

Lisensi hanya bisa dipasang dari laptop, dan tetap ada setelah DecKit diperbarui. Satu lisensi berlaku untuk semua versi 1. Di laptop baru, pasang lagi berkas yang sama.

### Susunan jendela

Satu tombol membuka beberapa aplikasi atau situs, masing-masing langsung di tempatnya.

1. Tata jendelamu seperti biasa.
2. Di editor, buka kelompok **Alat**, klik **Susunan jendela**, lalu **Ambil dari layar sekarang**.
3. Pilih yang ikut disimpan. Letaknya masih bisa diubah, dan aplikasi atau situs lain bisa ditambahkan.

- Aplikasi yang sudah terbuka dipindahkan. Yang belum terbuka dijalankan dan ditunggu paling lama 20 detik. Kalau ada yang gagal, HP menyebut namanya dan yang lain tetap ditata.
- Situs dibuka di jendela baru. Selama DecKit belum ditutup, menekan tombolnya lagi memindahkan jendela yang sama.
- Kalau layar kedua dilepas, jendelanya pindah ke layar utama.
- Program yang berjalan sebagai administrator tidak bisa dipindah.
- Yang disimpan hanya nama program, cara membukanya, dan letaknya. Judul jendela tidak disimpan.

### Aturan otomatis

Klik **Aturan** di kiri bawah editor. Ada tiga contoh yang tinggal dinyalakan, atau buat sendiri: pilih kapan, lalu pilih yang dilakukan.

- **Jam tertentu** tidak dikejar. Kalau laptop sedang tidur saat jadwalnya, aturannya menunggu jadwal berikutnya.
- **Baterai menipis** berjalan sekali saat turun melewati batasnya, dan hanya saat tidak sedang diisi.
- **Program ditutup** berarti programnya benar-benar berhenti, bukan hanya jendelanya.
- **Beri tahu di HP** hanya sampai kalau DecKit sedang terbuka di layar HP.
- Program yang dibuka oleh sebuah aturan tidak memicu aturan lain, jadi aturan tidak bisa berputar terus.
- Tidur, mulai ulang, dan matikan tidak bisa dijadikan aturan.

Di bawah tiap aturan terlihat kapan terakhir berjalan. Saklar **Jalankan aturan** di atas menghentikan semuanya.

## Keamanan dan game

- HP hanya mengirim nomor tombol. Perintahnya selalu dibaca dari `config.json` di laptop.
- Editor menolak permintaan dari luar laptop, jadi perintah baru tidak bisa ditanam lewat jaringan.
- `data/token.txt` adalah kunci akses. Hapus file itu dan mulai ulang server untuk memutus semua HP lama.
- Game HoYoverse selalu dilindungi. Tambahkan game lain lewat ikon perisai di editor.
- Susunan jendela, dan aturan yang membuka sesuatu atau menekan shortcut, tidak berjalan selama game yang dilindungi berjalan.
- Volume dan media tidak memakai simulasi tombol. Server menolak berjalan sebagai admin.
- Ini memperkecil risiko anti-cheat, bukan menjaminnya nol. Tombol Start Game tetap diklik sendiri.

## Kalau bermasalah

- **HP tidak bisa membuka alamat:** buka lagi `DecKit-Setup.exe` dan setujui izin Windows, lalu pastikan jaringan berjenis Private.
- **Port dipakai program lain:** ganti `port` di `config.json`, lalu buka lagi `DecKit-Setup.exe`.
- **Lainnya:** lihat `data/deck.log`.

`config.json` dan folder `data` ada di `%APPDATA%\DecKit`. Isi `config.json` dijelaskan di
[catatan pengembangan](PENGEMBANGAN.md).
