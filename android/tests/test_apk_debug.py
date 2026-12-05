"""Periksa APK debug yang benar-benar dihasilkan, tanpa emulator atau ADB."""
import io
import os
import subprocess
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ANDROID = Path(__file__).resolve().parents[1]
APK = ANDROID / "app/build/outputs/apk/debug/app-debug.apk"
NS = "{http://schemas.android.com/apk/res/android}"


class TestApkDebug(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not APK.is_file():
            raise AssertionError(f"APK debug belum dibangun: {APK}")

    def test_manifest_apk(self):
        alat = os.environ["APKANALYZER"]
        hasil = subprocess.run(
            [alat, "manifest", "print", str(APK)],
            check=True, capture_output=True, text=True,
        )
        root = ET.fromstring(hasil.stdout)
        self.assertEqual(root.get("package"), "id.pilun.app")
        sdk = root.find("uses-sdk")
        self.assertIsNotNone(sdk)
        self.assertEqual(sdk.get(NS + "minSdkVersion"), "29")
        self.assertEqual(sdk.get(NS + "targetSdkVersion"), "35")

        izin = {p.get(NS + "name") for p in root.findall("uses-permission")}
        self.assertIn("android.permission.INTERNET", izin)
        app = root.find("application")
        self.assertIsNotNone(app)
        self.assertIsNotNone(app.get(NS + "networkSecurityConfig"))
        self.assertEqual(app.get(NS + "allowBackup"), "false")
        launcher = [
            a for a in app.findall("activity")
            if a.get(NS + "name") in (".MainActivity", "id.pilun.app.MainActivity")
        ]
        self.assertEqual(len(launcher), 1)
        self.assertEqual(launcher[0].get(NS + "exported"), "true")

    def test_runtime_python_311_di_kedua_abi(self):
        with zipfile.ZipFile(APK) as apk:
            libs = [n for n in apk.namelist()
                    if n.startswith("lib/") and n.endswith(".so")]
        self.assertEqual({n.split("/")[1] for n in libs}, {"arm64-v8a", "x86_64"})
        for abi in ("arm64-v8a", "x86_64"):
            with self.subTest(abi=abi):
                self.assertIn(f"lib/{abi}/libpython3.11.so", libs)

    def test_modul_mesin_ada_dalam_aset_aplikasi_chaquopy(self):
        with zipfile.ZipFile(APK) as apk:
            nama = "assets/chaquopy/app.imy"
            self.assertIn(nama, apk.namelist())
            with zipfile.ZipFile(io.BytesIO(apk.read(nama))) as aset:
                isi = aset.namelist()
        self.assertTrue(
            any(n in ("pilun_android_mesin.py", "pilun_android_mesin.pyc")
                for n in isi),
            f"Modul mesin tidak ditemukan di {nama}: {isi[:20]}",
        )


if __name__ == "__main__":
    unittest.main()
