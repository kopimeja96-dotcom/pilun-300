# Update Langsung dari Dalam Aplikasi (v0.5.0-uji)

Sejak v0.5.0-uji, tombol **Perbarui** pada banner versi baru tidak lagi
sekadar membuka halaman rilis: aplikasi mengunduh dan memasang
pembaruannya sendiri. Modulnya `app/pembaruan.py`; rute HTTP-nya di
`ui.py` (`POST /versi/perbarui`, `GET /versi/status`, keduanya wajib
sesi masuk, peran apa pun boleh); panel progresnya di banner
`tampilan/kerangka.html` (pola `.info` yang sama dengan banner lama).

## Alur

1. Pengguna menekan **Perbarui**. Aplikasi mencari rilis terbaru di
   daftar rilis GitHub `kopimeja96-dotcom/pilun-300` (mekanisme yang
   sama dengan `cek_versi.py`) dan mengambil URL aset
   `Setup_PILUN300-<tag>.exe` beserta `….exe.sha256` dari rilis itu.
2. Setup diunduh ke folder sementara **di luar** folder aplikasi
   (`%TEMP%\PILUN300-update\`), berjalan di thread latar. Panel di
   banner menampilkan progres (persen + MB) lewat polling sederhana ke
   `/versi/status`.
3. Unduhan **wajib lolos verifikasi SHA256** terhadap aset `.sha256`
   resmi sebelum apa pun dijalankan. Tidak cocok → berkas dihapus,
   panel menampilkan kegagalan, aplikasi tetap berjalan normal dan
   pengguna boleh mencoba lagi.
4. Sesudah terverifikasi, aplikasi menulis **skrip pembantu**
   (`pembantu_pembaruan.py`, templat `SKRIP_PEMBANTU` di
   `pembaruan.py`) ke folder temp yang sama dan menjalankannya sebagai
   proses Python terpisah yang lepas (detached, interpreter privat
   aplikasi yang sama — dipilih ketimbang PowerShell agar tidak
   bergantung pada execution policy dan bahasanya sama dengan yang
   menulisnya). Lalu aplikasi **menutup dirinya** (keluar bersih
   sesudah respons terkirim).
5. Pembantu bekerja mandiri (jejaknya di `pembantu.log` di folder
   temp): menunggu port 5000 bebas (bukti server aplikasi berhenti),
   menjalankan Setup sampai selesai, lalu membuka pintasan
   **PILUN 300** (Desktop; cadangan: Start Menu) agar aplikasi jalan
   lagi dengan versi baru.

## Keamanan

- Unduhan hanya dari URL aset yang datang dari respons API daftar
  rilis repo resmi, dan URL-nya divalidasi berawalan
  `https://github.com/kopimeja96-dotcom/pilun-300/releases/download/`;
  nama aset harus persis mengikuti pola tag rilis.
- SHA256 diverifikasi **sebelum** berkas dijalankan; tidak ada jalur
  yang menjalankan unduhan tanpa verifikasi.
- Setup dijalankan dari folder temp, bukan dari folder aplikasi, dan
  aplikasi sudah berhenti sebelum pemasang menyalin berkas (tidak ada
  berkas aplikasi yang terkunci).

## Kegagalan

Semua kegagalan berakhir di keadaan `gagal` pada status: aset tidak
ditemukan di rilis terbaru, jaringan putus di tengah unduhan, hash
tidak cocok. Pada semua kasus itu aplikasi **tetap bisa dipakai**,
panel memberi pesan yang jelas (termasuk anjuran unduh manual), dan
tombol Perbarui bisa ditekan lagi. Tautan **unduh manual dari halaman
rilis** tetap ada di banner sebagai cadangan; **Abaikan** tetap
berfungsi seperti sebelumnya.

## Catatan migrasi

Fitur ini baru ada **di dalam** v0.5.0-uji, jadi lompatan dari v0.4.0
ke v0.5.0 tetap satu kali manual (unduh Setup v0.5.0-uji dari halaman
rilis dan jalankan seperti biasa — banner di v0.4.0 sudah
menawarkannya). Mulai v0.5.0, pembaruan berikutnya (v0.6.0 dan
seterusnya) dapat dilakukan langsung dari banner tanpa membuka
browser.
