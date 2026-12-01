# ANALISIS KODE — PILUN Aplikasi 300 (Tugas B, baca-saja)

Sumber dianalisis: `~/workspace/pilun-300/sumber/PILUN/` — 18 modul root `*.py`.
Metode: parsing AST untuk semua `import`/`from … import` (termasuk di dalam fungsi),
ditambah grep untuk `importlib`/`__import__`, berkas config, dan dekorator rute.
Tidak ada berkas sumber yang diubah. Nilai sensitif (isi kunci, nama orang, path asli
persis) TIDAK dikutip; path ditampilkan sebagai pola generik dengan huruf drive `X:`.

Modul yang dihitung (18): `indeks.py`, `langganan.py`, `letak.py`, `mesin.py`,
`pengaturan.py`, `pilun_akun.py`, `pilun_arsip.py`, `pilun_bebas.py`, `pilun_ext.py`,
`pilun_kanit.py`, `pilun_lama.py`, `pilun_lama_ambil.py`, `pilun_lama_kelola.py`,
`pilun_lama_tulis.py`, `pilun_selra.py`, `pilun_sinkron.py`, `pilun_tp.py`, `ui.py`.

> Catatan: `pilun_sheet.py` TIDAK ada sebagai sumber di root — hanya ada
> `__pycache__/pilun_sheet.cpython-314.pyc` dan salinan `.bak` di
> `backup_pilun_ext/`. Ia bukan bagian dari 18 modul dan tidak diimpor modul root mana pun.

---

## 1. IMPOR — peta lengkap

### 1a. Dinamis / bersyarat

- **Tidak ada** `importlib`, `__import__`, atau `import_module` di 18 modul root.
- Impor "malas" (lazy) dilakukan dengan `import` biasa **di dalam fungsi** — lihat
  kolom "di dalam fungsi" pada tabel per modul. Ini menentukan kegagalan: paket yang
  hanya diimpor di dalam fungsi tidak meruntuhkan aplikasi saat start, hanya fitur itu.
- Impor bersyarat `try/except` yang nyata:
  - `ui.py` — hampir semua modul fitur dibungkus `try/except Exception` saat dimuat
    (`pilun_ext`, `pilun_tp`, `pilun_akun`, `pilun_bebas`, `pilun_kanit`, `pilun_lama`,
    `pilun_arsip`, `pilun_lama_kelola` + `pilun_lama_ambil`, `pilun_lama_tulis`,
    `pilun_sinkron`): gagal muat → dicetak ke konsol, aplikasi tetap jalan, fitur mati.
  - `pilun_lama_tulis.py` — `try: from flask import … except Exception:` (nama di-set `None`).
  - `pilun_lama_ambil.py::_unduh()` — `try: import google.auth.transport.requests`
    `except ImportError:` jatuh ke `httplib2` + `google_auth_httplib2`.
  - `pilun_arsip.py` / `pilun_lama_kelola.py` / `pilun_selra.py` — `import jinja2`
    di dalam fungsi pemeriksa templat (`siapkan()`/`periksa()`), bukan saat start.

### 1b. Per modul

