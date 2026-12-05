import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

from drive5_cases import CASES, PY_TESTS

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
APP = REPO / "android/app/src"
JAVA = APP / "main/java/id/pilun/app"
ATEST = APP / "androidTest/java/id/pilun/app"
FILES = (
    "fitur5-ringkasan.json", "fitur5-python.junit.xml", "fitur5-android.junit.xml",
    "fitur5-kontrak.json", "SHA256SUMS",
)


def ceilings():
    limits = {}
    for name, n in {
        "DriveReadContract": 150, "ServiceAccountJwt": 170, "DriveTokenProvider": 190,
        "DriveReadHttp": 210, "PilunDriveReader": 230, "PilunDriveBridge": 150,
        "BrankasProses": 249, "ProvisioningKunciUi": 249, "MainActivity": 249,
    }.items():
        limits[JAVA / (name + ".kt")] = n
    limits[APP/"main/python/drive_baca.py"] = 180
    for name in ["DriveFixture", "DriveAuthAcceptanceTest", "DriveReadAcceptanceTest",
                 "DrivePythonBridgeAcceptanceTest", "TungguProvisioning", "ProvisioningUiTest"]:
        limits[ATEST/(name + ".kt")] = 249
    for name in ["fake_drive_oauth.py", "fake_drive_data.py", "test_drive_baca_contract.py",
                 "laptop_snapshot.py", "drive5_cases.py", "drive5_server.py",
                 "run_drive5_device.py", "drive5_evidence.py", "test_fitur5_evidence.py",
                 "bukti_drive5.sh"]:
        limits[HERE/name] = 249
    # Cegah file modul baru lolos hanya karena lupa didaftarkan di atas.
    changed = subprocess.check_output(["git", "diff", "--name-only", "--diff-filter=A",
                                       "52e5745", "HEAD"], cwd=REPO, text=True)
    for rel in changed.splitlines():
        path = REPO/rel
        if path.suffix in {".kt", ".kts", ".py", ".sh"}:
            limits.setdefault(path, 249)
    rows = {}
    for path, limit in limits.items():
        n = len(path.read_bytes().splitlines())
        if n > limit:
            raise ValueError("plafon terlampaui: " + path.name)
        rows[str(path.relative_to(REPO))] = n
    return rows


def run_python():
    import test_drive_baca_contract as contract
    found = unittest.defaultTestLoader.getTestCaseNames(contract.DriveContract)
    if sorted(found) != sorted(PY_TESTS):
        raise ValueError("daftar tes Python berubah")
    for name in PY_TESTS:
        r = unittest.TestResult()
        contract.DriveContract(name).run(r)
        if not r.wasSuccessful() or r.skipped or r.testsRun != 1 or r.expectedFailures:
            raise ValueError("regresi Python gagal: " + name)


def checked(raw):
    if set(raw) != {"api", "abi", "android"} or (raw["api"], raw["abi"]) != (29, "x86_64"):
        raise ValueError("runtime")
    ids = [m for _, m, _, _ in CASES]
    if [r["id"] for r in raw["android"]] != ids:
        raise ValueError("tes Android wajib tidak lengkap")
    out = []
    for row in raw["android"]:
        if set(row) != {"id", "get", "token", "issued", "media", "stop"}:
            raise ValueError("field di luar allowlist")
        if any(type(v) is not int or not 0 <= v <= 10000
               for k, v in row.items() if k != "id"):
            raise ValueError("counter")
        if row["issued"] > row["token"] or row["media"] > row["get"]:
            raise ValueError("counter inkonsisten")
        out.append(dict(row))
    return out


def dump(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def junit(path, suite, names):
    top = ET.Element("testsuite", name=suite, tests=str(len(names)),
                     failures="0", errors="0", skipped="0")
    for name in names:
        ET.SubElement(top, "testcase", classname=suite, name=name)
    ET.ElementTree(top).write(path, encoding="utf-8", xml_declaration=True)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_bundle(out):
    if out.is_symlink() or set(p.name for p in out.iterdir()) != set(FILES):
        raise ValueError("allowlist bundle")
    if any((out/f).is_symlink() or not (out/f).is_file() for f in FILES):
        raise ValueError("tipe file bundle")
    expected = "".join(f"{digest(out/f)}  {f}\n" for f in FILES[:-1])
    if (out/FILES[-1]).read_text() != expected:
        raise ValueError("checksum")


def build(raw_path, out):
    raw = json.loads(raw_path.read_text())
    rows = checked(raw)
    lengths = ceilings()
    run_python()
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("commit")
    if sys.version_info[:2] != (3, 11):
        raise ValueError("regresi wajib dengan Python 3.11")
    out.mkdir(parents=True, exist_ok=False)
    dump(out/FILES[0], dict(commit=sha, emulator_api=29, abi="x86_64",
         python_host=sys.version.split()[0], python_apk="3.11", baris=lengths,
         python_lulus=len(PY_TESTS), android_lulus=len(rows), gagal=0, dilewati=0))
    junit(out/FILES[1], "python.drive5", PY_TESTS)
    junit(out/FILES[2], "android.drive5", [r["id"] for r in rows])
    dump(out/FILES[3], {"skenario": rows})
    (out/FILES[4]).write_text("".join(f"{digest(out/f)}  {f}\n" for f in FILES[:-1]))
    verify_bundle(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("raw", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    build(args.raw, args.out)
