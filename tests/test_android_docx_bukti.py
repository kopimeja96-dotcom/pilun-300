import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parents[1]
PYDIR = ROOT / "android/app/src/main/python"
sys.path.insert(0, str(PYDIR))


class TestBuktiDocx(unittest.TestCase):
    def test_membuat_docx_dengan_judul_dan_penanda(self):
        from pilun_android_docx import buat_bukti

        penanda = "PILUN–uji & bukti <03>"
        with tempfile.TemporaryDirectory() as tmp:
            tujuan = Path(tmp) / "bukti.docx"
            hasil = buat_bukti(tujuan, penanda)
            self.assertEqual(Path(hasil), tujuan)
            dokumen = Document(tujuan)
            self.assertEqual(
                [p.text for p in dokumen.paragraphs],
                ["Bukti DOCX PILUN", penanda],
            )

    def test_penanda_kosong_ditolak(self):
        from pilun_android_docx import buat_bukti

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                buat_bukti(Path(tmp) / "bukti.docx", "  ")


if __name__ == "__main__":
    unittest.main()
