"""cari_drive.py - pencarian folder data PILUN di folder Drive for Desktop.

Modul BARU untuk paket Aplikasi 300 (kode lama tidak diubah).
Folder data PILUN yang sah menurut struktur yang dipakai kode lama:
  <PILUN>/perkara/            (diindeks indeks.py, ditulis ui.py/mesin.py)
  <PILUN>/config/             (dokumen.json + kerangka_perkara.json wajib terbaca
                               saat ui.py mulai; personel.json juga di sini)
  <PILUN>/templates/          (templat .docx)

Hasil pencarian diturunkan menjadi 3 kunci config/lokal.json persis format lama:
  perkara_dir, config_dir, templates_dir  (lihat pengaturan.py).
"""
import json
import os
from pathlib import Path

KUNCI = ("perkara_dir", "config_dir", "templates_dir")
SUB_WAJIB = ("perkara", "config", "templates")
BERKAS_CONFIG_WAJIB = ("dokumen.json", "kerangka_perkara.json")


def validasi_folder_pilun(folder):
    """True bila folder punya struktur folder data PILUN yang terbukti dipakai kode."""
    folder = Path(folder)
    if not folder.is_dir():
        return False
    for sub in SUB_WAJIB:
        if not (folder / sub).is_dir() or not os.access(folder / sub, os.R_OK):
            return False
    for berkas in BERKAS_CONFIG_WAJIB:
        if not (folder / "config" / berkas).is_file():
            return False
    return True


def turunkan_path(folder):
    """Turunkan 3 path lokal.json dari folder PILUN terpilih."""
    folder = Path(folder)
    return {
        "perkara_dir": str(folder / "perkara"),
        "config_dir": str(folder / "config"),
        "templates_dir": str(folder / "templates"),
    }


def tulis_lokal_json(tujuan, folder):
    """Tulis config/lokal.json dalam format lama (JSON, 3 kunci string),
    secara ATOMIK: tulis berkas sementara di folder yang sama lalu ganti,
    agar lokal.json tidak pernah terbaca setengah tertulis."""
    tujuan = Path(tujuan)
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    data = turunkan_path(folder)
    sementara = tujuan.with_name(tujuan.name + ".tmp-tulis")
    sementara.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")
    os.replace(sementara, tujuan)
    return data


def baca_lokal_json(path):
    """Baca lokal.json; berkas hilang/rusak -> {} (meniru _muat di pengaturan.py)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _folder_dari_lokal(lokal):
    """Folder PILUN induk dari lokal.json: induk bersama ketiga path, bila sah."""
    try:
        induk = {str(Path(lokal[k]).parent) for k in KUNCI}
    except Exception:
        return None
    if len(induk) != 1:
        return None
    return Path(induk.pop())


def kandidat_bawaan(environ=None):
    """Kandidat lokasi Drive for Desktop (Windows). Kosong di sistem non-Windows
    selain pola berbasis USERPROFILE."""
    environ = os.environ if environ is None else environ
    hasil = []
    if os.name == "nt":
        for huruf in "DEFGHIJKLMNOPQRSTUVWXYZC":
            for pola in (rf"{huruf}:\My Drive\PILUN", rf"{huruf}:\Google Drive\PILUN",
                         rf"{huruf}:\PILUN"):
                hasil.append(Path(pola))
    profil = environ.get("USERPROFILE")
    if profil:
        for pola in (r"Google Drive\PILUN", r"My Drive\PILUN",
                     r"Google Drive\My Drive\PILUN"):
            hasil.append(Path(profil) / pola)
    return hasil


def cari_folder_pilun(lokal_path=None, kandidat=None, environ=None):
    """Urutan: (1) lokasi tersimpan di lokal.json & masih valid,
    (2) kandidat lokasi Drive for Desktop pertama yang valid.
    Mengembalikan Path folder PILUN atau None."""
    if lokal_path is not None:
        lokal = baca_lokal_json(lokal_path)
        folder = _folder_dari_lokal(lokal)
        if folder is not None and validasi_folder_pilun(folder):
            return folder
    daftar = kandidat_bawaan(environ) if kandidat is None else kandidat
    for calon in daftar:
        if validasi_folder_pilun(calon):
            return Path(calon)
    return None
