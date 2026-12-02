# Dokumen SELRA — aplikasi 300 (v0.3.0-uji)

Dokumen penyelesaian perkara (SELRA) sebagai berkas Word resmi, ditanam ke
aplikasi 300 mengikuti 12 keputusan developer (2 Des 2026). Logika murni ada
di `app/pilun_selra_dok.py`; rute UI di `app/ui.py` (`/selra`, `/selra/buat`,
`/selra/batal`); formulir di `app/tampilan/selra_dok.html`.

## Keputusan yang diterapkan

1. **Satu kerangka untuk semua penyelesaian** — yang berbeda hanya ALASAN.
   Pasangan template mengikuti tahap perkara: tahap **lidik** memakai
   pasangan Henti Lidik, tahap **sidik** memakai pasangan Henti Sidik (SP3).
2. **Sumber template = berkas contoh/hasil uji 30 Nov** di
   `~/workspace/pilun-kerja/template-henti/hasil/`.
3. **Format/susunan TIDAK diubah.** Berkas gabungan sidik dipecah menjadi
   dua berkas terpisah di batas dokumennya (elemen isi 20/21) tanpa mengubah
   isi: `SP HENTI SIDIK.docx` (61.303 B) dan `S. TAP HENTI SIDIK.docx`
   (57.897 B). Pasangan lidik memang sudah terpisah:
   `SP HENTI LIDIK.docx` (61.595 B) dan `S. TAP HENTI LIDIK.docx` (55.015 B).
   Keempatnya tersalin ke `app/templates/` dan terdaftar sebagai jenis
   dokumen di `app/config/dokumen.json` + `mesin.DOKUMEN_DEFAULT`
   (total jenis dokumen kini 21).
   Penyesuaian render minimal (tanpa mengubah susunan/format):
   - baris lampiran statis hasil konversi diganti pola loop standar yang
     sama persis dengan 18 template lama
     (`{%tr for a in anggota_unit %}` + satu baris contoh + `{%tr endfor %}`);
   - satu artefak sisa `{{ loop.index + 1 }}` di tabel Catatan SP Sidik
     diganti angka "3." sesuai hasil render uji 30 Nov (tanpa ini docxtpl
     gagal render);
   - template lidik tidak punya placeholder alasan (alasan contoh tertanam
     sebagai teks "bukan merupakan tindak pidana"), jadi alasan terpilih
     disisipkan pada posisi teks yang sama saat render; template sidik
     memakai placeholder `{{alasan_penghentian}}` bawaannya.
4. **Yang boleh membuat**: mengikuti gerbang kerja lama `_boleh_kerja` —
   pemegang perkara (penyidik/anggota perkara), Kanit (termasuk operator),
   Kasat, KBO. Tidak ada gerbang peran baru.
5. **Tersedia di semua tahap** — tombol "Dokumen SELRA" ada di halaman
   perkara tanpa syarat tahap (pilihan A).
6. **Dokumen dibuat → status perkara otomatis selesai** (lihat pemetaan).
   Keadaan sebelum dicatat di `perkara.json` kunci `selra` untuk pembatalan.
7. **Penomoran menumpang seri lama** dari contoh:
   - SP lidik: `SPPP/Henti.Lidik/<no>/<bulan>/<tahun>/Reskrim`
   - S.Tap lidik: `S.Tap/Henti.Lidik/<no>.A/<bulan>/<tahun>/Reskrim`
   - SP sidik: `SP. Henti.Sidik/<no>/<bulan>/<tahun>/Reskrim`
   - S.Tap sidik: `S.Tap/Henti.Sidik/<no>/<bulan>/<tahun>/Reskrim`
8. **Tulis balik spreadsheet bertoggle, default aktif.** Kait SELRA hanya
   menyalakan `kelola.tulis_sheet = True` untuk perkara LPM/SPM (lewat
   toggle "Tulis balik ke spreadsheet" di formulir SELRA, tercentang
   bawaan); penulisan sesungguhnya 100% jalur lama `pilun_sinkron` +
   `pilun_lama_tulis` (antrean Sinkron Spreadsheet). **Penjaga "SALINAN UJI"
   K202 TIDAK dicabut.**
9. **Perkara lama tetap dihitung dari spreadsheet.** Dokumen untuk perkara
   lama dapat dibuat belakangan lewat alur yang sama (halaman perkara /
   pop-up daftar perkara) — tidak ada pembuatan massal otomatis.
10. **Dokumen dibatalkan → status perkara ikut kembali** ke status sebelum
    dokumen dibuat (`/selra/batal`); berkas .docx yang sudah terbuat tetap
    tersimpan di folder perkara, catatan `selra.aktif` menjadi false.
11. **Perkara input aplikasi WAJIB ber-dokumen SELRA** untuk dinyatakan
    selesai: penjaga di panel Kelola menolak/mengarahkan perubahan status
    ke status selesai SELRA (`henti_lidik`, `sp3`, `rj`, `naik LP`) pada
    perkara non-arsip yang belum punya catatan SELRA aktif. Perkara arsip
    spreadsheet (`arsip`) cukup dari spreadsheet seperti sebelumnya.
12. **Panel Pimpinan tidak berubah** — tetap angka + detail, tanpa dokumen.

## Alur pembuatan

