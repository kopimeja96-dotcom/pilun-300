"""Tes modul pilun_pin — hash PIN personel (v0.4.0-uji, login PIN).

Ditulis SEBELUM modulnya ada (TDD). Kontrak:
- PIN = string 4-8 digit angka.
- Hash = PBKDF2-HMAC-SHA256 stdlib, salt acak per akun, format
  "pbkdf2_sha256$<iterasi>$<salt_hex>$<hash_hex>" disimpan di field
  pin_hash entri personel.json. Field lama tidak berubah; entri tanpa
  pin_hash berarti belum punya PIN.
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import pilun_pin  # noqa: E402


def personel_contoh():
    return [
        {"id": "andi", "unit": "Unit 1", "peran": ["pengelola"],
         "email": "andi@contoh.id", "aktif": True},
        {"id": "budi", "unit": "Unit 1", "peran": ["kanit"],
         "email": "budi@contoh.id", "aktif": True},
    ]


class TestSahPin(unittest.TestCase):
    def test_pin_sah(self):
        for pin in ("1234", "123456", "12345678", "0000"):
            self.assertTrue(pilun_pin.sah_pin(pin), pin)

    def test_pin_tidak_sah(self):
        for pin in ("123", "123456789", "12a4", "", " 1234", "1234 ",
                    "12 34", None, 1234, "１２３４"):
            self.assertFalse(pilun_pin.sah_pin(pin), repr(pin))


class TestHash(unittest.TestCase):
    def test_format_hash(self):
        h = pilun_pin.buat_hash("123456")
        m = re.fullmatch(r"pbkdf2_sha256\$(\d+)\$([0-9a-f]+)\$([0-9a-f]+)", h)
        self.assertIsNotNone(m, h)
        self.assertGreaterEqual(int(m.group(1)), 100_000)   # iterasi layak
        self.assertGreaterEqual(len(m.group(2)), 32)        # salt >= 16 byte

    def test_salt_acak_hash_berbeda(self):
        self.assertNotEqual(pilun_pin.buat_hash("123456"),
                            pilun_pin.buat_hash("123456"))

    def test_buat_hash_pin_salah_ditolak(self):
        for pin in ("123", "abcdef", ""):
            with self.assertRaises(ValueError):
                pilun_pin.buat_hash(pin)

    def test_periksa_benar_dan_salah(self):
        h = pilun_pin.buat_hash("998877")
        self.assertTrue(pilun_pin.periksa_hash("998877", h))
        self.assertFalse(pilun_pin.periksa_hash("998878", h))
        self.assertFalse(pilun_pin.periksa_hash("", h))

    def test_periksa_hash_rusak_tidak_meledak(self):
        for rusak in ("", "bukan-hash", "pbkdf2_sha256$abc$zz$yy",
                      "lain$1$aa$bb", None):
            self.assertFalse(pilun_pin.periksa_hash("123456", rusak), repr(rusak))


class TestPersonel(unittest.TestCase):
    def test_tetapkan_dan_verifikasi(self):
        daftar = personel_contoh()
        entri = pilun_pin.tetapkan_pin(daftar, "budi", "112233")
        self.assertTrue(entri["pin_hash"].startswith("pbkdf2_sha256$"))
        self.assertTrue(pilun_pin.akun_punya_pin(entri))
        self.assertTrue(pilun_pin.verifikasi_pin(daftar, "budi", "112233"))
        self.assertFalse(pilun_pin.verifikasi_pin(daftar, "budi", "112234"))

    def test_tetapkan_tidak_mengubah_field_lama(self):
        daftar = personel_contoh()
        sebelum = dict(daftar[1])
        pilun_pin.tetapkan_pin(daftar, "budi", "112233")
        for kunci, nilai in sebelum.items():
            self.assertEqual(daftar[1][kunci], nilai, kunci)
        self.assertEqual(set(daftar[1]) - set(sebelum), {"pin_hash"})

    def test_tetapkan_id_tidak_ada(self):
        with self.assertRaises(ValueError):
            pilun_pin.tetapkan_pin(personel_contoh(), "hantu", "123456")

    def test_tetapkan_pin_tidak_sah(self):
        with self.assertRaises(ValueError):
            pilun_pin.tetapkan_pin(personel_contoh(), "budi", "abc")

    def test_tanpa_pin_hash_belum_punya_pin(self):
        daftar = personel_contoh()
        self.assertFalse(pilun_pin.akun_punya_pin(daftar[0]))
        self.assertFalse(pilun_pin.verifikasi_pin(daftar, "andi", "123456"))
        self.assertFalse(pilun_pin.cocok(daftar[0], "123456"))

    def test_verifikasi_id_tidak_ada(self):
        self.assertFalse(pilun_pin.verifikasi_pin(personel_contoh(), "hantu", "123456"))


if __name__ == "__main__":
    unittest.main()
