# UJI — bukti pengujian v0.1.0-uji

Semua uji dijalankan di VM Linux pembangunan (Python 3.12.3 untuk venv uji;
paket rilis membawa Python 3.14.0 embeddable Windows + wheel win_amd64
cp314). **Tidak ada uji di Windows asli** — itu kekurangan terbuka rilis ini
dan tujuan uji laptop baru besok pagi.

## 1. Tes unit modul baru (TDD: ditulis dulu, merah, lalu hijau)

Perintah: `python3 -m unittest discover -s tests`
Hasil akhir: **21 tes, OK** (cari_drive: validasi folder, penurunan 3 path,
tulis atomik, urutan pencarian; wizard: tanpa saya.json, jalur manual,
menyerah rapi; launcher: deteksi port, tunggu HTTP, pra-cek kode 0/5/7).
Modul baru: cari_drive.py 111 baris, wizard.py 70, launcher.py 133 — semua
di bawah batas 250 baris developer.

## 2. Venv + requirements teruji

- `pip install Flask==3.1.3 docxtpl==0.20.2 lxml openpyxl cryptography
  google-api-python-client google-auth google-auth-oauthlib
  google-auth-httplib2 httplib2 python-docx requests` — berhasil.
- `app/requirements.txt` = `pip freeze` dari venv itu (37 paket terkunci,
  termasuk python-docx 1.2.0, MarkupSafe 3.0.4, google-auth 2.63.1).
- Impor level-atas **20 modul** aplikasi (18 lama + 3 baru minus ui) — semua OK.
- Wheel untuk paket Windows diunduh terpisah:
  `pip download -r requirements.txt --platform win_amd64 --python-version 3.14
  --implementation cp --only-binary=:all:` — 37 wheel, lalu ditanam ke
  `Lib\site-packages` Python embeddable 3.14.0 (`python314._pth` ditambah
  `Lib\site-packages` + `import site`). Langkah ini disusun di Linux dan
  **belum dieksekusi di Windows**.

## 3. Smoke test baseline bersih (data uji terisolasi, BUKAN Drive produksi)

Staging disalin ke folder uji; folder data PILUN tiruan dibuat
(`perkara/`, `config/` berisi salinan config whitelist + `personel.json`
1 pengguna uji berperan pengelola, `templates/` 18 .docx); sesi Flask uji
disuntik langsung (id+email+masuk) — login Google asli tidak diuji di sini.

Hasil (test client Flask):
- `GET /` (sesi uji) → **200**
- `POST /baru` (perkara uji, unit UJI) → **302**, `perkara.json` tercipta
- `POST /buat` dok `sp_lidik` → **303**, berkas
  **"SP Lidik - SP Gas Lidik.docx" tercipta dan sah** (`zipfile.is_zipfile`)

Server HTTP sungguhan (subprocess `python ui.py` dari staging):
- `GET /` → **302 ke /login** (belum login — perilaku benar)
- `GET /login` → **200**

Dua kegagalan awal smoke adalah kesalahan data uji, bukan aplikasi:
sapaan pelapor harus `Sdr.`/`Sdri.` dan field `unit` wajib — keduanya
validasi form aplikasi yang bekerja sebagaimana mestinya.

## 4. Komponen resmi yang dibundel

| Komponen | Sumber | Ukuran | SHA256 |
|---|---|---|---|
| Python 3.14.0 embeddable amd64 | https://www.python.org/ftp/python/3.14.0/python-3.14.0-embed-amd64.zip | 11.994.671 B | `8d4d3590c10449d78aa4375f534e6d5f3027d67fdc362dd1a882279db6f90fdf` |
| GoogleDriveSetup.exe | https://dl.google.com/drive-file-stream/GoogleDriveSetup.exe | 280.797.848 B | `2e723b70b0f6693fb4c9b5e63dc1f484e4874f5a8cbdd2c28c5c392517f95f8e` |

## 5. Belum teruji (jujur)

- Eksekusi apa pun di Windows: installer PowerShell, Inno Setup (belum
  dibangun — tidak ada Wine/Inno di VM), Python embeddable hasil susunan,
  pembuatan shortcut, pemasangan senyap Drive.
- Login Google end-to-end (butuh `google_oauth.json` asli + akun sungguhan).
- Alur langganan dari sisi pengguna di mesin terpasang.
- Kinerja pembangunan indeks pada folder Drive produksi yang besar.

## 6. Addendum — spesifikasi final Astra (whitelist 17 modul)

- `pilun_akun.py` DIKELUARKAN dari whitelist (alat developer). Uji ulang
  penuh tanpa modul itu: aplikasi mulai (ui.py menelan kegagalan muatnya
  secara by-design dan mencetak "PILUN_AKUN gagal dimuat"), `GET /` 200,
  `GET /developer` 200, menu "Aktivasi Akun" **tersembunyi**,
  `GET /developer/akun/` 404, dan alur perkara+dokumen tetap utuh
  (POST /baru 302, POST /buat sp_lidik 303, .docx sah).
- `config.json` bawaan tersanitasi menjadi hanya `{"perkara_dir": "perkara"}`
  (path `templates_sumber` E:\ komputer lama dibuang) — smoke tetap lulus.
- Tes unit bertambah: **26 tes, OK** (tambah: salin OAuth/Sheets tervalidasi,
  isi rahasia tidak muncul di keluaran wizard, baris [LEWAT], URL kesiapan
  /login, tulis atomik).
- Tata letak final paket: `app\` + `runtime\` (Python privat NON-FROZEN)
  di `%LOCALAPPDATA%\PILUN300\`; tidak ada `kunci_sesi.txt`/`indeks.db`
  yang dibundel (keduanya dibuat sendiri oleh aplikasi di laptop baru).
