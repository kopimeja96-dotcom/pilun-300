"""Tes modul pembaruan (update langsung dari dalam aplikasi, v0.6.0-uji).
Ditulis SEBELUM modulnya ada (TDD). Tanpa jaringan: semua pengambil,
pengunduh, peluncur pembantu, dan pintu keluar disuntik palsu."""
import hashlib
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import pembaruan as PB  # noqa: E402

AWAL = "https://github.com/kopimeja96-dotcom/pilun-300/releases/download/v0.6.0-uji/"


def rilis_palsu(tag="v0.6.0-uji", aset=True, draf=False):
    r = {"tag_name": tag, "draft": draf,
         "html_url": "https://github.com/kopimeja96-dotcom/pilun-300/releases/tag/" + tag,
         "assets": []}
    if aset:
        nama = "Setup_PILUN300-%s.exe" % tag
        r["assets"] = [
            {"name": nama, "browser_download_url": AWAL + nama},
            {"name": nama + ".sha256", "browser_download_url": AWAL + nama + ".sha256"},
            {"name": "sumber.zip", "browser_download_url": AWAL + "sumber.zip"},
        ]
    return r


class TestCariAset(unittest.TestCase):
    def test_aset_ketemu(self):
        info = PB.cari_aset(rilis_palsu())
        self.assertEqual(info["tag"], "v0.6.0-uji")
        self.assertEqual(info["versi"], "0.6.0-uji")
        self.assertEqual(info["nama_exe"], "Setup_PILUN300-v0.6.0-uji.exe")
        self.assertTrue(info["url_exe"].endswith("/Setup_PILUN300-v0.6.0-uji.exe"))
        self.assertTrue(info["url_sha"].endswith(".exe.sha256"))

    def test_tanpa_sha_ditolak(self):
        r = rilis_palsu()
        r["assets"] = [a for a in r["assets"] if not a["name"].endswith(".sha256")]
        self.assertIsNone(PB.cari_aset(r))

    def test_url_luar_repo_ditolak(self):
        r = rilis_palsu()
        for a in r["assets"]:
            a["browser_download_url"] = "https://contoh.jahat/" + a["name"]
        self.assertIsNone(PB.cari_aset(r))

    def test_nama_tidak_cocok_tag_ditolak(self):
        r = rilis_palsu()
        r["assets"][0]["name"] = "Setup_PILUN300-v9.9.9-uji.exe"
        self.assertIsNone(PB.cari_aset(r))


class TestRilisPembaruan(unittest.TestCase):
    def test_rilis_lebih_baru(self):
        info = PB.rilis_pembaruan(lambda url: [rilis_palsu()])
        self.assertIsNotNone(info)
        self.assertEqual(info["versi"], "0.6.0-uji")

    def test_versi_sama_tidak_ada(self):
        self.assertIsNone(PB.rilis_pembaruan(lambda url: [rilis_palsu("v0.5.0-uji")]))

    def test_draf_dilewati(self):
        daftar = [rilis_palsu(draf=True), rilis_palsu("v0.5.0-uji")]
        self.assertIsNone(PB.rilis_pembaruan(lambda url: daftar))

    def test_gagal_jaringan_aman(self):
        def ambil(url):
            raise OSError("offline")
        self.assertIsNone(PB.rilis_pembaruan(ambil))


