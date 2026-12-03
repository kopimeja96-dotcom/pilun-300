"""Tes HTTP alur login PIN (v0.4.0-uji) pada salinan aplikasi terisolasi.

Skenario dijalankan sebagai subproses (tests/_skenario_login_pin.py)
supaya impor ui.py memakai config/data uji sendiri, meniru pola
uji/smoke.py. Ditulis SEBELUM ui.py diubah (TDD): pada kode lama
(login Google) semua cek alur PIN gagal.
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

SKENARIO = Path(__file__).resolve().parent / "_skenario_login_pin.py"


class TestLoginPinHttp(unittest.TestCase):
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
        # Penjaga: skenario benar-benar menjalankan semua cek yang diharapkan.
        wajib = {"hal_login_form_pin", "pin_salah_generik", "id_tak_dikenal_generik",
                 "tanpa_pin_pesan_khusus", "nonaktif_ditolak", "pin_benar_masuk",
                 "sesi_email_dari_personel", "terkunci_sesudah_5_gagal",
                 "pengelola_atur_pin_tersimpan", "nonpengelola_ditolak_atur_pin",
                 "hal_developer_atur_pin_tanpa_hash", "ganti_pin_sendiri",
                 "pin_baru_berlaku"}
        self.assertTrue(wajib <= set(self.hasil["cek"]),
                        f"cek hilang: {sorted(wajib - set(self.hasil['cek']))}")


if __name__ == "__main__":
    unittest.main()
