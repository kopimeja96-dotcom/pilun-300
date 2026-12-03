"""Skenario uji HTTP login PIN — dijalankan sebagai SUBPROSES oleh
tests/test_login_pin.py agar impor ui.py terjadi di salinan aplikasi
terisolasi (pola sama dengan uji/smoke.py). Mencetak JSON hasil cek.
"""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPO_APP = Path(__file__).resolve().parent.parent / "app"

AKAR = Path(tempfile.mkdtemp(prefix="pilun-login-pin-"))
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

PERSONEL = [
    {"id": "pengelola-uji", "unit": "", "peran": ["pengelola"],
     "email": "pengelola@contoh.id", "aktif": True},
    {"id": "kanit-uji", "unit": "Unit 1", "peran": ["kanit"],
     "email": "kanit@contoh.id", "aktif": True},
    {"id": "tanpa-pin", "unit": "Unit 1", "peran": ["penyidik"],
     "email": "tanpapi@contoh.id", "aktif": True},
    {"id": "nonaktif-uji", "unit": "Unit 1", "peran": ["penyidik"],
     "email": "nonaktif@contoh.id", "aktif": False},
    {"id": "kunci-uji", "unit": "Unit 1", "peran": ["penyidik"],
     "email": "kunci@contoh.id", "aktif": True},
]
for pid, pin in (("pengelola-uji", "123456"), ("kanit-uji", "112233"),
                 ("nonaktif-uji", "135790"), ("kunci-uji", "246810")):
    pilun_pin.tetapkan_pin(PERSONEL, pid, pin)
F_PERSONEL = DATA / "config" / "personel.json"
F_PERSONEL.write_text(json.dumps(PERSONEL, ensure_ascii=False), encoding="utf-8")
(APP / "config" / "lokal.json").write_text(json.dumps({
    "perkara_dir": str(DATA / "perkara"),
    "config_dir": str(DATA / "config"),
    "templates_dir": str(DATA / "templates")}, ensure_ascii=False), encoding="utf-8")

import ui  # noqa: E402

cek = {}
detail = {}


def catat(nama, ok, ket=""):
    cek[nama] = bool(ok)
    if ket:
        detail[nama] = ket


def masuk(klien, pid, pin):
    return klien.post("/login", data={"id": pid, "pin": pin})


def sesi(klien):
    with klien.session_transaction() as s:
        return dict(s)


# 1. Halaman login: formulir username + PIN, tanpa Google
k = ui.app.test_client()
r = k.get("/login")
b = r.get_data(as_text=True)
catat("hal_login_form_pin", r.status_code == 200 and 'name="id"' in b
      and 'name="pin"' in b and "Masuk dengan Google" not in b
      and "/login/google" not in b)

# 2. PIN salah -> pesan umum, tidak masuk
r = masuk(k, "kanit-uji", "999999")
b = r.get_data(as_text=True)
catat("pin_salah_generik", r.status_code == 200
      and "Nama pengguna atau PIN salah" in b and not sesi(k).get("id"))
catat("pin_salah_tetap_di_login", k.get("/").status_code == 302)

# 3. ID tak dikenal -> pesan umum yang sama
r = masuk(k, "hantu", "123456")
catat("id_tak_dikenal_generik", "Nama pengguna atau PIN salah" in r.get_data(as_text=True))

# 4. Akun tanpa PIN -> pesan khusus
r = masuk(k, "tanpa-pin", "123456")
catat("tanpa_pin_pesan_khusus", "PIN belum diatur" in r.get_data(as_text=True)
      and not sesi(k).get("id"))

# 5. Akun nonaktif ditolak walau PIN benar
r = masuk(k, "nonaktif-uji", "135790")
catat("nonaktif_ditolak", "Nama pengguna atau PIN salah" in r.get_data(as_text=True)
      and not sesi(k).get("id"))

# 6+7. PIN benar -> masuk; sesi berisi id + email DARI personel.json
r = masuk(k, "kanit-uji", "112233")
s = sesi(k)
catat("pin_benar_masuk", r.status_code == 302 and s.get("id") == "kanit-uji",
      f"status={r.status_code} sesi={s}")