- **Dari halaman perkara** (semua tahap): tombol "Dokumen SELRA" membuka
  formulir pop-up isian — nomor SP, nomor S.Tap, tanggal, pilihan alasan
  (radio 10 opsi; opsi 9 membuka isian manual, opsi 10 membuka isian
  konteks gelar), dan toggle tulis balik. Pasangan template terpilih
  OTOMATIS sesuai tahap perkara saat itu. Hasil render masuk folder tahap
  perkara (`01 Lidik` / `02 Sidik`).
- **Dari daftar perkara**: pada formulir Ubah status di panel Kelola ada
  toggle **"buat dokumen SELRA juga"** (default tercentang); bila status
  tujuan adalah status selesai SELRA dan toggle menyala, pengguna
  diarahkan ke formulir SELRA untuk melengkapi placeholder yang kosong —
  pola yang sama seperti pembuatan dokumen lain.

## Pemetaan alasan → status

| Kode | Alasan | Status hasil |
|---|---|---|
| 1 | bukan merupakan tindak pidana | henti_lidik (lidik) / sp3 (sidik) |
| 2 | tidak terdapat cukup alat bukti | henti_lidik / sp3 |
| 3 | terdapat putusan pengadilan yang telah memperoleh kekuatan hukum tetap terhadap tersangka atas perkara yang sama | henti_lidik / sp3 |
| 4 | kedaluarsa | henti_lidik / sp3 |
| 5 | ditariknya pengaduan pada tindak pidana aduan | henti_lidik / sp3 |
| 6 | tercapainya penyelesaian perkara melalui mekanisme keadilan restoratif | rj |
| 7 | tersangka meninggal dunia | henti_lidik / sp3 |
| 8 | dihentikan demi hukum | henti_lidik / sp3 |
| 9 | Lain-lain (tulis manual) | henti_lidik / sp3 |
| 10 | Naik LP — ditingkatkan ke penyidikan | naik LP |

## Pilihan desain opsi 10 (Naik LP)

Tidak ada template Word khusus Naik LP. Sesuai keputusan, hasil wajib opsi
10 adalah **perubahan status menjadi `naik LP`** plus **frasa kesimpulan
tercatat** di `perkara.json` (`selra.kesimpulan`): awalan konteks gelar
dari formulir + frasa baku "disimpulkan bahwa peristiwa yang dilaporkan
merupakan tindak pidana, sehingga status penanganan ditingkatkan dari
tahap penyelidikan ke tahap penyidikan dan terhadap pengaduan tersebut
dibuatkan Laporan Polisi." Tidak ada berkas .docx yang dibuat untuk opsi
ini; pesan hasil menyebut "tanpa berkas Word (Naik LP)".

## Pola UI lama yang ditiru

Semua tampilan baru memakai sistem visual aplikasi lama apa adanya
(`app/static/pilun.css` + kerangka lama):

- formulir SELRA: pola `panel-kepala` / `kartu-k` / `label.pilih` /
  tombol `.utama` yang sama dengan formulir dokumen lain;
- toggle: pola centang formulir Ubah status di panel Kelola;
- banner versi baru: pola `.info` di `kerangka.html` dengan tombol
  "Perbarui" (tautan rilis) dan "Abaikan" (tersimpan di sesi).

## Kepatuhan tulis per unit (instruksi developer 19:09 WIB)

Tulis balik SELRA tidak membawa logika/format baru — ia hanya menyalakan
gerbang `tulis_sheet` pada jalur lama. Aturan per unit yang berlaku tetap
yang sudah ada di kode lama, dikunci oleh `tests/test_sinkron_unit.py`
(9 tes):

- `WARNA` tombol penyelesaian hanya **Unit 1 merah `ff0000`** dan
  **Unit 2 kuning `ffff00`**; Unit 3/4/5 tidak dicat — sinyal status lintas
  unit adalah **teks KET**, bukan warna.
- Format tulisan kolom LPM **berbeda per tab** (K238), termasuk format
  pengaduan tanpa LPM per unit.
- KET Unit 4 selama perkara berjalan = "disposisi penyidik" (K238_KET).
- Perkara tanpa penyidik pembantu **ditahan** untuk Unit 1/2/4
  (K265_TUNGGU); Unit 3 tetap ditulis dengan PENYIDIK kosong.
- Unit 5 (SIBUS): tab per blok penyidik (K253); saat selesai hanya KET
  diperbarui (HL/RJ) dan baris dicat kuning (K271/K273).
- Sisi baca tidak diubah: `baca_status` di `pilun_lama.py` (teks
  didahulukan, baru warna `WARNA_SELESAI` per unit).

## Bukti uji

- Tes unit: `tests/test_selra_dok.py` (15 tes) — render nyata docxtpl
  kedua pasangan, substitusi alasan lidik, seri nomor lama, status
  otomatis + pembatalan mengembalikan status, opsi 10 tanpa berkas Word.
- Uji asap HTTP ujung-ke-ujung pada salinan terisolasi (data uji, sesi
  suntikan; login Google asli tidak diuji): 17/17 lulus — buat perkara →
  `GET /selra` → `POST /selra/buat` alasan 1 menghasilkan
  `SP Henti Lidik.docx` + `S.Tap Henti Lidik.docx` sah di folder
  `01 Lidik` dan status menjadi `henti_lidik` → `POST /selra/batal`
  mengembalikan status ke `masuk`; banner versi tampil dan bisa ditutup.
