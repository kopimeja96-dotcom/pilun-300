"""Tes kontrak auth_langganan HP dengan kunci dan Drive sintetis."""

import base64
import copy
import datetime
import inspect
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "android/app/src/main/python"
sys.path.insert(0, str(SRC))

import auth_hp
import auth_langganan as auth
from auth_personel import GalatAuth


def pesan_uji(catatan):
    return json.dumps(
        [
            "PILUN-LANGGANAN-1",
            str(catatan.get("id", "")),
            str(catatan.get("email", "")),
            str(catatan.get("sampai", "")),
            str(catatan.get("dibuat", "")),
        ],
        separators=(",", ":"),
    ).encode("utf-8")


class GalatDriveUji(Exception):
    def __init__(self, kode):
        self.kode = kode
        super().__init__("RAHASIA isi Drive")


class AuthLanggananTest(unittest.TestCase):
    def setUp(self):
        self.privat = Ed25519PrivateKey.generate()
        raw = self.privat.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        self.publik = base64.b64encode(raw).decode("ascii")
        self.hari = datetime.date(2026, 12, 6)
        self.catatan = {
            "id": "uji-1",
            "email": "uji@example.test",
            "sampai": "2026-12-31",
            "dibuat": "2026-12-01T10:20:30",
        }
        self.tandatangani(self.catatan)

    def tandatangani(self, catatan):
        catatan["ttd"] = base64.b64encode(
            self.privat.sign(pesan_uji(catatan))
        ).decode("ascii")

    def nilai(self, catatan=None, sid="uji-1", email="uji@example.test",
        hari=None):
        return auth.nilai(
            self.catatan if catatan is None else catatan,
            sid,
            email,
            self.hari if hari is None else hari,
            publik=self.publik,
        )

    def drive(self, kode=None):
        modul = types.ModuleType("drive_baca")
        if kode is None:
            modul.baca_json = Mock(return_value=copy.deepcopy(self.catatan))
        else:
            modul.baca_json = Mock(side_effect=GalatDriveUji(kode))
        return modul, patch.dict(sys.modules, {"drive_baca": modul})

    def status(self, peran):
        return auth.status(
            "uji-1", "uji@example.test", peran, self.hari,
            publik=self.publik,
        )

    def test_peran_selalu_aktif_tanpa_membaca_drive(self):
        self.assertEqual(
            auth.SELALU_AKTIF,
            {"pengelola", "kasat", "kbo", "kanit", "operator"},
        )
        modul, konteks = self.drive(kode="AKSES_DITOLAK")
        with konteks:
            for peran in sorted(auth.SELALU_AKTIF):
                with self.subTest(peran=peran):
                    self.assertEqual(
                        self.status([peran]), (True, "", "aktif karena peran")
                    )
        modul.baca_json.assert_not_called()

    def test_peran_lain_memerlukan_catatan(self):
        modul, konteks = self.drive(kode="TIDAK_DITEMUKAN")
        with konteks:
            for peran in (["penyidik"], [], ["KASAT"], None):
                with self.subTest(peran=peran):
                    self.assertEqual(
                        self.status(peran), (False, "", "belum ada langganan")
                    )
        self.assertEqual(modul.baca_json.call_count, 4)
        for panggilan in modul.baca_json.call_args_list:
            self.assertEqual(
                panggilan.args, ("config/langganan/aktif/uji-1.json",)
            )

    def test_catatan_sah_dan_pembacaan_status(self):
        self.assertEqual(auth._pesan(self.catatan), pesan_uji(self.catatan))
        self.assertEqual(self.nilai(), (True, "2026-12-31", ""))
        self.assertEqual(
            self.nilai(email="UJI@EXAMPLE.TEST"), (True, "2026-12-31", "")
        )
        modul, konteks = self.drive()
        with konteks:
            self.assertEqual(self.status(["penyidik"]), (True, "2026-12-31", ""))
        modul.baca_json.assert_called_once_with(
            "config/langganan/aktif/uji-1.json"
        )

    def test_tanda_tangan_salah_ditolak(self):
        catatan = copy.deepcopy(self.catatan)
        kunci_lain = Ed25519PrivateKey.generate()
        catatan["ttd"] = base64.b64encode(
            kunci_lain.sign(pesan_uji(catatan))
        ).decode("ascii")
        self.assertEqual(
            self.nilai(catatan), (False, "", "catatan langganan tidak sah")
        )

    def test_payload_diubah_ditolak(self):
        for field in ("id", "email", "sampai", "dibuat"):
            with self.subTest(field=field):
                catatan = copy.deepcopy(self.catatan)
                catatan[field] += "x"
                self.assertEqual(
                    self.nilai(catatan), (False, "", "catatan langganan tidak sah")
                )

    def test_batas_kedaluwarsa(self):
        self.assertEqual(
            self.nilai(hari=datetime.date(2026, 12, 31)),
            (True, "2026-12-31", ""),
        )
        self.assertEqual(
            self.nilai(hari=datetime.date(2027, 1, 1)),
            (False, "2026-12-31", "langganan berakhir 2026-12-31"),
        )

    def test_identitas_tidak_cocok_ditolak(self):
        penolakan = (False, "", "catatan langganan bukan untuk akun ini")
        self.assertEqual(self.nilai(sid="uji-2"), penolakan)
        self.assertEqual(self.nilai(sid="UJI-1"), penolakan)
        self.assertEqual(self.nilai(email="lain@example.test"), penolakan)

    def test_pemetaan_galat_drive(self):
        for kode, ket in (
            ("TIDAK_DITEMUKAN", "belum ada langganan"),
            ("FORMAT_TIDAK_SAH", "catatan langganan tidak terbaca"),
            ("TIPE_TIDAK_DIDUKUNG", "catatan langganan tidak terbaca"),
        ):
            with self.subTest(kode=kode):
                modul, konteks = self.drive(kode=kode)
                with konteks:
                    self.assertEqual(self.status(["penyidik"]), (False, "", ket))
                    modul.baca_json.assert_called_once_with(auth.jalur("uji-1"))
        modul, konteks = self.drive(kode="JARINGAN_TIDAK_TERSEDIA")
        with konteks:
            with self.assertRaises(GalatAuth) as cm:
                self.status(["penyidik"])
            self.assertEqual(cm.exception.kode, "JARINGAN_TIDAK_TERSEDIA")
            self.assertTrue(cm.exception.dapat_dicoba_ulang)
            self.assertNotIn("RAHASIA", str(cm.exception))
            modul.baca_json.assert_called_once_with(auth.jalur("uji-1"))

    def test_nama_dan_jalur_mengikuti_laptop(self):
        for sid, nama in (
            ("uji-1", "uji-1.json"),
            ("UJI 1", "UJI_1.json"),
            ("a/b", "a_b.json"),
            ("../é a", "_____a.json"),
            ("", ".json"),
        ):
            with self.subTest(sid=sid):
                self.assertEqual(auth._nama(sid), nama)
                self.assertEqual(auth.jalur(sid), "config/langganan/aktif/" + nama)

    def test_tidak_ada_sisi_penerbitan_atau_injeksi_publik_hp(self):
        sumber = Path(auth.__file__).read_text(encoding="utf-8")
        for nama in ("Ed25519PrivateKey", "buat_catatan", "KUNCI_RAHASIA"):
            with self.subTest(nama=nama):
                self.assertNotIn(nama, sumber)
                self.assertFalse(hasattr(auth, nama))
        for fungsi in (auth_hp.login, auth_hp.revalidasi):
            with self.subTest(fungsi=fungsi.__name__):
                self.assertNotIn("publik", inspect.signature(fungsi).parameters)


if __name__ == "__main__":
    unittest.main()