| Modul | Stdlib (level atas) | Pihak ketiga (level atas) | Lokal | Di dalam fungsi |
|---|---|---|---|---|
| `indeks.py` | `json, os, sqlite3, sys, time, pathlib` | — | `letak, pengaturan` | — |
| `langganan.py` | `base64, json, datetime, os, re, pathlib` | `cryptography` (Ed25519 + serialization) | `pengaturan` | `calendar` (stdlib, di `sampai_dari()`) |
| `letak.py` | `os, sys, pathlib` | — | — | — |
| `mesin.py` | `argparse, copy, datetime, json, os, re, sys, zipfile, pathlib` | `lxml.etree` | `pengaturan, letak` | stdlib: `time, shutil, copy, os`; pihak ketiga: `docxtpl` (`DocxTemplate, Listing`) + `jinja2.Environment` — keduanya hanya di `cmd_generate()` |
| `pengaturan.py` | `json, pathlib` | — | `letak` | — |
| `pilun_akun.py` | `datetime, json, re, urllib.parse` | `flask` (Blueprint dll.) | `langganan, pengaturan` | — |
| `pilun_arsip.py` | `os, shutil, sys, time, traceback, pathlib, urllib.parse` | `flask`, `markupsafe.Markup` | — (memakai `ui` secara malas) | `jinja2`; `import ui`; `flask` (di `cek()`/`uji()`) |
| `pilun_bebas.py` | `copy, itertools, json, os, re, secrets, subprocess, sys, time, pathlib, urllib.parse` | `flask` | — | — |
| `pilun_ext.py` | `csv, datetime, functools, io, json, os, re, shutil, time` | `flask` (Blueprint dll.) | — | — (openpyxl disebut hanya dalam pesan galat di cadangan lama, bukan impor di berkas ini) |
| `pilun_kanit.py` | `datetime, time, urllib.parse` | `flask` | — | lokal: `pilun_arsip`, `pilun_selra` (di `halaman()`) |
| `pilun_lama.py` | `colorsys, datetime, hashlib, json, os, re, shutil, sys, tempfile, time, traceback, collections.Counter, pathlib, urllib.parse` | `openpyxl`, `flask` | — | `import ui`; lokal `pilun_kanit` (di `init_app()`); `flask`, `openpyxl.styles.PatternFill` (di `uji()`) |
| `pilun_lama_ambil.py` | `datetime, html, io, os, re, sys, urllib.request, pathlib, urllib.parse` | — di level atas | — | `google.oauth2.service_account.Credentials` (`google-auth`), `google.auth.transport.requests`, fallback `httplib2` + `google_auth_httplib2`, `openpyxl`, `flask`; lokal: `pilun_lama`, `pilun_lama_tulis` |
| `pilun_lama_kelola.py` | `io, json, os, shutil, sys, tempfile, threading, time, traceback, collections.Counter, pathlib, urllib.parse` | `openpyxl`, `flask`, `werkzeug.utils.secure_filename` | `pilun_lama` | `jinja2`; `import ui`; `flask` (di `uji()`) |
| `pilun_lama_tulis.py` | `json, os, re, shutil, sys, tempfile, time, pathlib, urllib.parse` | `flask` (dalam `try/except`) | `pilun_lama` | `google.oauth2.service_account.Credentials` (`google-auth`) + `googleapiclient.discovery.build` — keduanya hanya di `Lembar.__init__()` |
| `pilun_selra.py` | `os, re, shutil, sys, time, pathlib, urllib.parse` | `markupsafe` (`Markup, escape`) | — | `jinja2` (di `periksa()`) |
| `pilun_sinkron.py` | `datetime, hashlib, json, re, shutil, subprocess, sys, tempfile, threading, time, pathlib, urllib.parse` | `flask` | `pilun_lama`, `pilun_lama_tulis` | — |
| `pilun_tp.py` | `json, os, shutil, time, urllib.parse` | `flask` (Blueprint dll.) | — | — |
| `ui.py` | `json, sqlite3, time, subprocess, sys, os, shutil, re, copy, itertools, platform, secrets, datetime, pathlib` | `flask` | `indeks, pengaturan, letak, langganan`, fitur: `pilun_ext, pilun_tp, pilun_akun, pilun_bebas, pilun_kanit, pilun_lama, pilun_arsip, pilun_lama_kelola, pilun_lama_ambil, pilun_lama_tulis, pilun_sinkron` (semua dalam `try/except`) | `google_auth_oauthlib.flow.InstalledAppFlow`, `google.oauth2.id_token`, `google.auth.transport.requests` — hanya di `login_google()`; lokal `mesin`, `pilun_selra`; stdlib `hashlib, socket, zipfile, html` di beberapa handler |

### 1c. Ringkasan pihak ketiga → nama paket pip yang benar

