"""Regresi lokal adaptor. unittest; tidak memerlukan JVM atau akun Google."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fake_drive_data import FOLDER, ROOT, tree

# Temukan src/main/python tanpa mengasumsikan nama modul Gradle.
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO))
from laptop_snapshot import snapshot
CANDIDATES = list(REPO.glob("**/src/main/python/drive_baca.py"))
if len(CANDIDATES) != 1:
    raise RuntimeError("harus ada tepat satu src/main/python/drive_baca.py")
sys.path.insert(0, str(CANDIDATES[0].parent))
import drive_baca as drive

class Rows(list):
    def size(self):
        return len(self)

    def get(self, i):
        return self[i]

class Kind:
    def __init__(self, value):
        self.value = value

    def name(self):
        return self.value

class Entry:
    def __init__(self, row):
        _, self.name, self.mime, self.body = row

    def getNama(self):
        return self.name

    def getJenis(self):
        return Kind("FOLDER" if self.mime == FOLDER else "BERKAS")

    def getMime(self):
        return self.mime

    def getUkuran(self):
        return None if self.body is None else len(self.body)

class Result:
    def __init__(self, rows=None, body=None, error=None, retry=False):
        self.rows, self.body = rows, body
        self.error, self.retry = error, retry

    def getBerhasil(self):
        return self.error is None

    def getKodeGalat(self):
        return self.error

    def getDapatDicobaUlang(self):
        return self.retry

    def getEntri(self):
        return self.rows

    def getIsi(self):
        return self.body

class Bridge:
    def __init__(self, nodes):
        self.nodes = nodes

    def resolve(self, rel):
        i = ROOT
        for part in rel.split("/") if rel else ():
            hits = [j for j, (p, n, _, _) in self.nodes.items() if p == i and n == part]
            if not hits:
                return None
            i, = hits
        return i

    def daftar(self, rel):
        i = self.resolve(rel)
        if i is None:
            return Result(error="TIDAK_DITEMUKAN")
        return Result(rows=Rows(Entry(r) for r in self.nodes.values() if r[0] == i))

    def bacaBytes(self, rel):
        i = self.resolve(rel)
        if i is None:
            return Result(error="TIDAK_DITEMUKAN")
        data = self.nodes[i][3]
        return (Result(error="TIPE_TIDAK_DIDUKUNG") if data is None
                else Result(body=data))

def materialize(nodes, base):
    paths = {ROOT: base}
    for i, (p, name, _, body) in nodes.items():
        if i == ROOT:
            continue
        path = paths[p] / name
        paths[i] = path
        if body is None:
            path.mkdir()
        else:
            path.write_bytes(body)

def hp_snapshot():
    return {
        "perkara": sorted(e["nama"] for e in drive.daftar("perkara")),
        "template": drive.baca_bytes("template/contoh.docx"),
        "config": drive.baca_json("config.json"),
        "lama": drive.baca_bytes("data lama/Arsip 'A.bin"),
    }

class DriveContract(unittest.TestCase):
    def setUp(self):
        self.nodes = tree()
        self.bridge = Bridge(self.nodes)
        p = patch.object(drive, "_bridge", return_value=self.bridge)
        p.start()
        self.addCleanup(p.stop)

    def test_daftar_dan_byte(self):
        self.assertEqual(drive.daftar("perkara/CI-001"), [])
        root = {e["nama"]: e for e in drive.daftar("")}
        self.assertEqual(set(root), {"perkara", "template", "config.json", "data lama"})
        self.assertIsNone(root["perkara"]["ukuran"])
        self.assertEqual(root["config.json"]["mime"], "application/json")
        self.assertEqual(root["config.json"]["jenis"], "BERKAS")
        self.assertEqual(drive.baca_bytes("data lama/kosong.bin"), b"")
        self.assertEqual(drive.baca_bytes("data lama/Arsip 'A.bin"), b"\x00\x80\xffCI")
        self.assertEqual(drive.baca_bytes("template/contoh.docx"), self.nodes["doc"][3])

    def test_json(self):
        self.assertEqual(drive.baca_json("config.json"), {"versi": 1, "uji": True})
        for raw in (b"\xff", b'{"a":}', b"NaN", b"Infinity"):
            with self.subTest(raw=raw), patch.object(drive, "baca_bytes",
                    return_value=raw):
                with self.assertRaises(drive.GalatIsi) as cm:
                    drive.baca_json("config.json")
                self.assertEqual(cm.exception.kode, "FORMAT_TIDAK_SAH")
                self.assertFalse(cm.exception.dapat_dicoba_ulang)

    def test_galat(self):
        cases = [
            ("LAYANAN_SEMENTARA", drive.GalatSementara, True),
            ("JARINGAN_TIDAK_TERSEDIA", drive.GalatSementara, True),
            ("AKSES_DITOLAK", drive.GalatAkses, False),
            ("TIDAK_DITEMUKAN", drive.GalatJalur, False),
            ("KUNCI_RUSAK", drive.GalatKredensial, False),
            ("KUNCI_BELUM_DIPASANG", drive.GalatKredensial, False),
            ("NAMA_AMBIGU", drive.GalatJalur, False),
        ]
        for code, cls, retry in cases:
            with self.subTest(code=code), patch.object(
                    self.bridge, "daftar", return_value=Result(error=code, retry=retry)
            ):
                with self.assertRaises(cls) as cm:
                    drive.daftar()
                self.assertEqual(cm.exception.kode, code)
                self.assertEqual(cm.exception.dapat_dicoba_ulang, retry)

    def test_paritas_pembaca_laptop(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            materialize(self.nodes, base)
            actual_laptop = snapshot(base)
            self.assertEqual(actual_laptop, hp_snapshot())

if __name__ == "__main__":
    unittest.main()
