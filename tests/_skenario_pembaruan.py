"""Skenario uji HTTP update dalam aplikasi (v0.6.0-uji) — dijalankan sebagai
SUBPROSES oleh tests/test_pembaruan_http.py pada salinan aplikasi terisolasi
(pola _skenario_login_pin.py). Semua jaringan/pembantu/keluar PALSU:
tidak ada unduhan nyata, tidak ada Setup yang dijalankan, aplikasi tidak
benar-benar keluar. Mencetak JSON hasil cek."""
import hashlib
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPO_APP = Path(__file__).resolve().parent.parent / "app"

AKAR = Path(tempfile.mkdtemp(prefix="pilun-pembaruan-"))
APP = AKAR / "app"
DATA = AKAR / "data" / "PILUN"
shutil.copytree(REPO_APP, APP, ignore=shutil.ignore_patterns("__pycache__"))
for sub in ("perkara", "config", "templates"):
    (DATA / sub).mkdir(parents=True)
for f in (APP / "config").glob("*.json"):
    if f.name != "lokal.json":
        shutil.copy(f, DATA / "config" / f.name)
for f in (APP / "templates").glob("*.docx"):
    shutil.copy(f, DATA / "templates" / f.name)

sys.path.insert(0, str(APP))
import pilun_pin  # noqa: E402
import pembaruan as PB  # noqa: E402

PERSONEL = [{"id": "kanit-uji", "unit": "Unit 1", "peran": ["kanit"],
             "email": "kanit@contoh.id", "aktif": True}]
pilun_pin.tetapkan_pin(PERSONEL, "kanit-uji", "112233")
(DATA / "config" / "personel.json").write_text(
    json.dumps(PERSONEL, ensure_ascii=False), encoding="utf-8")
(APP / "config" / "lokal.json").write_text(json.dumps({
    "perkara_dir": str(DATA / "perkara"), "config_dir": str(DATA / "config"),
    "templates_dir": str(DATA / "templates")}, ensure_ascii=False),
    encoding="utf-8")

import ui  # noqa: E402

cek = {}
detail = {}


def catat(nama, ok, ket=""):
    cek[nama] = bool(ok)
    if ket:
        detail[nama] = ket


def buat_pb(rekam, sha_salah=False):
    isi = b"SETUP-PALSU"
    h = hashlib.sha256(isi).hexdigest()
    nama = "Setup_PILUN300-v0.6.0-uji.exe"
    awal = "https://github.com/kopimeja96-dotcom/pilun-300/releases/download/v0.6.0-uji/"
    daftar = [{"tag_name": "v0.6.0-uji", "draft": False,
               "html_url": awal.replace("/download/", "/tag/"),
               "assets": [
                   {"name": nama, "browser_download_url": awal + nama},
                   {"name": nama + ".sha256",
                    "browser_download_url": awal + nama + ".sha256"}]}]

    def unduh(url, tujuan, lapor=None):
        Path(tujuan).write_bytes(isi)
        if lapor:
            lapor(5, len(isi))
            lapor(len(isi), len(isi))

    return PB.Pembaruan(
        ambil=lambda url: daftar,
        ambil_teks=lambda url: ("d" * 64 if sha_salah else h) + "  " + nama,
        unduh=unduh,
        luncurkan=lambda s: rekam["luncur"].append(str(s)),
        keluar=lambda: rekam["keluar"].append(1),
        folder=AKAR / "upd")


def tunggu_status(klien, target, batas=5.0):
    akhir = time.time() + batas
    h = {}
    while time.time() < akhir:
        h = klien.get("/versi/status").get_json() or {}
        if h.get("keadaan") == target:
            return h
        time.sleep(0.03)
    return h


# 1. Belum masuk -> kedua rute ditolak (dialihkan ke login)
k = ui.app.test_client()
r1 = k.post("/versi/perbarui")
r2 = k.get("/versi/status")
catat("belum_masuk_ditolak", r1.status_code == 302 and r2.status_code == 302,
      f"post={r1.status_code} get={r2.status_code}")

# 2. Masuk, lalu banner versi memuat panel pembaruan
k.post("/login", data={"id": "kanit-uji", "pin": "112233"})
ui._VERSI_INFO["hasil"] = {
    "ada_baru": True, "versi_baru": "0.6.0-uji",
    "url": "https://github.com/kopimeja96-dotcom/pilun-300/releases/tag/v0.6.0-uji"}
b = k.get("/").get_data(as_text=True)
catat("banner_panel_pembaruan", 'id="panel-pembaruan"' in b
      and "/versi/perbarui" in b and "halaman rilis" in b)

# 3. Alur penuh palsu: mulai -> status -> selesai; pembantu + keluar tercatat
rekam = {"luncur": [], "keluar": []}
ui._PEMBARUAN = buat_pb(rekam)
r = k.post("/versi/perbarui")
h = tunggu_status(k, "selesai")
catat("mulai_dan_selesai", r.status_code == 200
      and (r.get_json() or {}).get("keadaan") in ("mengunduh", "memverifikasi", "selesai")
      and h.get("keadaan") == "selesai" and h.get("persen") == 100,
      f"post={r.status_code} akhir={h}")
catat("pembantu_dijalankan", len(rekam["luncur"]) == 1, str(rekam))
catat("keluar_dipanggil", len(rekam["keluar"]) == 1, str(rekam))

# 4. Hash gagal -> status gagal, pembantu tidak jalan, aplikasi tetap hidup
rekam2 = {"luncur": [], "keluar": []}
ui._PEMBARUAN = buat_pb(rekam2, sha_salah=True)
k.post("/versi/perbarui")
h = tunggu_status(k, "gagal")
catat("hash_gagal_status_gagal", h.get("keadaan") == "gagal"
      and "SHA256" in (h.get("pesan") or "") and rekam2["luncur"] == []
      and rekam2["keluar"] == [], f"akhir={h}")
catat("aplikasi_tetap_hidup", k.get("/").status_code == 200)

# 5. Bentuk status JSON lengkap
h = k.get("/versi/status").get_json() or {}
catat("status_json_lengkap", all(x in h for x in
                                 ("keadaan", "persen", "pesan", "versi")), str(h))

print(json.dumps({"cek": cek, "detail": detail}, ensure_ascii=False))
