# PILUN Aplikasi 300 — v0.3.0-uji

Rilis uji ketiga paket installer Windows PILUN aplikasi 300. Dua fitur
baru: **dokumen SELRA** dan **cek versi otomatis**. Selebihnya meneruskan
v0.2 (Google Drive for Desktop diunduh saat pemasangan, tidak dibundel).

## Yang baru

### Dokumen SELRA
- Penyelesaian perkara kini menghasilkan **dokumen Word resmi** dari
  template contoh yang sudah ada (format/susunan tidak diubah):
  pasangan **Henti Lidik** untuk tahap lidik dan pasangan **Henti Sidik
  (SP3)** untuk tahap sidik — terpilih **otomatis sesuai tahap** perkara.
  Berkas gabungan sidik kini terpisah menjadi dua dokumen:
  `SP HENTI SIDIK.docx` dan `S. TAP HENTI SIDIK.docx`; total 4 template
  SELRA di `app/templates/` (di repo GitHub keempatnya diunggah lewat web
  karena berkas biner; di dalam paket .exe keempatnya sudah tertanam).
- Formulir alasan 10 opsi: 8 alasan baku penghentian, 1 isian manual,
  dan opsi **Naik LP** (status naik ke penyidikan + frasa kesimpulan
  tercatat; tanpa berkas Word khusus).
- Dokumen dibuat → **status perkara otomatis selesai**; dokumen
  dibatalkan → status ikut kembali. Penomoran menumpang seri lama
  (SPPP/Henti.Lidik, S.Tap …A, SP. Henti.Sidik, S.Tap/Henti.Sidik).
- Tulis balik ke spreadsheet (KET + warna) lewat **toggle, default
  aktif**, mengikuti aturan penulisan per unit yang lama (jalur
  pilun_sinkron/pilun_lama_tulis; penjaga SALINAN UJI tetap berlaku).
- Perkara yang diinput dari aplikasi **wajib** ber-dokumen SELRA untuk
  dinyatakan selesai; perkara arsip spreadsheet tetap cukup dari
  spreadsheet. Rincian: `docs/SELRA-DOKUMEN.md`.

### Cek versi otomatis
- Aplikasi **mengecek versi sekali setiap dibuka** ke daftar rilis
  GitHub `kopimeja96-dotcom/pilun-300`.
- Bila ada versi lebih baru, muncul banner pemberitahuan berisi versi
  terbaru + tombol **Perbarui** (membuka halaman rilis) dan **Abaikan**.
  **Tidak ada pembaruan paksa** dan tidak ada unduh/pasang otomatis —
  pilihan selalu di tangan pengguna.
- Bila cek gagal (offline), aplikasi tetap jalan normal tanpa pesan
  galat. Versi berjalan tertanam sebagai konstanta `VERSI = "0.3.0-uji"`
  di `app/cek_versi.py`.

## Aset
- `Setup_PILUN300-v0.3.0-uji.exe` — satu berkas installer (stub SFX Go +
  payload ZIP), di bawah 60 MB, tanpa GoogleDriveSetup di dalam paket
  (Drive diunduh saat pemasangan seperti v0.2).
- SHA256 ada di berkas `.sha256` pendamping aset yang sama.

## Cara pasang singkat
1. Jalankan `Setup_PILUN300-v0.3.0-uji.exe`, ikuti konsol berbahasa
   Indonesia (mengekstrak paket lalu menjalankan pemasangan ke
   `%LOCALAPPDATA%\PILUN300`; Python privat terbundel).
2. Saat pemasangan, Google Drive for Desktop diunduh dari Google bila
   belum ada. Login Drive dengan akun berakses folder PILUN; tunggu
   folder PILUN sinkron.
3. Sediakan `google_oauth.json` asli lewat wizard/pemilih berkas atau
   salin manual ke `%LOCALAPPDATA%\PILUN300\app\config\`.
4. Jalankan shortcut "PILUN 300" → browser ke 127.0.0.1:5000 → Login
   dengan Google.

## Status uji (JUJUR)
- Teruji di Linux: **62 tes unit hijau** (26 lama + 15 SELRA + 12 cek
  versi + 9 aturan tulis per unit) dan uji asap HTTP ujung-ke-ujung
  17/17 pada salinan terisolasi (buat perkara → dokumen SELRA lidik
  terbuat sah + status otomatis → batal → status kembali; banner versi
  tampil dan bisa ditutup).
- Rilis ini **langsung diterbitkan tanpa menunggu uji Windows dari
  developer** (perintah developer 2 Des 2026). Pemasangan di laptop
  adalah uji Windows pertama untuk fitur SELRA dan cek versi.
- Login Google end-to-end tetap memerlukan `google_oauth.json` asli di
  mesin pengguna.