catat("sesi_email_dari_personel", s.get("email") == "kanit@contoh.id", str(s))
catat("sesudah_masuk_daftar_200", k.get("/").status_code == 200)

# 8. Kunci sementara sesudah 5x gagal; PIN benar pun ditolak selama terkunci
k2 = ui.app.test_client()
for _ in range(5):
    masuk(k2, "kunci-uji", "000000")
r = masuk(k2, "kunci-uji", "246810")
catat("terkunci_sesudah_5_gagal", "Terlalu banyak percobaan" in r.get_data(as_text=True)
      and not sesi(k2).get("id"))
ui._KUNCI_LOGIN.clear()
r = masuk(k2, "kunci-uji", "246810")
catat("pulih_sesudah_kunci_dibersihkan", r.status_code == 302
      and sesi(k2).get("id") == "kunci-uji")

# 9. Pengelola menetapkan PIN orang lain lewat UI; hash tersimpan; bisa masuk
kp = ui.app.test_client()
masuk(kp, "pengelola-uji", "123456")
r = kp.post("/developer/pin", data={"id": "tanpa-pin", "pin": "445566", "pin2": "445566"})
tersimpan = {x["id"]: x for x in json.loads(F_PERSONEL.read_text(encoding="utf-8"))}
catat("pengelola_atur_pin_tersimpan", r.status_code == 302
      and str(tersimpan["tanpa-pin"].get("pin_hash", "")).startswith("pbkdf2_sha256$"),
      f"status={r.status_code}")
k3 = ui.app.test_client()
r = masuk(k3, "tanpa-pin", "445566")
catat("masuk_dengan_pin_dari_pengelola", r.status_code == 302
      and sesi(k3).get("email") == "tanpapi@contoh.id")

# 10. Bukan pengelola ditolak mengatur PIN; hash sasaran tidak berubah
hash_sebelum = tersimpan["kanit-uji"].get("pin_hash")
r = k.post("/developer/pin", data={"id": "kanit-uji", "pin": "777777", "pin2": "777777"})
tersimpan = {x["id"]: x for x in json.loads(F_PERSONEL.read_text(encoding="utf-8"))}
catat("nonpengelola_ditolak_atur_pin", r.status_code == 403
      and tersimpan["kanit-uji"].get("pin_hash") == hash_sebelum,
      f"status={r.status_code}")

# 11. Halaman developer memuat aksi Atur PIN tetapi hash tidak pernah tampil
r = kp.get("/developer")
b = r.get_data(as_text=True)
hashes = [x.get("pin_hash", "") for x in tersimpan.values() if x.get("pin_hash")]
catat("hal_developer_atur_pin_tanpa_hash", r.status_code == 200
      and "Atur PIN" in b and "pbkdf2" not in b
      and all(h not in b for h in hashes), f"status={r.status_code}")

# 12. Ganti PIN sendiri: PIN lama benar -> terganti; lama gagal, baru jalan
r = k.post("/pin", data={"pin_lama": "112233", "pin_baru": "654321", "pin_baru2": "654321"})
catat("ganti_pin_sendiri", "PIN berhasil diganti" in r.get_data(as_text=True))
k.get("/keluar")
r = masuk(k, "kanit-uji", "112233")
catat("pin_lama_tidak_berlaku", "Nama pengguna atau PIN salah" in r.get_data(as_text=True))
r = masuk(k, "kanit-uji", "654321")
catat("pin_baru_berlaku", r.status_code == 302 and sesi(k).get("id") == "kanit-uji")

# 13. Ganti PIN dengan PIN lama salah -> ditolak, PIN tidak berubah
r = k.post("/pin", data={"pin_lama": "111111", "pin_baru": "222222", "pin_baru2": "222222"})
catat("ganti_pin_lama_salah_ditolak", "PIN lama salah" in r.get_data(as_text=True))
k.get("/keluar")
r = masuk(k, "kanit-uji", "654321")
catat("pin_tidak_berubah_sesudah_gagal_ganti", r.status_code == 302)

print(json.dumps({"cek": cek, "detail": detail}, ensure_ascii=False))
