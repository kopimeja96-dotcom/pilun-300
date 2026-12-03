# PILUN — Aplikasi 300

PILUN (generator dokumen perkara) versi aplikasi lokal Windows, dilanjutkan dari
kode aplikasi lama (Flask/Python) — menggantikan jalur web (GitHub Pages +
Apps Script) yang dinilai tidak efektif untuk backend-nya.

**Status: v0.1.0-uji.** Ini rilis uji pertama. Uji di Windows asli BELUM
dilakukan — pemasangan besok pagi di laptop baru adalah uji Windows pertama.
Yang sudah teruji (di Linux, lihat `docs/UJI.md`): seluruh modul terimpor,
server menjawab HTTP, alur buat perkara + buat dokumen .docx berjalan ujung
ke ujung dengan data uji terisolasi.

## Cara pasang (pengguna baru, langkah demi langkah)

1. Unduh `PILUN300-v0.1.0-uji.zip` dari halaman **Releases** repo ini, ekstrak
   ke folder mana pun (mis. `Downloads\PILUN300`).
2. Jalankan **`Install-PILUN300.bat`** (klik kanan → Run, atau klik dua kali).
   Skrip akan:
   - menyalin aplikasi + Python privat ke `%LOCALAPPDATA%\PILUN300`
     (tidak mengubah Python/PATH global laptop),
   - memasang **Google Drive for Desktop** dari berkas resmi yang dibundel
     bila belum ada (bila sudah ada, dilewati — tidak ditimpa),
   - membuat shortcut **PILUN 300** di Desktop dan Start Menu,
   - menjalankan wizard konfigurasi pertama.
3. **Login Google Drive for Desktop** dengan akun Google yang punya akses
   folder **PILUN**, lalu tunggu folder PILUN selesai sinkron (jadikan
   tersedia offline). Bila wizard tadi belum menemukan folder PILUN, jalankan
   lagi sesudah sinkron:
   `%LOCALAPPDATA%\PILUN300\runtime\python.exe %LOCALAPPDATA%\PILUN300\app\wizard.py`
4. **Tetapkan PIN pengelola pertama** (sekali saja, bila wizard belum
   menawarkannya): jalankan
   `%LOCALAPPDATA%\PILUN300\runtime\python.exe %LOCALAPPDATA%\PILUN300\app\atur_pin_awal.py`
   lalu pilih akun pengelola dan isi PIN-nya. Sejak v0.4.0-uji aplikasi
   **tidak lagi memakai login Google** — `google_oauth.json` tidak
   diperlukan (berkas lama yang sudah terlanjur tersalin boleh dibiarkan).
5. Jalankan shortcut **PILUN 300**. Browser membuka `http://127.0.0.1:5000`.
   **Masuk dengan nama pengguna (ID personel) + PIN** yang terdaftar di
   `personel.json` pada folder config Drive PILUN. PIN berikutnya diatur
   pengelola lewat halaman Developer di aplikasi; pengguna juga bisa
   mengganti PIN-nya sendiri lewat menu Ganti PIN.

## Cara kerja singkat

- Aplikasi membaca data dari folder **PILUN di Drive** yang sama dengan versi
  web: `perkara/`, `config/`, `templates/` — ditunjuk oleh
  `app\config\lokal.json` (ditulis wizard/launcher, bukan hardcode huruf drive).
- Dokumen hasil tetap **.docx dari templat** (docxtpl), bukan Google Docs.
- Langganan: verifikasi Ed25519 memakai kunci publik yang tertanam di
  `langganan.py` (dipakai apa adanya dari aplikasi lama). Persetujuan
  langganan hanya bisa di mesin developer (kunci privat tidak ada di paket
  ini, tidak ada di repo, dan tidak pernah dibagikan).
- Fitur Google Sheets (data lama/sinkron) butuh berkas kredensial tambahan —
  lihat `docs/PROVISIONING.md`. Tanpa berkas itu fitur lain tetap jalan;
  hanya fitur Sheets yang mati.

## Uninstall

Hapus folder `%LOCALAPPDATA%\PILUN300` dan shortcut "PILUN 300".
**Data perkara di Drive tidak tersentuh** oleh pemasangan maupun uninstall.

## Untuk developer (bangun rilis)

Lihat `bangun-rilis.sh` (urutan bangun paket persis seperti rilis ini dibuat)
dan `installer/PILUN300.iss` (skrip Inno Setup — belum pernah dibangun;
build .exe pertama menunggu mesin Windows). Kode lama hasil whitelist
**tidak direfaktor** (dikecualikan dari aturan modul <250 baris; aturan itu
berlaku untuk kode baru: `cari_drive.py`, `wizard.py`, `launcher.py` —
semua <250 baris dan teruji di `tests/`).

## Kekurangan terbuka (jujur)

- Belum diuji di Windows asli sama sekali (Python embeddable + wheel
  win_amd64 disusun di Linux; logika installer PowerShell/Inno belum
  dieksekusi di Windows).
- Login Google adalah gerbang pertama yang harus dibuktikan besok pagi.
- `pilun_lama.py`/`pilun_lama_tulis.py` masih meng-hardcode sebagian path
  data lama dari aplikasi lama (tidak mengikuti `lokal.json`) — dicatat,
  belum diperbaiki (kode lama tidak direfaktor pada tahap ini).
- Berkas `.exe` Inno Setup belum ada; rilis ini memakai ZIP + skrip
  PowerShell yang melakukan pemasangan yang sama.
