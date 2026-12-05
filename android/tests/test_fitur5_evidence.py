import tempfile
import unittest
from pathlib import Path

from drive5_cases import CASES
from drive5_evidence import FILES, ceilings, checked, digest, verify_bundle


def sample():
    return dict(api=29, abi="x86_64", android=[
        dict(id=m, get=0, token=0, issued=0, media=0, stop=0)
        for _, m, _, _ in CASES])


class EvidenceTest(unittest.TestCase):
    def test_plafon(self):
        self.assertTrue(ceilings())

    def test_tolak_tes_hilang(self):
        raw = sample()
        raw["android"].pop()
        with self.assertRaises(ValueError):
            checked(raw)

    def test_tolak_payload_tambahan(self):
        raw = sample()
        raw["android"][0]["authorization"] = "SYNTHETIC-DO-NOT-UPLOAD"
        with self.assertRaises(ValueError):
            checked(raw)

    def test_tolak_counter_teks(self):
        raw = sample()
        raw["android"][0]["token"] = "teks"
        with self.assertRaises(ValueError):
            checked(raw)

    def test_allowlist_dan_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for f in FILES[:-1]:
                (d/f).write_text("fixture")
            (d/FILES[-1]).write_text("".join(f"{digest(d/f)}  {f}\n" for f in FILES[:-1]))
            verify_bundle(d)
            extra = d/"logcat.txt"
            extra.touch()
            with self.assertRaises(ValueError):
                verify_bundle(d)
            extra.unlink()
            (d/FILES[0]).write_text("berubah")
            with self.assertRaises(ValueError):
                verify_bundle(d)


if __name__ == "__main__":
    unittest.main()
