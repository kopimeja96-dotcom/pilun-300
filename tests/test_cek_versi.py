"""Tes untuk modul baru cek_versi (ditulis SEBELUM modulnya ada — TDD).
Tidak ada panggilan jaringan: pengambil data selalu disuntik palsu."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import cek_versi as V  # noqa: E402


class TestKonstanta(unittest.TestCase):
    def test_versi_tertanam(self):
        self.assertEqual(V.VERSI, "0.4.0-uji")

    def test_url_rilis(self):
        self.assertEqual(V.URL_RILIS, "https://github.com/kopimeja96-dotcom/pilun-300/releases")


class TestBandingkan(unittest.TestCase):
    def test_sama_dengan_awalan_v(self):
        self.assertFalse(V.lebih_baru("0.3.0-uji", "v0.3.0-uji"))

    def test_lebih_baru(self):
        self.assertTrue(V.lebih_baru("0.3.0-uji", "v0.4.0"))
        self.assertTrue(V.lebih_baru("0.3.0-uji", "v0.3.1-uji"))
        self.assertTrue(V.lebih_baru("0.3.0-uji", "v1.0.0-uji"))

    def test_lebih_lama(self):
        self.assertFalse(V.lebih_baru("0.3.0-uji", "v0.2.0"))
        self.assertFalse(V.lebih_baru("0.3.0-uji", "v0.2.9-uji"))

    def test_rilis_penuh_di_atas_uji(self):
        self.assertTrue(V.lebih_baru("0.3.0-uji", "v0.3.0"))

    def test_tag_rusak_dianggap_tidak_baru(self):
        self.assertFalse(V.lebih_baru("0.3.0-uji", "bukan-versi"))
        self.assertFalse(V.lebih_baru("0.3.0-uji", ""))


class TestPeriksa(unittest.TestCase):
    def test_ada_baru_dari_suntikan(self):
        # Tag suntikan harus di atas VERSI berjalan (0.4.0-uji sejak tahap 4).
        def ambil(url):
            return [{"tag_name": "v0.5.0-uji", "draft": False,
                     "html_url": "https://github.com/kopimeja96-dotcom/pilun-300/releases/tag/v0.5.0-uji"}]
        h = V.periksa(ambil)
        self.assertTrue(h["ada_baru"])
        self.assertEqual(h["versi_baru"], "0.5.0-uji")
        self.assertTrue(h["url"].endswith("/releases/tag/v0.5.0-uji"))

    def test_tidak_baru_bila_sama(self):
        def ambil(url):
            return [{"tag_name": "v0.4.0-uji", "draft": False, "html_url": "x"}]
        self.assertFalse(V.periksa(ambil)["ada_baru"])

    def test_draf_dilewati(self):
        def ambil(url):
            return [{"tag_name": "v9.9.9", "draft": True, "html_url": "x"},
                    {"tag_name": "v0.4.0-uji", "draft": False, "html_url": "y"}]
        self.assertFalse(V.periksa(ambil)["ada_baru"])

    def test_gagal_jaringan_tidak_meledak(self):
        def ambil(url):
            raise OSError("offline")
        h = V.periksa(ambil)
        self.assertFalse(h["ada_baru"])
        self.assertIsNone(h["versi_baru"])

    def test_daftar_kosong_aman(self):
        self.assertFalse(V.periksa(lambda url: [])["ada_baru"])


if __name__ == "__main__":
    unittest.main()
