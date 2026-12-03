# LOGIN PIN — desain masuk username + PIN (v0.4.0-uji)

Sejak v0.4.0-uji aplikasi 300 masuk dengan **nama pengguna (ID personel)
+ PIN**, meniru pola Panel Pimpinan. Login Google dicabut seluruhnya.

## Mengapa aman dicabut (hasil audit OAuth, 2026-12-03)

Login Google lama di `ui.py` hanya gerbang identitas: `id_token` dibaca
untuk email terverifikasi, dicocokkan ke tepat satu entri `personel.json`,
lalu access/refresh token **dibuang**. Tidak ada satu pun panggilan API
Google yang memakai token pengguna — semua API nyata (tulis-balik Sheets,
ekspor xlsx "Ambil dari spreadsheet") memakai kunci akun layanan
`google_sheets_kunci.json`, dan data perkara adalah berkas lokal folder
Drive tersinkron. Jadi patch ini murni mengganti gerbang identitas.

## Format akun & hash

- Akun tetap `personel.json` di folder config Drive (`id`, `unit`,
  `peran[]`, `email`, `aktif`) — satu daftar tersinkron untuk semua
  laptop (keputusan developer 2026-12-03).
- Field baru per entri: **`pin_hash`** (string). Entri tanpa `pin_hash`
  = belum punya PIN; field lama tidak diubah.
- Format hash: `pbkdf2_sha256$<iterasi>$<salt_hex>$<hash_hex>` —
  PBKDF2-HMAC-SHA256 dari stdlib (`hashlib.pbkdf2_hmac`), salt acak
  16 byte per akun, 200.000 iterasi. Modul: `app/pilun_pin.py`.
- PIN sah: string **4–8 digit angka**.
- PIN dan hash tidak pernah ditampilkan di UI; yang tampil hanya status
  "Sudah diatur / Belum diatur".

## Alur masuk (ui.py)

- `GET /login` — formulir nama pengguna + PIN (halaman Masuk, tema sama).
- `POST /login` (`login_masuk`):
  - id tidak dikenal / akun nonaktif / PIN salah → pesan umum
    "Nama pengguna atau PIN salah." (tidak membocorkan akun ada/tidak).
  - akun aktif tetapi belum punya PIN → pesan khusus "PIN belum diatur
    untuk akun ini. Hubungi pengelola PILUN untuk menetapkan PIN Anda."
  - berhasil → sesi diisi pola lama: `id`, `email` **dari rekaman
    personel** (bukan dari pengguna), `masuk`, permanen 7 hari
    (`LOGIN_HARI`). `_saya()` kini hanya memeriksa id ada di personel +
    akun aktif (cek kesamaan email Google dibuang).
- Anti tebak: 5 kali gagal → id dikunci 5 menit (keadaan di memori
  proses `_KUNCI_LOGIN`; mulai ulang aplikasi mengosongkannya).
- Ikatan langganan Ed25519 tidak berubah: `langganan.status/minta/
  setujui` tetap menerima email dari sesi, yang kini berasal dari
  personel.json — catatan langganan lama tetap sah.

## Pengelolaan PIN

- **Pengelola** (peran `pengelola`): seksi "Kelola PIN personel" di
  halaman `/developer` — formulir per orang (PIN baru + ulangan) ke
  `POST /developer/pin`. Mengatur = menetapkan sekaligus mereset.
  Peran lain ditolak 403.
- **Pengguna sendiri**: menu "Ganti PIN" (`/pin`) — wajib PIN lama
  benar, PIN baru + ulangan, format 4–8 digit.

## Bootstrap (PIN pertama)

Belum ada satu pun PIN → belum ada yang bisa masuk. Dua jalur:

1. **Wizard** (`wizard.py`, pemasangan baru): sesudah folder PILUN
   dipilih, wizard menawarkan menetapkan PIN pengelola pertama
   (input tersembunyi via getpass) bila belum ada PIN sama sekali.
2. **`app/atur_pin_awal.py`** (konsol, untuk pemasangan lama yang
   memperbarui): menampilkan daftar akun, memilih akun ber-peran
   pengelola, menetapkan PIN pertamanya. **Menolak** akun yang sudah
   punya PIN dan akun bukan pengelola — reset selanjutnya lewat UI.

Keduanya menyimpan lewat cadangan `.bak_<tanggal>` + tulis atomik
(meniru `ui._simpan_personel`).

## Yang dicabut bersama login Google

- Rute `POST /login/google` + `InstalledAppFlow` di `ui.py`.
- Pemeriksaan launcher kode keluar 7 (menolak mulai tanpa
  `google_oauth.json`) — dicabut dari `launcher.pra_cek`.
- Langkah `salin_oauth` di wizard + berkas penanda
  `config/google_oauth.json.CONTOH` di repo.
- Dependensi `google-auth-oauthlib` di `requirements.txt`
  (`google-auth` + `googleapiclient` tetap untuk akun layanan).
- Berkas `google_oauth.json` yang sudah ada di mesin pengguna **tidak
  dihapus** — aplikasi hanya berhenti memakainya. Pemasang tetap
  mempertahankannya saat pembaruan (daftar `$ConfigPengguna`).

## Catatan keamanan

- Hash PIN ikut tersinkron di Drive karena personel.json tinggal di
  folder config Drive — konsekuensi yang disadari dari keputusan satu
  daftar akun. Yang tersinkron adalah **hash PBKDF2 bersalt**, bukan
  PIN; tetap perlakukan folder config Drive sebagai data terbatas.
- PIN adalah rahasia bersama yang bisa dibagi/ditebak; mitigasinya:
  KDF lambat + salt per akun, jeda kunci sesudah 5 kegagalan, dan
  aplikasi hanya melayani 127.0.0.1.
- Reset PIN orang lain hanya oleh pengelola; PIN pertama hanya bisa
  dibuat dari konsol mesin setempat (wizard/atur_pin_awal).
