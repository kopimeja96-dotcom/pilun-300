"""Kontrak personel/PIN; Drive diganti hanya selama pemanggilan tes."""

import copy
import hashlib
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "android/app/src/main/python"
sys.path.insert(0, str(SRC))

import auth_hp
import auth_personel as auth
import pilun_pin

def hash_uji(pin="1234"):
    salt = bytes(range(16))
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, 200_000)
    return f"pbkdf2_sha256$200000${salt.hex()}${dk.hex()}"

def drive_uji(data=None, exc=None):
    modul = types.ModuleType("drive_baca")
    jalur = []

    def baca_json(rel):
        jalur.append(rel)
        if exc is not None:
            raise exc
        return copy.deepcopy(data)

    modul.baca_json = baca_json
    return modul, jalur


class GalatDriveUji(Exception):
    def __init__(self, kode):
        self.kode = kode
        self.dapat_dicoba_ulang = True
        super().__init__("RAHASIA token dan isi personel")


class AuthPersonelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hash = hash_uji()

    def setUp(self):
        self.orang = {
            "id": "Uji-1", "unit": "A", "peran": ["operator"],
            "email": " UJI@EXAMPLE.TEST ", "pin_hash": self.hash,
        }

    def periksa(self, pid="Uji-1", pin="1234"):
        return auth.periksa([self.orang], pid, pin)

    def test_id_dicocokkan_persis(self):
        self.assertIsNotNone(self.periksa())
        for pid in ("uji-1", " Uji-1", "Uji-1 ", "", None, 1):
            with self.subTest(pid=pid):
                self.assertIsNone(self.periksa(pid=pid))

    def test_pin_ascii_empat_sampai_delapan_digit(self):
        for pin in ("1234", "12345", "123456", "1234567", "12345678"):
            with self.subTest(pin=pin):
                self.assertTrue(pilun_pin.sah_pin(pin))
                self.orang["pin_hash"] = hash_uji(pin)
                self.assertIsNotNone(self.periksa(pin=pin))
        for pin in ("123", "123456789", "1 2 3 4", "١٢٣٤",
                    "12 34", "1234\n", "", None, 1234):
            with self.subTest(pin=pin):
                self.assertIsNone(self.periksa(pin=pin))

    def test_hash_pbkdf2_verbatim_diterima(self):
        self.assertTrue(pilun_pin.periksa_hash("1234", self.hash))
        hasil = self.periksa()
        self.assertEqual(hasil, {
            "id": "Uji-1", "unit": "A", "peran": ["operator"],
            "email": "uji@example.test", "ok": True, "ket": "",
        })
        hasil["peran"].append("kasat")
        self.assertEqual(self.orang["peran"], ["operator"])
        self.assertEqual(
            (SRC / "pilun_pin.py").read_bytes(),
            (REPO / "app/pilun_pin.py").read_bytes(),
        )

    def test_pin_salah_ditolak(self):
        self.assertIsNone(self.periksa(pin="9999"))
        modul, jalur = drive_uji([self.orang])
        with patch.dict(sys.modules, {"drive_baca": modul}):
            hasil = auth_hp.login("Uji-1", "9999")
            self.assertEqual(hasil["kode"], "KREDENSIAL_DITOLAK")
            self.assertFalse(hasil["autentikasi"])
            self.assertFalse(hasil["akses"])
            self.assertEqual(jalur, ["config/personel.json"])

    def test_hash_rusak_ditolak(self):
        for tersimpan in ("", "rusak", "x$200000$00$00",
                        "pbkdf2_sha256$x$00$00",
                        "pbkdf2_sha256$200000$zz$00", None):
            with self.subTest(tersimpan=tersimpan):
                self.orang["pin_hash"] = tersimpan
                self.assertIsNone(self.periksa())

    def test_akun_hilang_ditolak(self):
        self.assertIsNone(auth.periksa([], "Uji-1", "1234"))
        self.assertIsNone(self.periksa(pid="tidak-ada"))

    def test_representasi_nonaktif_ditolak(self):
        for aktif in (False, 0, "false", " FALSE ", "0",
                    "tidak", " TIDAK ", "nonaktif", " NONAKTIF "):
            with self.subTest(aktif=aktif):
                self.orang["aktif"] = aktif
                self.assertIsNone(self.periksa())
        for aktif in (True, 1, "true", None):
            with self.subTest(aktif=aktif):
                self.orang["aktif"] = aktif
                self.assertIsNotNone(self.periksa())
        self.orang.pop("aktif")
        self.assertIsNotNone(self.periksa())

    def test_struktur_personel_tidak_sah_ditolak(self):
        cases = [
            None, {}, "RAHASIA", [None], [{}],
            [{"id": ""}], [{"id": 1}], [{"id": " "}],
            [self.orang, copy.deepcopy(self.orang)],
        ]
        for field, value in (
                ("unit", None), ("peran", "operator"),
                ("peran", [1]), ("email", []), ("pin_hash", {})):
                bad = dict(self.orang)
                bad[field] = value
                cases.append(bad)
        for data in cases:
            with self.subTest(data=data):
                with self.assertRaises(auth.GalatAuth) as cm:
                    auth.validasi_personel(data)
                self.assertEqual(cm.exception.kode, "PERSONEL_TIDAK_SAH")
                self.assertIsNone(auth_hp.login("Uji-1", "abc")["identitas"])

    def test_galat_drive_tidak_membocorkan_isi(self):
        for code, expected in (
                ("JARINGAN_TIDAK_TERSEDIA", "JARINGAN_TIDAK_TERSEDIA"),
                ("RAHASIA token", "DRIVE_GAGAL")):
                modul, jalur = drive_uji(exc=GalatDriveUji(code))
                with self.subTest(code=code), patch.dict(
                    sys.modules, {"drive_baca": modul}):
                    with self.assertRaises(auth.GalatAuth) as cm:
                        auth.baca_personel()
                        self.assertEqual(str(cm.exception), expected)
                        self.assertIsNone(cm.exception.__context__)
                        hasil = auth_hp.login("Uji-1", "1234")
                        self.assertEqual(hasil["kode"], expected)
                        self.assertNotIn("RAHASIA", repr(hasil))
                        self.assertFalse(hasil["autentikasi"])
                        self.assertFalse(hasil["akses"])
                        self.assertEqual(jalur, ["config/personel.json"] * 2)


if __name__ == "__main__":
    unittest.main()
