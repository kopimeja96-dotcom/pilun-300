# PROVISIONING — berkas yang sengaja TIDAK ada di repo/paket publik

Berkas berikut kredensial/identitas. Repo dan rilis ini publik, jadi berkas
ini **tidak pernah** disertakan. Developer menyalinnya manual ke mesin
terpasang (nama berkas saja yang dicatat di sini, isi tidak).

| Berkas | Tujuan penyalinan | Akibat bila belum ada |
|---|---|---|
| ~~`google_oauth.json`~~ | — | **Tidak lagi dipakai sejak v0.4.0-uji** (login username + PIN). Berkas lama di mesin terpasang boleh dibiarkan; tidak perlu disalin lagi. |
| `google_sheets_kunci.json` | `app\config\` | Hanya fitur tulis/ambil Google Sheets (data lama & sinkron) yang mati; fitur lain jalan. |
| `google_sheets_asli.txt`, `google_sheets_uji.txt` | `app\config\` | Sama seperti di atas (ID spreadsheet fitur Sheets). |

Yang TIDAK perlu disalin:

- `personel.json` — dibaca dari folder **config di Drive PILUN**
  (`config_dir`), bukan dari folder aplikasi. Pastikan versi Drive berisi
  `email` + `aktif` per orang; sejak v0.4.0-uji entri juga memuat
  `pin_hash` (hash PIN untuk masuk — diatur pengelola, bukan disalin).
- `config/saya.json` — **tidak dipakai lagi** oleh kode ini; identitas dari
  sesi login PIN. Jangan buat berkas ini.
- Kunci privat langganan (`langganan_rahasia.pem`) — hanya untuk persetujuan
  langganan di mesin developer (env `PILUN_KUNCI` atau folder kunci
  developer). **Tidak pernah** disalin ke laptop pengguna, paket, atau repo.
- `indeks.db` — dibuat ulang otomatis oleh aplikasi saat mulai
  (`letak.DATA\lokal\indeks.db`); jangan menyalin indeks lama.
