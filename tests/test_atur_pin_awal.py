"""Tes perkakas bootstrap PIN pertama (app/atur_pin_awal.py, v0.4.0-uji).

Aturan: PIN pertama hanya untuk akun ber-peran pengelola dan hanya bila
akun itu BELUM punya PIN. Akun yang sudah ber-PIN ditolak — reset adalah
ranah pengelola lewat UI aplikasi. Ditulis sebelum modulnya ada (TDD).
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import atur_pin_awal  # noqa: E402
import pilun_pin  # noqa: E402


def daftar_contoh():
    return [
        {"id": "boss", "nama": "Boss", "peran": ["pengelola"],
         "email": "boss@contoh.id", "aktif": True},
        {"id": "staf", "nama": "Staf", "peran": ["kanit"],
         "email": "staf@contoh.id", "aktif": True},
    ]


class TestTetapkanPinPertama(unittest.TestCase):
    def test_pengelola_tanpa_pin_berhasil(self):
        d = daftar_contoh()
        org = atur_pin_awal.tetapkan_pin_pertama(d, "boss", "123456")
        self.assertTrue(pilun_pin.verifikasi_pin(d, "boss", "123456"))
        self.assertIs(org, d[0])

    def test_sudah_punya_pin_ditolak(self):
        d = daftar_contoh()
        pilun_pin.tetapkan_pin(d, "boss", "111111")
        with self.assertRaises(ValueError):
            atur_pin_awal.tetapkan_pin_pertama(d, "boss", "222222")
        self.assertTrue(pilun_pin.verifikasi_pin(d, "boss", "111111"))

    def test_bukan_pengelola_ditolak(self):
        with self.assertRaises(ValueError):
            atur_pin_awal.tetapkan_pin_pertama(daftar_contoh(), "staf", "123456")

    def test_id_tidak_ada_ditolak(self):
        with self.assertRaises(ValueError):
            atur_pin_awal.tetapkan_pin_pertama(daftar_contoh(), "hantu", "123456")

    def test_pin_tidak_sah_ditolak(self):
        with self.assertRaises(ValueError):
            atur_pin_awal.tetapkan_pin_pertama(daftar_contoh(), "boss", "abc")


class TestPembantu(unittest.TestCase):
    def test_perlu_bootstrap(self):
        self.assertTrue(atur_pin_awal.perlu_bootstrap(daftar_contoh()))
        d = daftar_contoh()
        pilun_pin.tetapkan_pin(d, "staf", "123456")
        self.assertFalse(atur_pin_awal.perlu_bootstrap(d))

    def test_calon_pengelola(self):
        calon = atur_pin_awal.calon_pengelola(daftar_contoh())
        self.assertEqual([x["id"] for x in calon], ["boss"])


class TestSimpanDanMain(unittest.TestCase):
    def _berkas(self, dasar, daftar):
        f = Path(dasar) / "personel.json"
        f.write_text(json.dumps(daftar, ensure_ascii=False), encoding="utf-8")
        return f

    def test_simpan_roundtrip_dengan_cadangan(self):
        with tempfile.TemporaryDirectory() as t:
            f = self._berkas(t, daftar_contoh())
            d = daftar_contoh()
            pilun_pin.tetapkan_pin(d, "boss", "123456")
            bak = atur_pin_awal.simpan(f, d)
            self.assertTrue(bak.startswith("personel.json.bak_"))
            self.assertTrue((Path(t) / bak).exists())
            baca = json.loads(f.read_text(encoding="utf-8"))
            self.assertTrue(pilun_pin.verifikasi_pin(baca, "boss", "123456"))

    def test_main_jalan_penuh(self):
        with tempfile.TemporaryDirectory() as t:
            f = self._berkas(t, daftar_contoh())
            jawaban = iter(["boss"])
            pin = iter(["135790", "135790"])
            kode = atur_pin_awal.main(path=f,
                                      input_fn=lambda prompt="": next(jawaban),
                                      pin_fn=lambda prompt="": next(pin),
                                      out=lambda *a: None)
            self.assertEqual(kode, 0)
            baca = json.loads(f.read_text(encoding="utf-8"))
            self.assertTrue(pilun_pin.verifikasi_pin(baca, "boss", "135790"))

    def test_main_pin_beda_ditolak(self):
        with tempfile.TemporaryDirectory() as t:
            f = self._berkas(t, daftar_contoh())
            pin = iter(["135790", "999999"])
            kode = atur_pin_awal.main(path=f,
                                      input_fn=lambda prompt="": "boss",
                                      pin_fn=lambda prompt="": next(pin),
                                      out=lambda *a: None)
            self.assertEqual(kode, 1)
            baca = json.loads(f.read_text(encoding="utf-8"))
            self.assertFalse(any(x.get("pin_hash") for x in baca))

    def test_main_akun_sudah_berpin_ditolak(self):
        with tempfile.TemporaryDirectory() as t:
            d = daftar_contoh()
            pilun_pin.tetapkan_pin(d, "boss", "111111")
            f = self._berkas(t, d)
            pin = iter(["222222", "222222"])
            kode = atur_pin_awal.main(path=f,
                                      input_fn=lambda prompt="": "boss",
                                      pin_fn=lambda prompt="": next(pin),
                                      out=lambda *a: None)
            self.assertEqual(kode, 1)
            baca = json.loads(f.read_text(encoding="utf-8"))
            self.assertTrue(pilun_pin.verifikasi_pin(baca, "boss", "111111"))


if __name__ == "__main__":
    unittest.main()
