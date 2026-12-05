#!/usr/bin/env python3
"""Tes pemindai kredensial APK (Fitur 4, irisan 5).

Arsip sintetis:
- bersih: memuat literal yang sah di aplikasi (nama kolom JSON, header PEM
  sebagai pola pencarian validator, base64 pendek) -> tidak boleh ditandai;
- kotor JSON: JSON akun layanan realistis dengan tubuh kunci panjang
  -> wajib ditandai;
- kotor PEM: blok PEM mentah dengan tubuh panjang -> wajib ditandai.
"""
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pindai_apk  # noqa: E402

TUBUH_PALSU = ("MIIEvgIBADANBgkqhkiG9w0BAQEFAASCBKgwggSkAgEAAoIBAQDQ" * 8)


def buat_apk(entri: dict[str, bytes]) -> str:
    pegangan, jalur = tempfile.mkstemp(suffix=".apk")
    os.close(pegangan)
    with zipfile.ZipFile(jalur, "w", zipfile.ZIP_DEFLATED) as arsip:
        for nama, isi in entri.items():
            arsip.writestr(nama, isi)
    return jalur


class PindaiApkTest(unittest.TestCase):
    def setUp(self):
        self.berkas = []

    def tearDown(self):
        for jalur in self.berkas:
            os.unlink(jalur)

    def apk(self, entri):
        jalur = buat_apk(entri)
        self.berkas.append(jalur)
        return jalur

    def test_literal_sah_aplikasi_lolos(self):
        # Meniru isi sah APK produksi: kode validator menyebut nama kolom
        # dan KEDUA header PEM sebagai pola pencarian yang berdekatan,
        # tanpa tubuh kunci di antaranya.
        isi = (
            b'FIELD_WAJIB = ["type", "project_id", "private_key_id", '
            b'"private_key", "client_email", "token_uri"]\n'
            b'if (bidang["type"] != "service_account") tolak()\n'
            b'pem.indexOf("-----BEGIN PRIVATE KEY-----")\n'
            b'pem.indexOf("-----END PRIVATE KEY-----")\n'
            b'base64_pendek = "QUJDREVGRw=="\n'
        )
        jalur = self.apk({"classes.dex": isi, "assets/mesin.py": b"print('pilun')"})
        self.assertEqual([], pindai_apk.pindai_apk(jalur))

    def test_json_akun_layanan_tertanam_ditandai(self):
        dokumen = {
            "type": "service_account",
            "project_id": "sintetis",
            "private_key_id": "abc",
            "private_key": "-----BEGIN PRIVATE KEY-----\n"
            + "\n".join(
                TUBUH_PALSU[i:i + 64] for i in range(0, len(TUBUH_PALSU), 64)
            )
            + "\n-----END PRIVATE KEY-----\n",
            "client_email": "fixture@pilun.invalid",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
        jalur = self.apk(
            {"assets/kunci.json": json.dumps(dokumen).encode("utf-8")}
        )
        temuan = pindai_apk.pindai_apk(jalur)
        self.assertIn("assets/kunci.json", temuan)

    def test_pem_mentah_ditandai(self):
        pem = (
            "-----BEGIN PRIVATE KEY-----\n"
            + "\n".join(
                TUBUH_PALSU[i:i + 64] for i in range(0, len(TUBUH_PALSU), 64)
            )
            + "\n-----END PRIVATE KEY-----\n"
        )
        jalur = self.apk({"assets/kunci.pem": pem.encode("utf-8")})
        self.assertIn("assets/kunci.pem", pindai_apk.pindai_apk(jalur))

    def test_main_mengembalikan_kode_benar(self):
        bersih = self.apk({"a.txt": b"halo"})
        kotor = self.apk({"b.txt": ("-----BEGIN PRIVATE KEY-----\n" + TUBUH_PALSU).encode()})
        self.assertEqual(0, pindai_apk.main(["pindai_apk.py", bersih]))
        self.assertEqual(1, pindai_apk.main(["pindai_apk.py", kotor]))
        self.assertEqual(2, pindai_apk.main(["pindai_apk.py", "/tidak/ada.apk"]))


if __name__ == "__main__":
    unittest.main()