| Impor di kode | Paket pip | Dipakai oleh |
|---|---|---|
| `flask` | `Flask` | ui, pilun_akun, pilun_arsip, pilun_bebas, pilun_ext, pilun_kanit, pilun_lama, pilun_lama_kelola, pilun_lama_tulis, pilun_sinkron, pilun_tp (+ malas di pilun_lama_ambil) |
| `werkzeug.utils` | `Werkzeug` (dependensi Flask, tapi diimpor langsung) | pilun_lama_kelola |
| `jinja2` | `Jinja2` (dependensi Flask, diimpor langsung) | mesin (`cmd_generate`), pilun_arsip, pilun_lama_kelola, pilun_selra |
| `markupsafe` | `MarkupSafe` (dependensi Flask, diimpor langsung) | pilun_arsip, pilun_selra |
| `lxml` | `lxml` | mesin |
| `docxtpl` | `docxtpl` | mesin (malas, di `cmd_generate()`) |
| `openpyxl` | `openpyxl` | pilun_lama, pilun_lama_kelola (level atas); pilun_lama_ambil (malas) |
| `cryptography` | `cryptography` | langganan |
| `googleapiclient` | `google-api-python-client` | pilun_lama_tulis (malas, `Lembar.__init__()`) |
| `google.oauth2`, `google.auth` | `google-auth` | ui (`login_google`), pilun_lama_ambil, pilun_lama_tulis |
| `google_auth_oauthlib` | `google-auth-oauthlib` | ui (`login_google`) |
| `google_auth_httplib2` | `google-auth-httplib2` | pilun_lama_ambil (fallback) |
| `httplib2` | `httplib2` | pilun_lama_ambil (fallback) |

**TIDAK ditemukan** di 18 modul root (jangan dimasukkan ke requirements atas dasar tebakan):
`requests` (yang ada adalah `google.auth.transport.requests` = bagian `google-auth`, dan
`urllib.request` stdlib), `docx` / `python-docx` (tidak diimpor langsung — ia hanya
dependensi transitif `docxtpl`), `PIL` / `Pillow`.

**Stdlib gabungan:** `argparse, base64, calendar, colorsys, copy, csv, datetime,
functools, hashlib, html, io, itertools, json, os, pathlib, platform, re, secrets,
shutil, socket, sqlite3, subprocess, sys, tempfile, threading, time, traceback,
urllib.parse, urllib.request, zipfile, collections`.

**Konsekuensi provisioning:** paket inti yang bila hilang meruntuhkan start `ui.py`
adalah `Flask` (+ `Werkzeug/Jinja2/MarkupSafe` ikutannya) dan `cryptography`
(dijadikan impor level atas oleh `langganan.py`, yang diimpor `ui.py` tanpa `try`).
`lxml`/`docxtpl` hanya dibutuhkan saat `mesin` dipanggil; `openpyxl` mematikan modul
data-lama (dibungkus `try` di `ui.py`, jadi aplikasi inti tetap hidup).

---

## 2. `config/lokal.json` — 3 kunci + cara membaca

Nama kunci persis (semua bertipe `str`, berisi path absolut Windows):

| Kunci | Pola generik nilainya |
|---|---|
| `perkara_dir` | `X:\My Drive\PILUN\perkara` |
| `config_dir` | `X:\My Drive\PILUN\config` |
| `templates_dir` | `X:\My Drive\PILUN\templates` |

(Huruf drive diganti `X:`; struktur relatifnya: `<root Drive>\My Drive\PILUN\<subfolder>`.)

Cara kode membacanya:

- **`pengaturan.py`** adalah satu-satunya pembaca. Konstanta
  `LOKAL_CFG = letak.DATA / "config"` — jadi `lokal.json` selalu dicari di folder
  `config/` **lokal** (di samping program / di `%LOCALAPPDATA%\PILUN\config` bila beku,
  lihat `letak.py::_data()` dan `letak.DATA`), BUKAN di `config_dir` Drive.
- Fungsi: `pengaturan._muat(f)` → `pengaturan.config()` menggabungkan
  `config.json` lalu **menimpanya** dengan `lokal.json`
  (`c.update(_muat(LOKAL_CFG / "lokal.json"))`).
- Akses per kunci: `pengaturan.perkara_dir()`, `pengaturan.config_dir()`,
  `pengaturan.templates_dir()`, plus kunci opsional ke-4 `personel`
  (`pengaturan.path_personel()`) yang tidak ada di `lokal.json` contoh ini.
- **Fallback bila berkas/kunci tidak ada:** `_muat()` menangkap `FileNotFoundError`
  → `{}` (tidak crash). Default per kunci: `perkara_dir` → `"perkara"` (relatif),
  `config_dir` → `LOKAL_CFG` (config lokal), `templates_dir` → `AKAR / "templates"`,
  `personel` → `config_dir() / "personel.json"`.
- `config/config.json` lokal sendiri berisi 2 kunci `str`: `templates_sumber`,
  `perkara_dir` — nilai `perkara_dir`-nya ditimpa oleh `lokal.json` bila ada.
- `letak.py` tidak membaca `lokal.json`; ia hanya menentukan `PROGRAM` vs `DATA`
  (`sys.frozen` → `%LOCALAPPDATA%\PILUN`, membuat `lokal/tmp/` dan `config/`).

