# PILUN Aplikasi 300 — v0.4.0-uji

Rilis fitur: **masuk dengan username + PIN** menggantikan login Google,
meniru pola Panel Pimpinan (perintah developer 2026-12-03). Fitur lain
(dokumen SELRA, cek versi otomatis, tulis-balik per unit) tidak berubah.

## Yang baru

### Masuk dengan PIN (tanpa akun Google)
- Halaman Masuk kini formulir **nama pengguna (ID personel) + PIN** —
  tidak ada lagi jendela login Google, tidak perlu internet untuk masuk.
- PIN tersimpan sebagai **hash PBKDF2** (salt acak per akun) di field
  `pin_hash` pada `personel.json` — satu daftar akun tersinkron untuk
  semua laptop. PIN 4–8 digit angka.
- Akun yang belum punya PIN mendapat pesan jelas "PIN belum diatur …
  hubungi pengelola". PIN salah / akun tak dikenal / akun nonaktif
  mendapat pesan umum yang sama. Sesudah 5 kali gagal, akun dikunci
  5 menit.
- **Pengelola** mengatur/mereset PIN semua orang lewat seksi
  "Kelola PIN personel" di halaman Developer (PIN/hash tidak pernah
  ditampilkan). Setiap pengguna bisa **Ganti PIN** sendiri dari menu
  pengguna (wajib PIN lama).
- Ikatan langganan tidak berubah: email langganan kini diambil dari
  rekaman personel.json, jadi catatan langganan lama tetap sah.
- Aman dicabut karena audit membuktikan token Google pengguna tidak
  pernah dipakai untuk panggilan API apa pun — semua API nyata sudah
  memakai kunci akun layanan. Rincian: `docs/LOGIN-PIN.md`.

### Konsekuensi teknis
- `google_oauth.json` **tidak lagi diperlukan**: pemeriksaan launcher
  yang menolak mulai tanpa berkas itu dicabut, langkah salin OAuth di
  wizard dibuang, dependensi `google-auth-oauthlib` dilepas.
  Berkas lama di laptop Anda **tidak dihapus** — hanya tidak dipakai.

## Langkah migrasi pemasangan lama (PENTING)

1. Perbarui ke v0.4.0-uji (banner cek versi akan menawarkannya, atau
   jalankan Setup baru seperti biasa — berkas konfigurasi Anda
   dipertahankan).
2. **Sekali saja**, tetapkan PIN pengelola pertama dari konsol di
   folder aplikasi terpasang:
   `runtime\python.exe app\atur_pin_awal.py`
   (dari `%LOCALAPPDATA%\PILUN300`) — pilih akun pengelola, isi PIN.
   Perkakas ini menolak akun yang sudah punya PIN.
3. Buka aplikasi, masuk dengan ID personel + PIN. Pengelola lalu
   mengatur PIN anggota lain lewat halaman Developer; atau tiap
   pengguna meminta diaturkan lebih dulu.

## Aset
- `Setup_PILUN300-v0.4.0-uji.exe` — satu berkas installer (stub SFX Go +
  payload ZIP), di bawah 60 MB, tanpa GoogleDriveSetup di dalam paket
  (Drive diunduh saat pemasangan seperti v0.2+).
- SHA256 ada di berkas `.sha256` pendamping aset yang sama.

## Status uji (JUJUR)
- Teruji di Linux: suite penuh hijau — termasuk tes unit hash/verifikasi
  PIN, tes HTTP alur masuk pada salinan terisolasi (PIN benar masuk,
  PIN salah ditolak generik, akun tanpa PIN pesan khusus, nonaktif
  ditolak, kunci sesudah 5x gagal, pengelola mengatur PIN, peran lain
  ditolak, ganti PIN sendiri), tes bootstrap konsol, dan pra-cek
  launcher lulus tanpa google_oauth.json.
- Pemasangan + migrasi PIN di Windows adalah verifikasi akhir oleh
  developer, seperti rilis uji sebelumnya.
