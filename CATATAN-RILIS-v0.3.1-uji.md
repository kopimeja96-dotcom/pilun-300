# PILUN Aplikasi 300 — v0.3.1-uji

Rilis **perbaikan (hotfix)**. Satu-satunya perubahan dari v0.3.0-uji
adalah perbaikan galat pada skrip pemasang PowerShell yang membuat
pemasangan **gagal total** di Windows. Tidak ada perubahan fitur —
dokumen SELRA dan cek versi otomatis sama persis dengan v0.3.0-uji.

## Yang diperbaiki

- `installer/Install-PILUN300.ps1` baris 196 (fungsi `Invoke-Robocopy`):

  ```
  Tulis "robocopy $dari -> $ke: kode $rc"
  ```

  Di dalam string kutip-ganda, `$ke:` dibaca PowerShell sebagai
  referensi variabel berkualifikasi drive, sehingga seluruh skrip
  ditolak saat parse:

  ```
  Variable reference is not valid. ':' was not followed by a valid
  variable name character. (InvalidVariableReferenceWithDrive)
  ```

  Akibatnya pada uji Windows v0.3.0-uji (2 Des 2026) tahap [3/3]
  pemasangan langsung gagal — ekstraksi paket oleh stub berhasil
  (2.581 berkas), tetapi tidak ada satu pun berkas yang terpasang.
  Diperbaiki menjadi `${ke}:` (pembatas nama variabel eksplisit),
  tanpa mengubah perilaku penyalinan robocopy.
- Ditambah tes regresi `tests/test_pemasang_ps1.py`: memeriksa skrip
  pemasang bebas dari referensi variabel `$nama:` yang tidak sah
  (memakai parser PowerShell asli bila tersedia, selain itu pindai
  teks dengan daftar kualifikasi sah `env:`/`script:`/`global:`/
  `local:`/`private:`/`variable:`). Seluruh skrip juga dipindai
  untuk pola sekelas — baris 196 adalah satu-satunya temuan.
- Konstanta versi aplikasi dinaikkan ke `0.3.1-uji`
  (`app/cek_versi.py`), agar cek versi otomatis menawarkan rilis
  ini kepada pemasangan v0.3.0-uji yang sudah berjalan.

## Peringatan

**v0.3.0-uji JANGAN DIPAKAI untuk pemasangan baru** — pemasangnya
pasti gagal di Windows karena galat di atas. Gunakan v0.3.1-uji ini.

## Aset

- `Setup_PILUN300-v0.3.1-uji.exe` — satu berkas installer (stub SFX
  Go + payload ZIP), di bawah 60 MB, tanpa GoogleDriveSetup di dalam
  paket (Drive diunduh saat pemasangan seperti v0.2/v0.3.0-uji).
- SHA256 ada di berkas `.sha256` pendamping aset yang sama.

## Cara pasang singkat

1. Jalankan `Setup_PILUN300-v0.3.1-uji.exe`, ikuti konsol berbahasa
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

- Teruji di Linux: suite penuh hijau (termasuk tes regresi pemasang
  baru: merah pada skrip lama tepat di baris 196, hijau sesudah
  perbaikan) dan isi payload `.exe` diverifikasi — salinan
  `Install-PILUN300.ps1` di dalam paket adalah versi perbaikan.
- Galat ini justru ditemukan dari **uji Windows nyata** v0.3.0-uji;
  parser PowerShell tidak tersedia di mesin bangun Linux, sehingga
  kelas galat ini lolos dari uji sebelumnya. Tes regresi baru menutup
  celah itu sebatas pindai teks (parser asli dipakai otomatis bila
  `pwsh` tersedia).
- Pemasangan v0.3.1-uji di Windows tetap menjadi verifikasi akhir
  oleh developer.