---

## 3. Struktur folder PILUN (data di Drive) yang diharapkan kode

Tiga akar diarahkan oleh `lokal.json` (§2). Bukti nama fungsi/berkas:

### `perkara_dir/` — dibuktikan oleh `indeks.kumpul()`/`bangun_indeks()`, `ui.baru()`, `mesin.folder_perkara()`
- `perkara_dir/<tahun>/<folder-perkara>/perkara.json` — `indeks.kumpul()` melakukan
  `rglob("perkara.json")`; `ui.baru()` membuat `Path(CFG["perkara_dir"]) / <tahun> / <folder>`
  (`folder.mkdir(parents=True)`); `mesin.folder_perkara()` mensyaratkan tepat 2 tingkat
  relatif (`perkara_dir/<tahun>/<folder>`).
- Di folder perkara yang sama: hasil `*.docx` (`ui` memindai `folder.rglob("*.docx")`),
  kunci kerja `.kunci.json` (`ui._path_kunci()` / `mesin.cek_konflik()`), cadangan
  `perkara.json.bak_<waktu>` (maks. 5, `mesin.simpan()`).
- Struktur isi `perkara.json` mengikuti `config/kerangka_perkara.json` — kunci tingkat
  atas: `perkara, pelapor, terlapor, tersangka, saksi, pemilik, undangan, ba, tim,
  nomor, tanggal, berulang, kelola` (semua objek; `berulang.panggilan`,
  `kelola.anggota`, `kelola.riwayat` berupa list).
- Saudara dari `perkara_dir` (induknya, di root PILUN Drive):
  `perkara_arsip/` (`ui._folder_arsip()` = `parent / "perkara_arsip"`) dan
  `dokumen_bebas/<tahun>/<folder>/isian.json` (`pilun_bebas.akar_bebas()` =
  `parent / "dokumen_bebas"`, dapat ditimpa kunci config `bebas_dir`).

### `config_dir/` — dibuktikan oleh `ui.py` (baris awal), `mesin.cfg()`, `langganan.folder()`
Berkas yang dibuka langsung dari sini saat start/fitur:
`dokumen.json` dan `kerangka_perkara.json` (**dimuat tanpa `try` di level atas `ui.py`**),
`personel.json` (`pengaturan.path_personel()`), `tindak_pidana.json`
(`ui._path_pidana()`, dengan fallback ke `config/` lokal program), serta oleh `mesin`:
`config.json`, `turunan.json`, `baca_ulang.json`.
Subfolder langganan: `langganan/aktif/<id>.json` dan `langganan/permintaan/<id>.json`
(`langganan.folder()` = `config_dir() / "langganan"`).

### `templates_dir/` — dibuktikan oleh `mesin.TPL_DIR`, `mesin.cmd_normalisasi()`/`cmd_generate()`
- Folder berisi templat `*.docx` (diabaikan yang berawalan `~`/`_`); di arsip sumber
  folder `templates/` berisi 18 berkas `.docx` aktif (+ 2 `.bak`).

### Di luar tiga akar di atas (penting untuk installer)
- **`data_lama/` TIDAK diarahkan oleh `pengaturan`** — `pilun_lama.py` meng-hardcode
  `SIMPAN = <root Drive>\PILUN\data_lama` dan `AKAR = <drive>:\PILUN` di level modul.
  Isi yang diharapkan: `unit_<n>.json` (`pilun_lama.muat_unit()`), `pemetaan_penyidik.json`,
  `sinkron_pilun.json`. `pilun_lama_tulis.py` juga meng-hardcode `AKAR` yang sama.
  → Risiko provisioning: mengganti huruf drive lewat `lokal.json` saja TIDAK memindahkan
  jalur data-lama/Sheets ini.
- Folder program lokal: `tampilan/` (template Flask, `Flask(template_folder="tampilan")`),
  `static/`, `config/` lokal, dan `lokal/` yang ditulisi: `lokal/indeks.db`
  (`indeks.DB`, SQLite, boleh dihapus & dibangun ulang), `lokal/kunci_sesi.txt`
  (`ui._kunci_sesi()`, dibuat otomatis bila < 32 karakter), `lokal/tmp/`,
  `lokal/impor/*.xlsx` (`pilun_lama.IMPOR`), `lokal/tulis_sheets.jsonl`,
  `lokal/sinkron_sheets.jsonl`.

