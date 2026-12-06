"""Kesetaraan AST laptop dan matriks perilaku policy HP tanpa Flask."""

import ast
import itertools
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "android/app/src/main/python"
sys.path.insert(0, str(SRC))

import policy_hp as hp

NAMA = (
    "_pimpinan", "_boleh_buat", "_boleh_hapus",
    "_boleh_kelola", "_boleh_kerja", "_boleh_ambil",
)


def sesi(peran=(), unit="A", ok=True, pid="uji-1"):
    return {
        "id": pid, "peran": list(peran), "unit": unit,
        "ok": ok, "ket": "",
    }


def perkara(unit="A", utama="utama", anggota=(), status="masuk"):
    return {
        "unit": unit, "penyidik_utama": utama,
        "anggota": list(anggota), "status": status,
    }


def fungsi_ast(path):
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    funcs = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in NAMA
    ]
    if len(funcs) != len(NAMA) or {node.name for node in funcs} != set(NAMA):
        raise AssertionError("enam fungsi policy wajib tersedia tepat sekali")
    return {node.name: node for node in funcs}


class PolicyHpTest(unittest.TestCase):
    def assert_izin(self, hasil, izin):
        self.assertIsInstance(hasil, tuple)
        self.assertEqual(len(hasil), 2)
        self.assertIs(type(hasil[0]), bool)
        self.assertIsInstance(hasil[1], str)
        self.assertIs(hasil[0], izin)
        if izin:
            self.assertEqual(hasil[1], "")
        else:
            self.assertTrue(hasil[1])

    def test_kesetaraan_ast_enam_fungsi_dengan_laptop(self):
        acuan = fungsi_ast(REPO / "app/ui.py")
        android = fungsi_ast(Path(hp.__file__))
        for nama in NAMA:
            with self.subTest(nama=nama):
                self.assertEqual(
                    ast.dump(android[nama], include_attributes=False),
                    ast.dump(acuan[nama], include_attributes=False),
                )

    def test_pimpinan_matriks_peran(self):
        for roles, izin in (
            ([], False), (["kasat"], True), (["kbo"], True),
            (["pengelola"], True), (["kanit"], False),
            (["operator"], False), (["penyidik"], False),
            (["KASAT"], False), (["operator", "kbo"], True),
        ):
            for ok in (False, True):
                with self.subTest(roles=roles, ok=ok):
                    self.assertIs(hp._pimpinan(sesi(roles, ok=ok)), izin)

    def test_buat_matriks_peran_dan_ok(self):
        diizinkan = {"kasat", "kbo", "pengelola", "kanit", "operator"}
        for peran, ok in itertools.product(
            ("kasat", "kbo", "pengelola", "kanit", "operator",
            "penyidik", "KASAT", ""),
            (False, True),
        ):
            with self.subTest(peran=peran, ok=ok):
                self.assert_izin(
                    hp._boleh_buat(sesi([peran], ok=ok)),
                    ok and peran in diizinkan,
                )

    def test_hapus_matriks_kbo_tidak_boleh(self):
        for roles, izin in (
            (["kasat"], True), (["pengelola"], True), (["kbo"], False),
            (["kanit"], False), (["operator"], False), (["penyidik"], False),
            ([], False), (["KASAT"], False), (["kbo", "kasat"], True),
        ):
            for ok in (False, True):
                with self.subTest(roles=roles, ok=ok):
                    self.assert_izin(
                        hp._boleh_hapus(sesi(roles, ok=ok)), ok and izin
                    )

    def test_kelola_matriks_unit(self):
        for peran, su, ku, izin in (
            ("kanit", "A", "A", True),
            ("operator", "A", "A", True),
            ("kanit", "", "", True),
            ("operator", "", "", True),
            ("operator", "A", "B", False),
            ("kanit", "A", "a", False),
            ("penyidik", "A", "A", False),
            ("kasat", "A", "B", True),
            ("kbo", "", "B", True),
            ("pengelola", "B", "", True),
        ):
            with self.subTest(peran=peran, su=su, ku=ku):
                self.assert_izin(
                    hp._boleh_kelola(sesi([peran], su), perkara(ku)), izin
                )
        self.assert_izin(hp._boleh_kelola(sesi(["kanit"], ""), {}), True)

    def test_kerja_sebelum_penyidik_ditunjuk(self):
        for utama in ("", " ", None):
            for peran, su, ku, izin in (
                ("kanit", "A", "A", True),
                ("operator", "A", "A", True),
                ("penyidik", "A", "A", False),
                ("kanit", "", "", False),
                ("operator", "A", "B", False),
                ("kasat", "", "", True),
                ("kbo", "B", "A", True),
                ("pengelola", "", "B", True),
            ):
                with self.subTest(utama=utama, peran=peran, su=su, ku=ku):
                    self.assert_izin(
                        hp._boleh_kerja(
                            sesi([peran], su), perkara(ku, utama, ["uji-1"])
                        ),
                    izin,
                )

    def test_kerja_setelah_penyidik_ditunjuk(self):
        for peran, su, ku, anggota, izin in (
            ("penyidik", "A", "A", [], True),
            ("penyidik", "A", "B", [], False),
            ("penyidik", "A", "B", ["uji-1"], True),
            ("penyidik", "A", "B", ["lain"], False),
            ("penyidik", "", "", [], False),
            ("penyidik", "", "", ["uji-1"], True),
            ("kanit", "A", "B", [], False),
            ("operator", "A", "B", ["uji-1"], True),
            ("kasat", "", "B", [], True),
            ("kbo", "A", "B", [], True),
            ("pengelola", "", "", [], True),
        ):
            with self.subTest(peran=peran, su=su, ku=ku, anggota=anggota):
                self.assert_izin(
                    hp._boleh_kerja(
                        sesi([peran], su), perkara(ku, "utama", anggota)
                    ),
                    izin,
                )
        self.assert_izin(
            hp._boleh_kerja(sesi(["penyidik"], "A"), perkara("B", "uji-1")),
            False,
        )

    def test_ambil_matriks_seluruh_syarat(self):
        for roles, su, ok, status, ku, utama, izin in (
            (["kanit"], "A", True, "masuk", "", "", True),
            (["operator"], "A", True, "masuk", " ", None, True),
            (["kasat", "kanit"], "A", True, "masuk", "", "", True),
            (["kasat"], "A", True, "masuk", "", "", False),
            (["kbo"], "A", True, "masuk", "", "", False),
            (["pengelola"], "A", True, "masuk", "", "", False),
            (["penyidik"], "A", True, "masuk", "", "", False),
            (["kanit"], "", True, "masuk", "", "", False),
            (["operator"], " ", True, "masuk", "", "", False),
            (["kanit"], "A", False, "masuk", "", "", False),
            (["kanit"], "A", True, "Masuk", "", "", False),
            (["kanit"], "A", True, "masuk ", "", "", False),
            (["kanit"], "A", True, "", "", "", False),
            (["kanit"], "A", True, "masuk", "A", "", False),
            (["operator"], "A", True, "masuk", "", "utama", False),
        ):
            with self.subTest(roles=roles, su=su, status=status, ku=ku, utama=utama):
                hasil = hp._boleh_ambil(
                    sesi(roles, su, ok), perkara(ku, utama, status=status)
                    )
                self.assertIs(type(hasil), bool)
                self.assertIs(hasil, izin)

    def test_ok_false_menolak_semua_policy_izin(self):
        s = sesi(["kasat", "kanit", "operator"], ok=False)
        penolakan = (False, "pemakai tidak dikenal")
        for fungsi in (hp._boleh_buat, hp._boleh_hapus):
            with self.subTest(fungsi=fungsi.__name__):
                self.assertEqual(fungsi(s), penolakan)
        for fungsi in (hp._boleh_kelola, hp._boleh_kerja):
            with self.subTest(fungsi=fungsi.__name__):
                self.assertEqual(fungsi(s, perkara()), penolakan)
        self.assertIs(hp._boleh_ambil(s, perkara("", "")), False)


if __name__ == "__main__":
    unittest.main()
