"""atur_pin_awal.py - tetapkan PIN PERTAMA akun pengelola (bootstrap).

Sejak v0.4.0-uji aplikasi masuk dengan username + PIN (bukan Google).
Pemasangan lama yang memperbarui ke v0.4.0-uji belum punya satu pun PIN
di personel.json, jadi belum ada yang bisa masuk. Perkakas konsol ini
menetapkan PIN pertama — hanya untuk akun ber-peran pengelola, dan
hanya bila akun itu BELUM punya PIN. Akun yang sudah ber-PIN DITOLAK:
penetapan/reset berikutnya adalah ranah pengelola lewat halaman
Developer di aplikasi.

Jalankan dari folder aplikasi terpasang:
  python atur_pin_awal.py
personel.json dibaca lewat pengaturan (lokal.json menunjuk config Drive).
Kode keluar: 0 = tersimpan | 1 = ditolak/tidak sama | 2 = berkas tak terbaca.
"""
import getpass
import json
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pengaturan  # noqa: E402
import pilun_pin  # noqa: E402


def calon_pengelola(daftar):
    """Entri personel ber-peran pengelola."""
    return [x for x in daftar
            if isinstance(x, dict) and "pengelola" in (x.get("peran") or [])]


def perlu_bootstrap(daftar):
    """True bila belum ada satu pun akun yang punya PIN."""
    return not any(pilun_pin.akun_punya_pin(x)
                   for x in daftar if isinstance(x, dict))


def tetapkan_pin_pertama(daftar, pid, pin):
    """Set pin_hash akun pengelola pid yang belum ber-PIN (mutasi daftar).
    ValueError bila: id tidak ada, bukan pengelola, atau sudah punya PIN."""
    org = next((x for x in daftar
                if isinstance(x, dict) and x.get("id") == pid), None)
    if org is None:
        raise ValueError(f"'{pid}' tidak ada di personel.json")
    if "pengelola" not in (org.get("peran") or []):
        raise ValueError(f"'{pid}' bukan akun pengelola; PIN pertama "
                         "hanya untuk akun pengelola")
    if pilun_pin.akun_punya_pin(org):
        raise ValueError(f"'{pid}' sudah punya PIN — penetapan ulang "
                         "lewat halaman Developer di aplikasi")
    pilun_pin.tetapkan_pin(daftar, pid, pin)
    return org


def simpan(path, daftar):
    """Tulis personel.json dengan cadangan .bak bertanggal (meniru
    ui._simpan_personel). Mengembalikan nama berkas cadangan."""
    path = Path(path)
    bak = path.with_name(path.name + ".bak_" + time.strftime("%Y%m%d_%H%M%S"))
    if path.exists():
        shutil.copy2(path, bak)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(daftar, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    json.loads(tmp.read_text(encoding="utf-8"))   # validasi JSON sah
    os.replace(tmp, path)
    return bak.name if bak.exists() else ""


def main(argv=None, path=None, input_fn=input, pin_fn=None, out=print):
    pin_fn = pin_fn or getpass.getpass
    path = Path(path) if path else pengaturan.path_personel()
    try:
        daftar = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        out(f"personel.json tidak terbaca di {path}. Jalankan wizard atau "
            "launcher dulu agar config/lokal.json menunjuk folder config Drive.")
        return 2
    if not isinstance(daftar, list) or not daftar:
        out("personel.json kosong atau bentuknya salah.")
        return 2
    out("Daftar akun di personel.json:")
    for x in daftar:
        status = "sudah punya PIN" if pilun_pin.akun_punya_pin(x) else "belum punya PIN"
        peran = ", ".join(x.get("peran") or [])
        out(f"  - {x.get('id')} · {x.get('nama', '')} · peran: {peran} · {status}")
    pid = input_fn("ID akun pengelola yang akan diberi PIN pertama: ").strip()
    pin1 = pin_fn("PIN baru (4-8 digit, tidak tampil): ")
    pin2 = pin_fn("Ulangi PIN: ")
    if str(pin1).strip() != str(pin2).strip():
        out("PIN dan ulangannya tidak sama. Tidak ada yang disimpan.")
        return 1
    try:
        tetapkan_pin_pertama(daftar, pid, str(pin1).strip())
    except ValueError as e:
        out(f"Ditolak: {e}")
        return 1
    bak = simpan(path, daftar)
    out(f"PIN pertama untuk {pid} tersimpan di {path} (cadangan: {bak}).")
    out("Penetapan/reset PIN berikutnya lewat halaman Developer di aplikasi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