---

## 4. `config/saya.json` dan `config/personel.json`

### `saya.json`
- Isi berkas di arsip: objek dengan **1 kunci saja: `id` (`str`)**.
- Status di kode saat ini: header `pengaturan.py` menyebut saya.json "identitas laptop
  ini (dibaca ui.py langsung)", tetapi **tidak ada kode root yang membuka `saya.json`** —
  komentar di `ui.py` menegaskan login Google *menggantikan* `config/saya.json`.
  Identitas berjalan datang dari sesi Flask lewat `ui._saya()`, berbentuk dict
  `{id: str, unit: str, peran: list, ok: bool, ket: str}` yang dicocokkan ke
  `personel.json` (id + email sesi). Jadi installer tidak perlu memprovisioning
  `saya.json` untuk jalur login sekarang; berkas itu warisan.

### `personel.json`
- Tingkat atas: **bukan objek, melainkan `list`** (di arsip: 39 entri).
  `pengaturan.personel()` mengembalikan `[]` bila berkas gagal dibaca (fallback aman).
- Setiap entri adalah objek dengan tepat 3 kunci (seragam di semua entri arsip):

| Kunci | Tipe |
|---|---|
| `id` | `str` |
| `unit` | `str` |
| `peran` | `list` (of `str`) |

- Kode juga membaca kunci opsional pada entri yang sama bila ada — `email` (`str`,
  dipakai `_saya()`/`login_google()` untuk mencocokkan akun Google) dan `aktif`
  (bool/str, dipakai `ui._aktif()`; ketiadaan = dianggap aktif). Kedua kunci ini
  **tidak ada** di salinan arsip, jadi salinan itu tidak cukup untuk login Google —
  yang dipakai produksi adalah `personel.json` di `config_dir` Drive.

---

## 5. `langganan.py` — material verifikasi & cara cek status

- Material publik: **konstanta string base64 bernama `PUBLIK` yang tertanam langsung
  di dalam `langganan.py`** (kunci publik Ed25519 mentah, didekode dengan
  `base64.b64decode` lalu `Ed25519PublicKey.from_public_bytes(...)`).
  Tidak ada berkas kunci publik terpisah yang dirujuk/dibaca dari disk.
  (Nilai konstantanya tidak dikutip di laporan ini.)
- Catatan langganan yang diverifikasi: berkas JSON per pemakai di
  `config_dir()/langganan/aktif/<id-yang-disaring>.json` (`langganan.folder()`,
  `langganan._nama()`), berisi antara lain tanda tangan pada kunci `ttd`;
  pesan yang diverifikasi dibangun oleh `langganan._pesan(c)` dari
  `id, email, sampai, dibuat`.
