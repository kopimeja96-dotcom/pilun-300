# AUDIT-WHITELIST — PILUN Aplikasi 300 (Tugas A)

- Sumber (tidak diubah): `~/workspace/pilun-300/sumber/PILUN/`
- Staging: `~/workspace/pilun-300/paket/app/`
- Metode: salin HANYA whitelist (bukan salin-semua-lalu-hapus)
- Tanggal audit: 2026-12-02 (WIB)
- **Jumlah berkas staging: 62**
- **Ukuran total staging: 8013426 byte (7.64 MiB, `du -sh` ≈ 7.8M)**

Rincian hitungan: 18 modul Python root + 18 templates/*.docx aktif + 13 tampilan/*.html + 4 static/* + 8 config non-sensitif + 1 contoh_perkara.json = 62.

## 1. Daftar lengkap berkas staging

| # | Berkas (relatif ke paket/app/) | Ukuran (byte) |
|---|-------------------------------|---------------|
| 1 | `config/baca_ulang.json` | 783 |
| 2 | `config/config.json` | 116 |
| 3 | `config/dokumen.json` | 4088 |
| 4 | `config/kerangka_perkara.json` | 2642 |
| 5 | `config/lokal.json` | 152 |
| 6 | `config/pilun_ext.json` | 174 |
| 7 | `config/tindak_pidana.json` | 7765 |
| 8 | `config/turunan.json` | 555 |
| 9 | `contoh_perkara.json` | 4085 |
| 10 | `indeks.py` | 5605 |
| 11 | `langganan.py` | 6037 |
| 12 | `letak.py` | 713 |
| 13 | `mesin.py` | 39611 |
| 14 | `pengaturan.py` | 2064 |
| 15 | `pilun_akun.py` | 22268 |
| 16 | `pilun_arsip.py` | 24882 |
| 17 | `pilun_bebas.py` | 18846 |
| 18 | `pilun_ext.py` | 5273 |
| 19 | `pilun_kanit.py` | 8457 |
| 20 | `pilun_lama.py` | 32838 |
| 21 | `pilun_lama_ambil.py` | 9994 |
| 22 | `pilun_lama_kelola.py` | 33108 |
| 23 | `pilun_lama_tulis.py` | 27785 |
| 24 | `pilun_selra.py` | 14044 |
| 25 | `pilun_sinkron.py` | 61926 |
| 26 | `pilun_tp.py` | 12746 |
| 27 | `static/pilun.css` | 164029 |
| 28 | `static/pilun_cari.js` | 7734 |
| 29 | `static/pilun_menu.js` | 1875 |
| 30 | `static/pilun_panggung.js` | 10743 |
| 31 | `tampilan/bebas.html` | 16623 |
| 32 | `tampilan/bebas_isian.html` | 3247 |
| 33 | `tampilan/daftar.html` | 28540 |
| 34 | `tampilan/dashboard.html` | 16039 |
| 35 | `tampilan/dashboard_kanit.html` | 5146 |
| 36 | `tampilan/detail.html` | 31348 |
| 37 | `tampilan/developer.html` | 3293 |
| 38 | `tampilan/edit_panel.html` | 2233 |
| 39 | `tampilan/hapus_panel.html` | 1733 |
| 40 | `tampilan/isian_panel.html` | 2329 |
| 41 | `tampilan/kelola_panel.html` | 4371 |
| 42 | `tampilan/kerangka.html` | 6166 |
| 43 | `tampilan/menu_sub_perkara.html` | 2172 |
| 44 | `templates/BA PENAHANAN.docx` | 26173 |
| 45 | `templates/BA PENANGKAPAN.docx` | 25662 |
| 46 | `templates/BA PENYITAAN.docx` | 27573 |
| 47 | `templates/PEMBERITAHUAN HAN.docx` | 58285 |
| 48 | `templates/PEMBERITAHUAN KAP.docx` | 57889 |
| 49 | `templates/PEMBERITAHUAN TAP TSK.docx` | 42609 |
| 50 | `templates/PENETAPAN TERSANGKA.docx` | 59729 |
| 51 | `templates/PERMINTAAN PERSETUJUAN SITA.docx` | 60047 |
| 52 | `templates/SP KAP.docx` | 57901 |
| 53 | `templates/SP LIDIK, SP GAS LIDIK.docx` | 1891663 |
| 54 | `templates/SP SIDIK, SP GAS SIDIK, SPDP TERLAPOR.docx` | 63314 |
| 55 | `templates/SP. HAN.docx` | 66669 |
| 56 | `templates/SP. SITA.docx` | 64519 |
| 57 | `templates/SP2HP.docx` | 1876448 |
| 58 | `templates/STP.docx` | 57603 |
| 59 | `templates/SURAT PANGGILAN SAKSI.docx` | 74637 |
| 60 | `templates/SURAT PANGGILAN TERSANGKA.docx` | 70373 |
| 61 | `templates/UNDANGAN.docx` | 2658880 |
| 62 | `ui.py` | 119274 |

## 2. Audit pola rahasia (grep seluruh staging, termasuk XML di dalam .docx)

Pola yang dicari: `private_key`, `client_secret`, `BEGIN .*PRIVATE KEY`, `token`, `api_key`, `AIza`, `ghp_`, pola email pribadi.
Hasil dilaporkan sebagai berkas + nama pola saja; isi baris yang mengandung pola TIDAK dikutip.

| Berkas | Pola ditemukan |
|--------|-----------------|
| `langganan.py` | private_key, email |
| `pilun_bebas.py` | token |
| `pilun_lama.py` | token |
| `pilun_lama_ambil.py` | token |
| `static/pilun.css` | token |
| `ui.py` | client_secret, token |

Pola TIDAK ditemukan di berkas mana pun di staging:

- `BEGIN .*PRIVATE KEY` — tidak ditemukan
- `api_key` — tidak ditemukan
- `AIza` (awalan kunci Google API) — tidak ditemukan
- `ghp_` (awalan GitHub PAT) — tidak ditemukan

Catatan penilaian (tanpa mengutip isi):

- Hit `private_key` / `client_secret` / `token` di atas adalah kemunculan nama/identifier di kode (rujukan nama field/variabel), bukan blok kunci privat literal — dibuktikan oleh tidak adanya pola `BEGIN .*PRIVATE KEY`, `AIza`, dan `ghp_` di seluruh staging.
- Hit email di `langganan.py`: domain yang terdeteksi adalah domain contoh (`contoh.com` / `Contoh.com`, 3 kemunculan) — bukan alamat email pribadi nyata.
- Tidak ada nilai kredensial Google/GitHub yang terdeteksi dalam config yang disertakan (`baca_ulang.json`, `config.json`, `dokumen.json`, `kerangka_perkara.json`, `lokal.json`, `pilun_ext.json`, `tindak_pidana.json`, `turunan.json`). Perhatian lanjutan (bukan rahasia): `config/lokal.json` dan `config/config.json`/`pilun_ext.json` masih memuat path absolut lama (drive `G:`/`E:`) — itu urusan wizard/logika installer (Tugas berikutnya), bukan kebocoran kredensial.

## 3. Cek berkas kunci/sesi

- Pencarian `*.pem`, `*.key`, `*.env`, `*kunci*`, `*secret*` di staging: **tidak ada satu pun ditemukan**.
- Pencarian `*.bak*` di staging: **tidak ada**.
- Folder terlarang di staging: **tidak ada** (`lokal/`, `cadangan/`, `openbrowserclaw/`, `.openclaw/`, `perkara/`, `data_lama/`, `media/`, `document/`, `backup_pilun_ext/`, `__pycache__/`).

## 4. Keputusan config

- Disertakan (whitelist, 8): `baca_ulang.json`, `config.json`, `dokumen.json`, `kerangka_perkara.json`, `lokal.json`, `pilun_ext.json`, `tindak_pidana.json`, `turunan.json`.
- Tidak ada berkas config lain di sumber selain yang masuk daftar DILARANG di bawah, jadi tidak ada penambahan config di luar whitelist.
- `contoh_perkara.json` (root) DISERTAKAN: dirujuk oleh `mesin.py` (docstring/init dan alur placeholder/generate/baca-ulang di kode root).
- Berkas root lain TIDAK disertakan karena tidak ada di whitelist: `BACA_DULU.txt`, `PILUN.bat`, `PILUN_DESAIN.md` — PILUN.bat memang dirujuk alur lama tetapi di luar whitelist Tugas A; launcher/installer adalah tugas terpisah.

## 5. Berkas/folder yang sengaja DIBUANG (tidak masuk staging)

Sensitif / kredensial (DILARANG):
- `config/google_sheets_kunci.json`
- `config/google_oauth.json`
- `config/saya.json`
- `config/personel.json`
- `config/google_sheets_asli.txt`
- `config/google_sheets_uji.txt`
- `lokal/` (termasuk kunci sesi di dalamnya)

Data / cadangan / proyek lain / cache (DILARANG):
- `cadangan/`, `openbrowserclaw/`, `.openclaw/`, `.claude/`, `perkara/`, `data_lama/`, `media/`, `document/`, `backup_pilun_ext/`, `__pycache__/`
- `templates/PEMBERITAHUAN KAP.docx.bak_181`, `templates/STP.docx.bak_185` (2 berkas .bak di templates; templates aktif yang disalin tepat 18 .docx)
- `PILUN_SAVEPOINT.md`, `_tmp_aw.txt`

Di luar whitelist (tidak disalin, bukan karena sensitif):
- `BACA_DULU.txt`, `PILUN.bat`, `PILUN_DESAIN.md`

## Kesimpulan

Staging bersih untuk tahap berikutnya: 62 berkas, 8013426 byte. Tidak ditemukan kunci privat literal, kunci API Google (`AIza`), token GitHub (`ghp_`), berkas .pem/.key/.env, atau kredensial di config yang disertakan. Satu-satunya hit pola adalah nama identifier di kode dan email contoh di `langganan.py`.
