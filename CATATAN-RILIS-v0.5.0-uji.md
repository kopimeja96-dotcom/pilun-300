# PILUN Aplikasi 300 — v0.5.0-uji

Rilis fitur: **update langsung dari dalam aplikasi**. Tombol Perbarui
pada banner versi baru kini mengunduh dan memasang pembaruan sendiri —
tidak perlu lagi membuka halaman rilis dan menjalankan Setup secara
manual. Fitur lain (login PIN, dokumen SELRA, tulis-balik per unit)
tidak berubah.

## Yang baru

### Update langsung dari banner
- Tekan **Perbarui** → aplikasi mengunduh Setup versi baru dari aset
  rilis resmi GitHub ke folder sementara, dengan **panel progres**
  (persen + MB) di banner.
- Unduhan **wajib lolos verifikasi SHA256** terhadap berkas `.sha256`
  resmi sebelum dijalankan. Hash tidak cocok → berkas dihapus,
  aplikasi tetap berjalan, boleh coba lagi.
- Sesudah terverifikasi, aplikasi menutup dirinya, sebuah **pembantu
  terpisah** menunggu aplikasi berhenti, menjalankan Setup sampai
  selesai, lalu membuka lagi pintasan PILUN 300 — aplikasi kembali
  jalan dengan versi baru.
- Kegagalan (offline di tengah unduhan, aset tidak ditemukan, hash
  tidak cocok) ditampilkan jelas di panel dan **tidak mengganggu
  aplikasi**. Tautan **unduh manual dari halaman rilis** tetap ada
  sebagai cadangan; tombol **Abaikan** tetap seperti sebelumnya.
- Rincian teknis: `docs/UPDATE-DALAM-APLIKASI.md`.

### Catatan migrasi (PENTING)
Fitur ini baru ada **di dalam** v0.5.0-uji, jadi pembaruan **dari
v0.4.0 ke v0.5.0 tetap manual satu kali**: unduh
`Setup_PILUN300-v0.5.0-uji.exe` dari halaman rilis ini dan jalankan
seperti biasa. Mulai v0.5.0, pembaruan berikutnya dapat dilakukan
langsung dari banner di dalam aplikasi.

## Aset
- `Setup_PILUN300-v0.5.0-uji.exe` — satu berkas installer (stub SFX Go
  + payload ZIP), di bawah 60 MB, tanpa GoogleDriveSetup di dalam
  paket (Drive diunduh saat pemasangan seperti v0.2+).
- SHA256 ada di berkas `.sha256` pendamping aset yang sama.

## Status uji (JUJUR)
- Teruji di Linux: suite penuh hijau — termasuk tes unit modul
  pembaruan (parsing aset rilis, penolakan URL luar repo, verifikasi
  hash cocok/gagal, mesin status unduhan, isi skrip pembantu) dan tes
  HTTP pada salinan terisolasi dengan pengunduh/pembantu **palsu**
  (alur mulai → status → selesai tercatat; hash gagal → aplikasi tetap
  hidup; belum masuk → ditolak). Tidak ada unduhan/Setup nyata yang
  dijalankan dalam tes.
- Alur pembaruan ujung-ke-ujung di Windows (unduh nyata → Setup nyata
  → aplikasi terbuka lagi) adalah verifikasi akhir oleh developer:
  tekan Perbarui pada banner v0.5.0-uji kelak bila v0.6.0-uji terbit,
  atau uji dengan rilis uji berikutnya.
