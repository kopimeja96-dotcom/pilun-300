"""Tes launcher & wizard — perilaku sesuai kode lama yang terbaca (putaran Astra 2):
- Login memakai sesi Google + personel.json, BUKAN config/saya.json.
  Wizard TIDAK menulis saya.json; hanya cari folder Drive -> tulis lokal.json
  -> periksa berkas wajib.
- Launcher punya pra-cek: folder Drive ketemu, berkas wajib ada di lokasi
  efektif, google_oauth.json ada di config aplikasi (pesan jelas bila belum).
"""
import http.server
import json
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import launcher  # noqa: E402
import wizard  # noqa: E402
from test_cari_drive import buat_folder_pilun  # noqa: E402


def buat_aplikasi(dasar: Path, dengan_oauth: bool = True) -> Path:
    aplikasi = dasar / "app"
    (aplikasi / "config").mkdir(parents=True)
    if dengan_oauth:
        (aplikasi / "config" / "google_oauth.json").write_text("{}", encoding="utf-8")
    return aplikasi


class TestPort(unittest.TestCase):
    def test_port_terpakai_terdeteksi(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        port = s.getsockname()[1]
        try:
            self.assertTrue(launcher.port_terpakai(port))
        finally:
            s.close()
        self.assertFalse(launcher.port_terpakai(port))


class TestTungguHttp(unittest.TestCase):
    def test_http_siap(self):
        server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            self.assertTrue(launcher.tunggu_http(f"http://127.0.0.1:{port}/", timeout=5))
        finally:
            server.shutdown()

    def test_http_tidak_pernah_siap(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        self.assertFalse(launcher.tunggu_http(f"http://127.0.0.1:{port}/", timeout=1))


class TestPraCek(unittest.TestCase):
    def test_pra_cek_ok_menulis_lokal(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            aplikasi = buat_aplikasi(dasar)
            pilun = buat_folder_pilun(dasar)
            kode, pesan, folder = launcher.pra_cek(aplikasi, kandidat=[pilun])
            self.assertEqual(kode, 0, pesan)
            self.assertEqual(folder, pilun)
            lokal = json.loads((aplikasi / "config" / "lokal.json").read_text(encoding="utf-8"))
            self.assertEqual(lokal["config_dir"], str(pilun / "config"))

    def test_pra_cek_tanpa_oauth_kode_7(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            aplikasi = buat_aplikasi(dasar, dengan_oauth=False)
            pilun = buat_folder_pilun(dasar)
            kode, pesan, _ = launcher.pra_cek(aplikasi, kandidat=[pilun])
            self.assertEqual(kode, 7)
            self.assertIn("google_oauth.json", pesan)

    def test_pra_cek_folder_tidak_ketemu_kode_5(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            aplikasi = buat_aplikasi(dasar)
            kode, pesan, folder = launcher.pra_cek(aplikasi, kandidat=[dasar / "kosong"])
            self.assertEqual(kode, 5)
            self.assertIsNone(folder)


class TestWizard(unittest.TestCase):
    def test_wizard_tanpa_input_bila_kandidat_ketemu_dan_tanpa_saya(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            aplikasi = dasar / "app"
            (aplikasi / "config").mkdir(parents=True)
            pilun = buat_folder_pilun(dasar)

            def dilarang(prompt=""):
                raise AssertionError("input tidak boleh diminta")

            kode = wizard.jalankan(aplikasi, kandidat=[pilun], pilih_rahasia=False,
                                   input_fn=dilarang, out=lambda *a: None)
            self.assertEqual(kode, 0)
            lokal = json.loads((aplikasi / "config" / "lokal.json").read_text(encoding="utf-8"))
            self.assertEqual(lokal["perkara_dir"], str(pilun / "perkara"))
            self.assertFalse((aplikasi / "config" / "saya.json").exists())
            self.assertTrue((aplikasi / "lokal" / "tmp").is_dir())

    def test_wizard_jalur_manual(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            aplikasi = dasar / "app"
            (aplikasi / "config").mkdir(parents=True)
            pilun = buat_folder_pilun(dasar)
            jawaban = iter([str(pilun)])
            kode = wizard.jalankan(aplikasi, kandidat=[], pilih_rahasia=False,
                                   input_fn=lambda prompt="": next(jawaban),
                                   out=lambda *a: None)
            self.assertEqual(kode, 0)
            self.assertTrue((aplikasi / "config" / "lokal.json").exists())
            self.assertFalse((aplikasi / "config" / "saya.json").exists())

    def test_wizard_menyerah_bila_manual_kosong(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            aplikasi = dasar / "app"
            (aplikasi / "config").mkdir(parents=True)
            kode = wizard.jalankan(aplikasi, kandidat=[], pilih_rahasia=False,
                                   input_fn=lambda prompt="": "",
                                   out=lambda *a: None)
            self.assertEqual(kode, 2)
            self.assertFalse((aplikasi / "config" / "lokal.json").exists())

    def test_wizard_pilih_oauth_dan_lewati_sheets(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            aplikasi = dasar / "app"
            (aplikasi / "config").mkdir(parents=True)
            pilun = buat_folder_pilun(dasar)
            sumber_oauth = dasar / "oauthku.json"
            sumber_oauth.write_text(json.dumps({"installed": {
                "client_id": "id-uji", "client_secret": "rahasia-uji",
                "redirect_uris": ["http://localhost"]}}), encoding="utf-8")
            jawaban = iter([str(sumber_oauth), ""])
            pesan = []
            kode = wizard.jalankan(aplikasi, kandidat=[pilun], pilih_rahasia=True,
                                   input_fn=lambda prompt="": next(jawaban),
                                   out=lambda *a: pesan.append(" ".join(str(x) for x in a)))
            self.assertEqual(kode, 0)
            tersalin = aplikasi / "config" / "google_oauth.json"
            self.assertTrue(tersalin.exists())
            self.assertFalse((aplikasi / "config" / "google_sheets_kunci.json").exists())
            gabung = "\n".join(pesan)
            self.assertIn("SELRA", gabung)
            self.assertNotIn("rahasia-uji", gabung)  # isi rahasia tidak pernah dicatat

    def test_salin_oauth_menolak_bentuk_salah(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            aplikasi = dasar / "app"
            (aplikasi / "config").mkdir(parents=True)
            salah = dasar / "salah.json"
            salah.write_text('{"halo": "dunia"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                wizard.salin_oauth(aplikasi, salah)
            self.assertFalse((aplikasi / "config" / "google_oauth.json").exists())

    def test_salin_kunci_sheets_valid(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            aplikasi = dasar / "app"
            (aplikasi / "config").mkdir(parents=True)
            sumber = dasar / "kunci.json"
            sumber.write_text(json.dumps({"type": "service_account",
                                          "private_key_id": "x",
                                          "client_email": "a@b.iam.gserviceaccount.com"}),
                              encoding="utf-8")
            wizard.salin_kunci_sheets(aplikasi, sumber)
            self.assertTrue((aplikasi / "config" / "google_sheets_kunci.json").exists())


class TestBarisLewat(unittest.TestCase):
    def test_baris_lewat_dari_log(self):
        with tempfile.TemporaryDirectory() as t:
            log = Path(t) / "launcher.log"
            log.write_text("mulai\n[LEWAT] berkas A dilewati\ntengah\n[LEWAT] indeks B\nselesai\n",
                           encoding="utf-8")
            hasil = launcher.baris_lewat(log)
            self.assertEqual(len(hasil), 2)
            self.assertIn("berkas A", hasil[0])

    def test_url_siap_adalah_login(self):
        self.assertTrue(launcher.URL_SIAP.endswith("/login"))


if __name__ == "__main__":
    unittest.main()
