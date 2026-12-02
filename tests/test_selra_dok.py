"""Tes untuk modul baru pilun_selra_dok (ditulis SEBELUM modulnya ada — TDD)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import pilun_selra_dok as S  # noqa: E402


def perkara(status="lidik"):
    return {"perkara": {"jenis_pidana": "penipuan", "pasal": "Pasal 378 KUHP"},
            "pelapor": {"pelapor_nama": "BUDI"}, "terlapor": {"terlapor_nama": "ANDI"},
            "nomor": {"lp": "123"}, "tanggal": {"lp": "2026-11-02", "gelar": "2026-11-12"},
            "kelola": {"unit": "Unit 2", "status": status, "penyidik_utama": "kanit2", "anggota": []}}


class TestAlasan(unittest.TestCase):
    def test_sepuluh_opsi_berurutan(self):
        self.assertEqual([a["kode"] for a in S.ALASAN], list(range(1, 11)))

    def test_teks_alasan_sesuai_keputusan(self):
        teks = {a["kode"]: a["teks"] for a in S.ALASAN}
        self.assertEqual(teks[1], "bukan merupakan tindak pidana")
        self.assertEqual(teks[2], "tidak terdapat cukup alat bukti")
        self.assertTrue(teks[3].startswith("terdapat putusan pengadilan"))
        self.assertEqual(teks[4], "kedaluarsa")
        self.assertEqual(teks[5], "ditariknya pengaduan pada tindak pidana aduan")
        self.assertTrue("keadilan restoratif" in teks[6])
        self.assertEqual(teks[7], "tersangka meninggal dunia")
        self.assertEqual(teks[8], "dihentikan demi hukum")
        self.assertTrue(teks[9].lower().startswith("lain-lain"))

    def test_frasa_naik_lp(self):
        f = S.frasa_naik("Berdasarkan hasil gelar perkara tanggal 12 November 2026")
        self.assertTrue(f.startswith("Berdasarkan hasil gelar perkara tanggal 12 November 2026 disimpulkan bahwa"))
        self.assertIn("ditingkatkan dari tahap penyelidikan ke tahap penyidikan", f)
        self.assertTrue(f.rstrip().endswith("dibuatkan Laporan Polisi."))

    def test_status_hasil(self):
        self.assertEqual(S.status_hasil(1, "lidik"), "henti_lidik")
        self.assertEqual(S.status_hasil(2, "sidik"), "sp3")
        self.assertEqual(S.status_hasil(6, "lidik"), "rj")
        self.assertEqual(S.status_hasil(6, "sidik"), "rj")
        self.assertEqual(S.status_hasil(9, "sidik"), "sp3")
        self.assertEqual(S.status_hasil(10, "lidik"), "naik LP")
        self.assertEqual(S.status_hasil(10, "sidik"), "naik LP")

    def test_pasangan_otomatis_sesuai_tahap(self):
        self.assertEqual(S.pasangan("lidik"), ("sp_henti_lidik", "tap_henti_lidik"))
        self.assertEqual(S.pasangan("sidik"), ("sp_henti_sidik", "tap_henti_sidik"))
        self.assertEqual(S.template_pasangan("lidik"), ("SP HENTI LIDIK.docx", "S. TAP HENTI LIDIK.docx"))
        self.assertEqual(S.template_pasangan("sidik"), ("SP HENTI SIDIK.docx", "S. TAP HENTI SIDIK.docx"))

    def test_tahap_dari_status(self):
        self.assertEqual(S.tahap_dari(perkara("lidik")), "lidik")
        self.assertEqual(S.tahap_dari(perkara("masuk")), "lidik")
        self.assertEqual(S.tahap_dari(perkara("sidik")), "sidik")
        self.assertEqual(S.tahap_dari(perkara("tersangka")), "sidik")
        self.assertEqual(S.tahap_dari(perkara("tahap2")), "sidik")


class TestNomorSeri(unittest.TestCase):
    def test_seri_lama_lidik(self):
        self.assertEqual(S.nomor_sp("lidik", "12", "XI", "2026"), "SPPP/Henti.Lidik/12/XI/2026/Reskrim")
        self.assertEqual(S.nomor_tap("lidik", "12", "XI", "2026"), "S.Tap/Henti.Lidik/12.A/XI/2026/Reskrim")

    def test_seri_lama_sidik(self):
        self.assertEqual(S.nomor_sp("sidik", "7", "IX", "2026"), "SP. Henti.Sidik/7/IX/2026/Reskrim")
        self.assertEqual(S.nomor_tap("sidik", "7", "IX", "2026"), "S.Tap/Henti.Sidik/7/IX/2026/Reskrim")


class TestStatusOtomatis(unittest.TestCase):
    def test_terapkan_mengubah_status_dan_mencatat_asal(self):
        P = perkara("lidik")
        rec = S.terapkan(P, 2, "kanit2", "2026-12-02 10:00")
        self.assertEqual(P["kelola"]["status"], "henti_lidik")
        self.assertEqual(rec["status_sebelum"], "lidik")
        self.assertEqual(rec["status_sesudah"], "henti_lidik")
        self.assertTrue(P["selra"]["aktif"])

    def test_batalkan_mengembalikan_status(self):
        P = perkara("sidik")
        S.terapkan(P, 6, "kanit2", "2026-12-02 10:00")
        self.assertEqual(P["kelola"]["status"], "rj")
        S.batalkan(P, "kanit2", "2026-12-02 11:00")
        self.assertEqual(P["kelola"]["status"], "sidik")
        self.assertFalse(P["selra"]["aktif"])

    def test_batalkan_tanpa_catatan_ditolak(self):
        with self.assertRaises(S.Tolak):
            S.batalkan(perkara(), "x", "2026-12-02 11:00")

    def test_wajib_dokumen_perkara_aplikasi(self):
        self.assertTrue(S.wajib_dokumen(perkara()))
        P = perkara()
        P["arsip"] = True
        self.assertFalse(S.wajib_dokumen(P))


class TestIsianDanRender(unittest.TestCase):
    def test_siapkan_isian_mengisi_nomor_tanggal_alasan(self):
        P = perkara("lidik")
        tahap = S.siapkan_isian(P, 4, {"no_sp": "12", "no_tap": "12", "tanggal": "2026-11-20"})
        self.assertEqual(tahap, "lidik")
        self.assertEqual(P["nomor"]["sp_henti_lidik"], "12")
        self.assertEqual(P["nomor"]["tap_henti_lidik"], "12")
        self.assertEqual(P["tanggal"]["sp_henti_lidik"], "2026-11-20")
        self.assertEqual(P["perkara"]["alasan_penghentian"], "kedaluarsa")

    def test_render_pasangan_lidik(self):
        try:
            import docxtpl  # noqa: F401
        except ImportError:
            self.skipTest("docxtpl tidak tersedia")
        import tempfile
        personel = [
            {"id": "kasat", "nama": "KASAT CONTOH", "pangkat": "AKP", "nrp": "111", "jabatan": "Kasat Reskrim", "unit": "Unit 2"},
            {"id": "kanit2", "nama": "KANIT CONTOH", "pangkat": "IPDA", "nrp": "222", "jabatan": "Kanit II", "unit": "Unit 2"},
            {"id": "irfan", "nama": "IRFAN", "pangkat": "BRIGPOL", "nrp": "333", "jabatan": "Penyidik Pembantu", "unit": "Unit 2", "peran": ["pembantu"]},
            {"id": "anggota2", "nama": "ANGGOTA DUA", "pangkat": "BRIPKA", "nrp": "444", "jabatan": "Penyidik Pembantu", "unit": "Unit 2", "peran": ["pembantu"]},
        ]
        P = perkara("lidik")
        P["tim"] = {"kasat": "kasat", "penyidik": "kanit2", "pembantu1": "irfan", "pembantu2": "anggota2"}
        tpl_dir = Path(__file__).resolve().parent.parent / "app" / "templates"
        with tempfile.TemporaryDirectory() as t:
            hasil = S.buat_dokumen(P, Path(t), 2, {"no_sp": "12", "no_tap": "12", "tanggal": "2026-11-20"},
                                   tpl_dir, personel)
            self.assertEqual(len(hasil["berkas"]), 2)
            for f in hasil["berkas"]:
                self.assertTrue(Path(f).exists())
            from docx import Document
            teks = "\n".join(p.text for p in Document(str(hasil["berkas"][0])).paragraphs)
            teks += "\n".join(c.text for tb in Document(str(hasil["berkas"][0])).tables for r in tb.rows for c in r.cells)
            self.assertIn("SPPP/Henti.Lidik/12/XI/2026/Reskrim", teks)
            self.assertNotIn("{{", teks)

    def test_opsi_naik_tanpa_dokumen_tapi_tercatat(self):
        P = perkara("lidik")
        import tempfile
        from pathlib import Path as _P
        with tempfile.TemporaryDirectory() as t:
            hasil = S.buat_dokumen(P, _P(t), 10, {"konteks_gelar": "Berdasarkan hasil gelar perkara tanggal 12 November 2026"},
                                   _P("."), [])
            self.assertEqual(hasil["berkas"], [])
            self.assertIn("dibuatkan Laporan Polisi.", hasil["kesimpulan"])


if __name__ == "__main__":
    unittest.main()