- Fungsi cek status: **`langganan.status(sid, email, peran)`** → `(aktif, sampai, keterangan)`.
  Alurnya: peran dalam `SELALU_AKTIF` (`pengelola, kasat, kbo, kanit, operator`)
  → langsung aktif; selain itu baca catatan aktif (`FileNotFoundError` → "belum ada
  langganan") lalu **`langganan.nilai(c, sid, email)`** memverifikasi tanda tangan
  Ed25519, kecocokan id/email, dan tanggal `sampai` vs hari ini.
- Penandatanganan (hanya mesin developer): `langganan.buat_catatan()` /
  `langganan.setujui()` membaca kunci privat dari path pada variabel lingkungan
  `PILUN_KUNCI`, atau fallback `X:\PILUN_KUNCI\langganan_rahasia.pem`
  (nama berkas: `langganan_rahasia.pem`, di luar folder aplikasi/Drive).
  `langganan.bisa_menyetujui()` = cukup memeriksa keberadaan berkas itu.
  Permintaan aktivasi: `langganan.minta()` / `langganan.permintaan()` di
  subfolder `langganan/permintaan/`.

---

## 6. Google Sheets / OAuth — siapa membaca apa, dan bila berkas hilang

| Berkas | Pembaca | Kapan dibaca |
|---|---|---|
| `config/google_oauth.json` | `ui.py::login_google()` — `InstalledAppFlow.from_client_secrets_file(AKAR / "config" / "google_oauth.json", scopes=[openid, email])` | Hanya saat rute `POST /login/google` dipanggil; impor Google-nya pun malas di dalam fungsi itu |
| `config/google_sheets_kunci.json` (kunci service account) | `pilun_lama_tulis.py` — konstanta `KUNCI = AKAR / "config" / "google_sheets_kunci.json"` dengan `AKAR` **hardcode** `<drive>:\PILUN` (bukan `letak`/`pengaturan`); dibaca di `Lembar.__init__()` via `Credentials.from_service_account_file(...)`. Juga dipakai ulang oleh `pilun_lama_ambil.py::_unduh()` lewat `T.KUNCI` | Hanya saat objek `Lembar` dibuat, yaitu saat fitur tulis/ambil/sinkron Sheets dijalankan |
| `config/google_sheets_uji.txt` | `pilun_lama_tulis.Lembar.__init__()` — konstanta `SASARAN`; teksnya dicari pola `/d/<spreadsheet-id>/` atau dipakai utuh sebagai ID. Judul spreadsheet wajib memuat `SALINAN UJI` (`_sasaran()`) | Sama: saat `Lembar` dibuat |
| `config/google_sheets_asli.txt` | `pilun_lama_tulis.Lembar.__init__()` — konstanta `SASARAN_ASLI`; **keberadaannya** (`SASARAN_ASLI.exists()`) mengalihkan sasaran dari salinan uji ke spreadsheet asli, dengan penjaga sebaliknya (judul asli tidak boleh memuat `SALINAN UJI`) | Sama: saat `Lembar` dibuat |

Pemakai `Lembar` (`T.BUAT_LEMBAR()`): `pilun_lama_tulis` sendiri (rute `/lama/selesai`),
`pilun_lama_ambil._unduh()` (unduh `.xlsx` baca-saja, scope `drive.readonly`,
token di-refresh lalu ekspor via `urllib.request`), dan `pilun_sinkron`
(fungsi-fungsi tulis/sinkron, `T.BUAT_LEMBAR()` di beberapa handler).

**Bila berkas tidak ada — TIDAK crash saat impor/start:**
- Ketiga modul Sheets/OAuth hanya mendefinisikan konstanta path saat impor; tidak ada
  yang membuka berkas Google apa pun di level atas. `ui.py` mengimpor
  `pilun_lama_tulis`/`pilun_lama_ambil` pun di dalam `try/except`.
- `google_oauth.json` hilang → pengecualian tertangkap `except Exception` di
  `login_google()`; pengguna hanya melihat halaman login dengan pesan
  "Login Google gagal atau dibatalkan (…)" — aplikasi tetap hidup, tetapi
  **tidak ada yang bisa login** (ini satu-satunya jalur login).
- `google_sheets_kunci.json` / `google_sheets_*.txt` hilang → galat baru muncul saat
  fitur terkait dipakai (`Lembar.__init__()`: `read_text` pada `.txt` sasaran atau
  `from_service_account_file` pada kunci akan melempar; `pilun_sinkron`/
  `pilun_lama_tulis` membungkus sebagian jalur dengan `Tolak`/pesan gagal di halaman).
  Fitur inti (daftar/detail/buat dokumen) tidak terpengaruh.
- Catatan provisioning: karena `AKAR` di `pilun_lama.py`/`pilun_lama_tulis.py`
  di-hardcode, berkas Sheets harus berada di `config/` pada path hardcode itu —
  menyalinnya hanya ke `config_dir` Drive atau folder program belum tentu terbaca.
  Sebaliknya `google_oauth.json` dibaca dari `AKAR` versi `ui.py`
  (= folder program, `Path(__file__).parent`), jadi ia milik folder program.

---

## 7. Rute Flask — untuk smoke test

Aplikasi: `Flask(__name__, template_folder="tampilan", static_folder="static")`,
dijalankan `ui.py` sebagai `127.0.0.1:5000`. Hampir semua rute di luar
`BEBAS_LOGIN = {login_halaman, login_google, keluar_sesi, static}` dijaga
`_wajib_login` (+ gerbang langganan di `before_request` kedua).

### Rute inti di `ui.py` (`@app.route`)

| Method | Path | Fungsi |
|---|---|---|
| GET | `/login` | `login_halaman` |
| POST | `/login/google` | `login_google` |
| GET | `/keluar` | `keluar_sesi` |
| GET | `/langganan` | `langganan_halaman` |
| POST | `/langganan/minta` | `langganan_minta` |
| POST | `/langganan/setujui` | `langganan_setujui` |
| GET | `/` | `daftar` (Daftar Laporan) |
| GET | `/dashboard` | `dashboard` |
| GET | `/pidana.json` | `pidana_json` |
| POST | `/segarkan` | `segarkan` |
| GET | `/developer` | `developer` |
| GET, POST | `/baru` | `baru` (perkara baru) |
| GET | `/perkara` | `detail` |
| POST | `/lepas` | `lepas` |
| POST | `/paksa-buka` | `paksa_buka` |
| POST | `/tunjuk` | `tunjuk` |
| GET, POST | `/kelola` | `kelola` |
| GET | `/edit` | `edit` |
| POST | `/simpan` | `simpan` |
| POST | `/buat` | `buat` (generate dokumen) |
| POST | `/catat-nomor` | `catat_nomor` |
| POST | `/isi-nomor` | `isi_nomor` |
| POST | `/baca-ulang` | `baca_ulang` |
| POST | `/buka` | `buka` |
| GET | `/isian` | `isian` |
| POST | `/isian-buat` | `isian_buat` |
| GET, POST | `/hapus` | `hapus` |

### Rute modul fitur (terdaftar via `init_app`/`register_blueprint`, masing-masing dalam `try/except` di `ui.py`)

- Blueprint `pilun_akun` (`url_prefix=/developer/akun`): `GET /developer/akun/`,
  `POST /developer/akun/setujui|tambah|ubah|status`
- Blueprint `pilun_tp` (`url_prefix=/developer/tindak-pidana`): `GET /developer/tindak-pidana/`,
  `POST /developer/tindak-pidana/tambah|ubah|hapus`
- Blueprint `pilun_ext` (`url_prefix=/developer/ext`): `GET /developer/ext/ui.js`
  (satu-satunya rute dekorator di modul ini)
- `pilun_bebas`: `GET /bebas`, `GET /bebas/isian`, `POST /bebas/buat|buka|hapus`
- `pilun_kanit`: `GET /dashboard-kanit`
- `pilun_arsip`: `GET /arsip-hitung` (pengalih cookie, via `add_url_rule`)
- `pilun_lama_kelola` + `pilun_lama_ambil` (prefix sama `ALAMAT="/developer/data-lama/"`):
  `GET /developer/data-lama/`, `POST /developer/data-lama/unggah|simpan|pasang|ambil`
- `pilun_lama_tulis`: `POST /lama/selesai`
- `pilun_sinkron` (`ALAMAT="/developer/sinkron/"`): `GET /developer/sinkron/`,
  `POST /developer/sinkron/tulis`
- `pilun_lama` dan `pilun_selra` tidak mendaftarkan rute sendiri (masuk lewat
  daftar/dashboard/`init_app` dan penambalan templat).

### Smoke test minimal yang disarankan
1. `GET /login` → 200 (halaman login tampil tanpa sesi).
2. `POST /login/google` dengan `google_oauth.json` terpasang → kembali ke `/`.
3. `GET /` dan `GET /dashboard` → 200 sesudah login.
4. `GET /developer` → 200 untuk peran pengelola (sekaligus memeriksa status sistem:
   folder perkara, indeks, langganan).
5. `GET /baru`, `GET /perkara?…`, `GET /bebas`, `GET /dashboard-kanit` → 200.
6. Fitur Sheets cukup diuji terpisah (`/developer/data-lama/`, `/developer/sinkron/`)
   karena bergantung berkas kredensial di §6.

---

## Temuan lintas-bab yang memengaruhi paket installer

1. Start `ui.py` **runtuh** bila `config_dir/dokumen.json` atau
   `config_dir/kerangka_perkara.json` tidak terbaca (dimuat tanpa `try` di level atas) —
   berbeda dengan berkas Google (§6) yang aman bila hilang.
2. Tiga path hardcode `<drive>:\PILUN` (`pilun_lama.AKAR/SIMPAN`,
   `pilun_lama_tulis.AKAR`) dan fallback kunci privat langganan tidak mengikuti
   `lokal.json`/`pengaturan` — wizard installer yang hanya menulis 3 kunci
   `lokal.json` belum memindahkan jalur-jalur ini.
3. `personel.json` versi Drive (dengan `email`) adalah syarat login Google;
   salinan arsip tanpa `email` tidak bisa dipakai untuk login.
