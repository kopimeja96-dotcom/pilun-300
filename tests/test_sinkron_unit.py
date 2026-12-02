"""Tes kepatuhan per unit untuk jalur tulis-balik SELRA (v0.3.0-uji).

Kait tulis-balik dokumen SELRA TIDAK menulis logika baru: ia hanya menyalakan
kelola.tulis_sheet, dan penulisan dilakukan pilun_sinkron + pilun_lama_tulis yang
sudah ada. Tes ini mengunci aturan per unit yang sudah berlaku di modul lama itu:
- warna selesai hanya Unit 1 (merah ff0000) dan Unit 2 (kuning ffff00) — T.WARNA;
- format kolom LPM per tab berbeda (K238), termasuk pengaduan tanpa LPM;
- KET Unit 4 selama berjalan = "disposisi penyidik" (K238_KET);
- perkara tanpa penyidik pembantu ditahan untuk Unit 1/2/4, Unit 3 tetap ditulis (K265);
- Unit 5 SIBUS: KET selesai diperbarui + dicat kuning (K271/K273);
- pemetaan status -> teks KET bersama (KET_STATUS).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

try:
    import pilun_lama_tulis as T
    import pilun_sinkron as SK
except Exception as e:  # pragma: no cover - lingkungan tanpa dependensi lama
    T = SK = None
    _ALASAN = str(e)


def perkara(status="lidik", pembantu="irfan"):
    return {"perkara": {"jenis_pidana": "penipuan"},
            "pelapor": {"pelapor_nama": "Budi Santoso", "jenis_dasar": "LPM"},
            "terlapor": {"terlapor_nama": "Andi"},
            "tim": {"pembantu1": pembantu},
            "nomor": {"lp": "123"},
            "tanggal": {"lp": "2026-11-02"},
            "kelola": {"status": status, "riwayat": [{"waktu": "2026-11-02 09:00"}]}}


@unittest.skipIf(SK is None, "pilun_sinkron tidak dapat dimuat di lingkungan ini")
class TestWarnaPerUnit(unittest.TestCase):
    def test_hanya_unit1_merah_unit2_kuning(self):
        self.assertEqual(T.WARNA.get("Unit 1"), ("merah", "ff0000"))
        self.assertEqual(T.WARNA.get("Unit 2"), ("kuning", "ffff00"))
        for u in ("Unit 3", "Unit 4", "Unit 5"):
            self.assertIsNone(T.WARNA.get(u))   # tidak dicat oleh jalur ini; hanya teks KET

    def test_unit5_sibus_selesai_kuning_k273(self):
        self.assertEqual(SK.K271_WARNA, ("kuning", "ffff00"))
        self.assertEqual(SK.K253_UNIT, "Unit 5")


@unittest.skipIf(SK is None, "pilun_sinkron tidak dapat dimuat di lingkungan ini")
class TestFormatK238(unittest.TestCase):
    TL, TD = "2/11/2026", "2/11/2026"

    def test_format_lpm_berbeda_per_unit(self):
        u1 = SK._k238_lpm("Unit 1", True, "123", "Budi", self.TL, self.TD)
        u2 = SK._k238_lpm("Unit 2", True, "123", "Budi", self.TL, self.TD)
        u3 = SK._k238_lpm("Unit 3", True, "123", "Budi", self.TL, self.TD)
        u4 = SK._k238_lpm("Unit 4", True, "123", "Budi", self.TL, self.TD)
        self.assertEqual(u1, "LPM/123/XI/2026/SPKT/POLRES MALANG/2 NOVEMBER 2026")
        self.assertEqual(u2, "123\n2/11/2026\nDiterima tanggal 2/11/2026")
        self.assertEqual(u3, "LPM/123/SATRESKRIM/XI/2026/SPKT/POLRES MALANG/POLDA JAWA TIMUR, tanggal 2 November 2026")
        self.assertEqual(u4, "LPM/123/XI/2026/SPKT/POLRES MALANG\nTanggal : 2 November 2026")
        self.assertEqual(len({u1, u2, u3, u4}), 4)

    def test_format_pengaduan_tanpa_lpm_berbeda(self):
        self.assertEqual(SK._k238_lpm("Unit 1", False, "x", "Budi", self.TL, self.TD), "PENGADUAN BUDI")
        self.assertEqual(SK._k238_lpm("Unit 3", False, "x", "Budi", self.TL, self.TD),
                         "Pengaduan dari Sdr. BUDI, tanggal 2 November 2026")
        self.assertTrue(SK._k238_lpm("Unit 4", False, "x", "Budi", self.TL, self.TD).startswith("Surat Pengaduan Budi"))


@unittest.skipIf(SK is None, "pilun_sinkron tidak dapat dimuat di lingkungan ini")
class TestKetDanTahanK265(unittest.TestCase):
    def test_ket_status_bersama(self):
        self.assertEqual(SK.KET_STATUS.get("henti_lidik"), "HL")
        self.assertEqual(SK.KET_STATUS.get("rj"), "RJ")

    def test_ket_unit4_selama_berjalan_disposisi(self):
        isi, _ = SK.isi(perkara("lidik"), "Unit 4")
        self.assertEqual(isi["KET"], "disposisi penyidik")
        isi1, _ = SK.isi(perkara("lidik"), "Unit 1")
        self.assertEqual(isi1["KET"], "")

    def test_ket_selesai_dari_status(self):
        isi, _ = SK.isi(perkara("henti_lidik"), "Unit 2")
        self.assertEqual(isi["KET"], "HL")
        isi, _ = SK.isi(perkara("rj"), "Unit 3")
        self.assertEqual(isi["KET"], "RJ")

    def test_tanpa_pembantu_ditahan_unit124_unit3_tetap(self):
        self.assertEqual(SK.K265_TUNGGU, ("Unit 1", "Unit 2", "Unit 4"))
        for u in ("Unit 1", "Unit 2", "Unit 4"):
            isi, alasan = SK.isi(perkara("lidik", pembantu=""), u)
            self.assertIsNone(isi)
            self.assertIn("menunggu", alasan)
        isi, _ = SK.isi(perkara("lidik", pembantu=""), "Unit 3")
        self.assertIsNotNone(isi)
        self.assertEqual(isi["PENYIDIK"], "")

    def test_gerbang_toggle_tulis_sheet(self):
        P = perkara()
        self.assertFalse(SK._k265_nyala(P))
        P["kelola"]["tulis_sheet"] = True
        self.assertTrue(SK._k265_nyala(P))


if __name__ == "__main__":
    unittest.main()
