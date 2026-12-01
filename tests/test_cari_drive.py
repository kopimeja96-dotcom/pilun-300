"""Tes untuk modul baru cari_drive (ditulis SEBELUM modulnya ada — TDD)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import cari_drive  # noqa: E402


def buat_folder_pilun(dasar: Path) -> Path:
    """Buat struktur folder PILUN yang valid menurut bukti kode lama."""
    pilun = dasar / "PILUN"
    (pilun / "perkara").mkdir(parents=True)
    (pilun / "config").mkdir(parents=True)
    (pilun / "templates").mkdir(parents=True)
    (pilun / "config" / "dokumen.json").write_text("{}", encoding="utf-8")
    (pilun / "config" / "kerangka_perkara.json").write_text("{}", encoding="utf-8")
    return pilun


class TestValidasi(unittest.TestCase):
    def test_folder_valid(self):
        with tempfile.TemporaryDirectory() as t:
            pilun = buat_folder_pilun(Path(t))
            self.assertTrue(cari_drive.validasi_folder_pilun(pilun))

    def test_folder_tanpa_config_wajib_tidak_valid(self):
        with tempfile.TemporaryDirectory() as t:
            pilun = buat_folder_pilun(Path(t))
            (pilun / "config" / "dokumen.json").unlink()
            self.assertFalse(cari_drive.validasi_folder_pilun(pilun))

    def test_folder_tanpa_templates_tidak_valid(self):
        with tempfile.TemporaryDirectory() as t:
            pilun = buat_folder_pilun(Path(t))
            (pilun / "templates").rmdir()
            self.assertFalse(cari_drive.validasi_folder_pilun(pilun))

    def test_folder_tidak_ada_tidak_valid(self):
        self.assertFalse(cari_drive.validasi_folder_pilun(Path("/tidak/ada/sama/sekali")))


class TestTurunkanPath(unittest.TestCase):
    def test_tiga_kunci_persis(self):
        with tempfile.TemporaryDirectory() as t:
            pilun = buat_folder_pilun(Path(t))
            hasil = cari_drive.turunkan_path(pilun)
            self.assertEqual(set(hasil.keys()), {"perkara_dir", "config_dir", "templates_dir"})
            self.assertEqual(hasil["perkara_dir"], str(pilun / "perkara"))
            self.assertEqual(hasil["config_dir"], str(pilun / "config"))
            self.assertEqual(hasil["templates_dir"], str(pilun / "templates"))


class TestTulisBacaLokal(unittest.TestCase):
    def test_roundtrip_format_lama(self):
        with tempfile.TemporaryDirectory() as t:
            pilun = buat_folder_pilun(Path(t))
            tujuan = Path(t) / "lokal.json"
            cari_drive.tulis_lokal_json(tujuan, pilun)
            mentah = json.loads(tujuan.read_text(encoding="utf-8"))
            self.assertEqual(set(mentah.keys()), {"perkara_dir", "config_dir", "templates_dir"})
            baca = cari_drive.baca_lokal_json(tujuan)
            self.assertEqual(baca, mentah)

    def test_baca_berkas_hilang_mengembalikan_kosong(self):
        self.assertEqual(cari_drive.baca_lokal_json(Path("/tidak/ada/lokal.json")), {})

    def test_tulis_atomik_tidak_meninggalkan_tmp(self):
        with tempfile.TemporaryDirectory() as t:
            pilun = buat_folder_pilun(Path(t))
            tujuan = Path(t) / "lokal.json"
            cari_drive.tulis_lokal_json(tujuan, pilun)
            sisa = [p.name for p in Path(t).glob("*.tmp*")]
            self.assertEqual(sisa, [])
            self.assertTrue(tujuan.exists())


class TestCariFolder(unittest.TestCase):
    def test_lokal_tersimpan_menang_atas_kandidat(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            pilun_a = buat_folder_pilun(dasar / "a")
            pilun_b = buat_folder_pilun(dasar / "b")
            lokal = dasar / "lokal.json"
            cari_drive.tulis_lokal_json(lokal, pilun_a)
            hasil = cari_drive.cari_folder_pilun(lokal_path=lokal, kandidat=[pilun_b])
            self.assertEqual(hasil, pilun_a)

    def test_kandidat_valid_pertama_dipakai(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            tidak_valid = dasar / "kosong"
            tidak_valid.mkdir()
            pilun = buat_folder_pilun(dasar)
            hasil = cari_drive.cari_folder_pilun(lokal_path=None, kandidat=[tidak_valid, pilun])
            self.assertEqual(hasil, pilun)

    def test_tidak_ketemu_mengembalikan_none(self):
        with tempfile.TemporaryDirectory() as t:
            hasil = cari_drive.cari_folder_pilun(lokal_path=None, kandidat=[Path(t) / "x"])
            self.assertIsNone(hasil)

    def test_lokal_tersimpan_rusak_dilewati(self):
        with tempfile.TemporaryDirectory() as t:
            dasar = Path(t)
            lokal = dasar / "lokal.json"
            lokal.write_text('{"perkara_dir": "/hilang/perkara", "config_dir": "/hilang/config",'
                             ' "templates_dir": "/hilang/templates"}', encoding="utf-8")
            pilun = buat_folder_pilun(dasar)
            hasil = cari_drive.cari_folder_pilun(lokal_path=lokal, kandidat=[pilun])
            self.assertEqual(hasil, pilun)


if __name__ == "__main__":
    unittest.main()
