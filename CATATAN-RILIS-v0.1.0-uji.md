# PILUN Aplikasi 300 — v0.1.0-uji

Rilis uji pertama paket installer Windows untuk PILUN versi aplikasi lokal
(dari kode aplikasi lama Flask/Python).

## Aset
- `PILUN300-v0.1.0-uji.zip` — ekstrak, jalankan `Install-PILUN300.bat`.
  Berisi: aplikasi (whitelist 17 modul lama + launcher/wizard baru),
  Python 3.14.0 privat di `runtime\` dengan seluruh dependensi terkunci
  sudah tertanam (laptop pengguna TIDAK menjalankan pip), dan pemasang
  resmi Google Drive for Desktop yang dibundel.
- SHA256 ada di berkas `.sha256` pendamping aset yang sama.

## Cara pasang singkat
1. Ekstrak ZIP, jalankan `Install-PILUN300.bat` (menyalin ke
   `%LOCALAPPDATA%\PILUN300`, membuat shortcut, menjalankan wizard).
2. Login Google Drive for Desktop dengan akun berakses folder PILUN;
   tunggu folder PILUN sinkron.
3. **Manual & wajib:** salin `google_oauth.json` asli dari developer ke
   `%LOCALAPPDATA%\PILUN300\app\config\` — kredensial ini sengaja TIDAK
   dibundel di rilis publik. Wizard juga menawarkan pemilihan berkas ini
   saat pertama jalan.
4. Jalankan shortcut "PILUN 300" → browser ke 127.0.0.1:5000 → Login
   dengan Google.

## Status uji (JUJUR)
- Teruji di Linux: 26 tes unit modul baru hijau; smoke test ujung-ke-ujung
  dari paket staging (server HTTP 200/302 benar, buat perkara, generate
  dokumen .docx sah, menu developer benar tanpa pilun_akun).
- **Uji Windows asli BELUM dilakukan** — pemasangan di laptop baru adalah
  uji Windows pertama. Login Google adalah gerbang pertama yang diuji.
- Installer .exe (Inno Setup) belum dibangun; rilis ini memakai ZIP +
  skrip PowerShell dengan langkah pemasangan yang sama.
- Installer TIDAK mengubah data produksi di Drive; uninstall (hapus
  folder %LOCALAPPDATA%\PILUN300) mempertahankan data Drive.