class TestHash(unittest.TestCase):
    def test_uraikan_teks_sha(self):
        h = "a" * 64
        self.assertEqual(PB.hash_diharapkan(h + "  Setup.exe\n"), h)
        self.assertIsNone(PB.hash_diharapkan("bukan hash"))
        self.assertIsNone(PB.hash_diharapkan(""))

    def test_cocok_dan_tidak(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.bin"
            p.write_bytes(b"isi uji")
            h = hashlib.sha256(b"isi uji").hexdigest()
            self.assertTrue(PB.cocok(p, h + "  x.bin"))
            self.assertFalse(PB.cocok(p, "b" * 64 + "  x.bin"))


class TestMesin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "upd"
        self.rekam = {"luncur": [], "keluar": 0}
        isi = b"EXE-PALSU-123"
        h = hashlib.sha256(isi).hexdigest()

        def unduh(url, tujuan, lapor=None):
            if getattr(self, "_unduh_gagal", False):
                raise OSError("putus di tengah")
            Path(tujuan).write_bytes(isi)
            if lapor:
                lapor(5, 13)
                lapor(13, 13)

        def luncurkan(scrip):
            self.rekam["luncur"].append(Path(scrip))
            return 4242

        def keluar():
            self.rekam["keluar"] += 1

        self.pb = PB.Pembaruan(
            ambil=lambda url: [rilis_palsu()],
            ambil_teks=lambda url: (h if not getattr(self, "_sha_salah", False)
                                    else "c" * 64) + "  Setup_PILUN300-v0.6.0-uji.exe",
            unduh=unduh, luncurkan=luncurkan, keluar=keluar, folder=self.folder)

    def tearDown(self):
        self.tmp.cleanup()

    def tunggu_akhir(self, pb=None, batas=5.0):
        pb = pb or self.pb
        akhir = time.time() + batas
        while time.time() < akhir:
            if pb.potret()["keadaan"] in ("selesai", "gagal"):
                return pb.potret()
            time.sleep(0.02)
        self.fail("mesin tidak mencapai keadaan akhir: %s" % pb.potret())

    def test_alur_penuh_selesai(self):
        self.assertTrue(self.pb.mulai())
        h = self.tunggu_akhir()
        self.assertEqual(h["keadaan"], "selesai")
        self.assertEqual(h["persen"], 100)
        self.assertEqual(h["versi"], "0.6.0-uji")
        self.assertEqual(len(self.rekam["luncur"]), 1)
        self.assertEqual(self.rekam["keluar"], 1)
        # berkas pembantu tertulis dan menyebut setup + port + pintasan
        isi_scrip = self.rekam["luncur"][0].read_text(encoding="utf-8")
        self.assertIn("Setup_PILUN300-v0.6.0-uji.exe", isi_scrip)
        self.assertIn("5000", isi_scrip)
        self.assertIn("PILUN 300.lnk", isi_scrip)
        compile(isi_scrip, "pembantu", "exec")  # sintaks sah

    def test_hash_salah_gagal_dan_berkas_dihapus(self):
        self._sha_salah = True
        self.assertTrue(self.pb.mulai())
        h = self.tunggu_akhir()
        self.assertEqual(h["keadaan"], "gagal")
        self.assertIn("SHA256", h["pesan"])
        self.assertFalse((self.folder / "Setup_PILUN300-v0.6.0-uji.exe").exists())
        self.assertEqual(self.rekam["luncur"], [])
        self.assertEqual(self.rekam["keluar"], 0)

    def test_unduh_putus_gagal(self):
        self._unduh_gagal = True
        self.assertTrue(self.pb.mulai())
        h = self.tunggu_akhir()
        self.assertEqual(h["keadaan"], "gagal")
        self.assertEqual(self.rekam["luncur"], [])

    def test_aset_tidak_ada_gagal_dengan_pesan_manual(self):
        self.pb.ambil = lambda url: [rilis_palsu(aset=False)]
        self.assertTrue(self.pb.mulai())
        h = self.tunggu_akhir()
        self.assertEqual(h["keadaan"], "gagal")
        self.assertIn("manual", h["pesan"])

    def test_mulai_ganda_ditolak_selama_jalan(self):
        gerbang = threading.Event()

        def unduh_lambat(url, tujuan, lapor=None):
            gerbang.wait(5)
            Path(tujuan).write_bytes(b"EXE-PALSU-123")
        self.pb.unduh = unduh_lambat
        self.assertTrue(self.pb.mulai())
        self.assertFalse(self.pb.mulai())
        gerbang.set()
        self.tunggu_akhir()


class TestScripPembantu(unittest.TestCase):
    def test_isi_scrip(self):
        t = PB.SKRIP_PEMBANTU
        self.assertIn("5000", t)                 # menunggu port aplikasi bebas
        self.assertIn("connect_ex", t)
        self.assertIn("subprocess.run([SETUP]", t)  # menjalankan pemasang
        self.assertIn("PILUN 300.lnk", t)        # membuka pintasan lagi
        self.assertIn("os.startfile", t)


if __name__ == "__main__":
    unittest.main()
