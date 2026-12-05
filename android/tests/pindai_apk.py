#!/usr/bin/env python3
"""Pemindai kredensial tertanam untuk APK PILUN (Fitur 4, irisan 5).

Memeriksa setiap entri arsip APK (sesudah dekompresi) dan byte mentah
arsip untuk MATERI kredensial akun layanan, bukan sekadar nama kolom:
sebuah blok kunci privat dikenali dari header PEM yang diikuti tubuh
base64 panjang dan rapat (baik PEM mentah maupun tertanam di JSON
`"private_key": "-----BEGIN ..."`).

Nama kolom seperti "service_account"/"private_key" dan literal header
PEM yang dipakai kode validator sebagai pola pencarian TIDAK ditandai:
di sana tidak ada tubuh base64 panjang yang rapat sesudah header.

Batas: heuristik pola yang dikenal. Lolos berarti tidak ditemukan materi
kredensial dalam bentuk di atas; bukan bukti melawan penyamaran sengaja
(pengkodean berlapis, enkripsi, pemecahan string).

Pakai: pindai_apk.py <berkas.apk> [berkas.apk ...]
Keluar: 0 bersih, 1 ditemukan materi, 2 galat baca.
"""
import re
import sys
import zipfile

HEADER_PEM = re.compile(rb"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----")
BUKAN_ALFABET = re.compile(rb"[^A-Za-z0-9+/=]")
PANJANG_TUBUH_MINIMUM = 200
RASIO_TUBUH_MINIMUM = 0.9
JENDELA = 16384


def ada_tubuh_pem(data: bytes) -> bool:
    """True bila ada header PEM diikuti tubuh base64 panjang dan rapat."""
    for cocok in HEADER_PEM.finditer(data):
        sisa = data[cocok.end():cocok.end() + JENDELA]
        akhir = sisa.find(b"-----END")
        # Tanpa penanda END pun tubuh panjang yang rapat tetap materi kunci;
        # rasio terhadap seluruh jendela yang menjaga literal kode lolos.
        jendela = sisa[:akhir] if akhir >= 0 else sisa
        tubuh = BUKAN_ALFABET.sub(b"", jendela)
        if len(tubuh) < PANJANG_TUBUH_MINIMUM:
            continue
        if len(tubuh) / max(len(jendela), 1) < RASIO_TUBUH_MINIMUM:
            continue
        return True
    return False


def pindai_apk(jalur: str) -> list[str]:
    """Kembalikan daftar nama entri yang memuat materi kredensial."""
    temuan: list[str] = []
    with open(jalur, "rb") as berkas:
        if ada_tubuh_pem(berkas.read()):
            temuan.append("<byte-mentah-arsip>")
    with zipfile.ZipFile(jalur) as arsip:
        for info in arsip.infolist():
            if info.is_dir():
                continue
            if ada_tubuh_pem(arsip.read(info.filename)):
                temuan.append(info.filename)
    return temuan


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("pakai: pindai_apk.py <berkas.apk> [...]", file=sys.stderr)
        return 2
    gagal = False
    for jalur in argv[1:]:
        try:
            temuan = pindai_apk(jalur)
        except (OSError, zipfile.BadZipFile) as galat:
            print(f"GALAT membaca {jalur}: {galat}", file=sys.stderr)
            return 2
        if temuan:
            gagal = True
            for nama in temuan:
                print(f"DITEMUKAN materi kredensial: {jalur} :: {nama}")
        else:
            print(f"BERSIH: {jalur}")
    return 1 if gagal else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
