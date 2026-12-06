"""Tes HTTP update dalam aplikasi (v0.5.0-uji) pada salinan terisolasi.
Skenario dijalankan sebagai subproses (tests/_skenario_pembaruan.py),
pola sama dengan tes login PIN. Ditulis SEBELUM rute/panelnya ada (TDD)."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

SKENARIO = Path(__file__).resolve().parent / "_skenario_pembaruan.py"


class TestPembaruanHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = subprocess.run([sys.executable, str(SKENARIO)], capture_output=True,
                           text=True, timeout=300)
        baris = [b for b in p.stdout.splitlines() if b.strip().startswith("{")]
        if not baris:
            raise AssertionError("skenario tidak menghasilkan JSON.\n"
                                 f"stdout: {p.stdout[-2000:]}\nstderr: {p.stderr[-2000:]}")
        cls.hasil = json.loads(baris[-1])

    def test_semua_cek(self):
        gagal = {n: self.hasil["detail"].get(n, "")
                 for n, ok in self.hasil["cek"].items() if not ok}
        self.assertEqual(gagal, {}, f"cek gagal: {sorted(gagal)}")

    def test_cek_lengkap_terdaftar(self):
        wajib = {"belum_masuk_ditolak", "banner_panel_pembaruan",
                 "mulai_dan_selesai", "pembantu_dijalankan", "keluar_dipanggil",
                 "hash_gagal_status_gagal", "aplikasi_tetap_hidup",
                 "status_json_lengkap"}
        self.assertTrue(wajib <= set(self.hasil["cek"]),
                        f"cek hilang: {wajib - set(self.hasil['cek'])}")


if __name__ == "__main__":
    unittest.main()
