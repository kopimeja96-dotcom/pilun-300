# pengaturan.py - pembaca pengaturan PILUN (satu pintu untuk semua path).
#
# SELALU LOKAL (dibaca dari E:\PILUN\config, tidak ikut Drive):
#   config.json  = pengaturan dasar
#   lokal.json   = opsional, per laptop; kuncinya menimpa config.json
#   saya.json    = identitas laptop ini (dibaca ui.py langsung)
#
# Kunci yang dapat ditimpa lewat lokal.json:
#   perkara_dir   -> folder perkara            (default: "perkara")
#   config_dir    -> folder personel.json, kerangka_perkara.json, dokumen.json, dll.
#                                              (default: E:\PILUN\config)
#   templates_dir -> folder 17 template .docx  (default: E:\PILUN\templates)
#   personel      -> path personel.json khusus (default: config_dir\personel.json)
#
# Contoh lokal.json untuk laptop yang memakai Drive:
#   {"perkara_dir":   "G:\\My Drive\\PILUN_DATA\\perkara",
#    "config_dir":    "G:\\My Drive\\PILUN_DATA\\config",
#    "templates_dir": "G:\\My Drive\\PILUN_DATA\\templates"}
#
# Tanpa lokal.json semua berjalan seperti semula.
import json
from pathlib import Path

import letak; AKAR = Path(__file__).resolve().parent
LOKAL_CFG = letak.DATA / "config"          # config.json, lokal.json, saya.json selalu di sini

def _muat(f):
    try:
        return json.load(open(f, encoding="utf-8"))
    except FileNotFoundError:
        return {}

def config():
    c = _muat(LOKAL_CFG / "config.json")
    c.update(_muat(LOKAL_CFG / "lokal.json"))
    return c

def perkara_dir():
    return config().get("perkara_dir", "perkara")

def config_dir():
    p = config().get("config_dir")
    return Path(p) if p else LOKAL_CFG

def templates_dir():
    p = config().get("templates_dir")
    return Path(p) if p else AKAR / "templates"

def path_personel():
    p = config().get("personel")
    return Path(p) if p else config_dir() / "personel.json"

def personel():
    try:
        return json.load(open(path_personel(), encoding="utf-8"))
    except Exception:
        return []

# Nama lama, dipertahankan agar kode yang masih memakainya tidak rusak.
CFG_DIR = LOKAL_CFG