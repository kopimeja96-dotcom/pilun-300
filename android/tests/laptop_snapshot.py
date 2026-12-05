"""Pembanding lokal untuk pohon sintetis; tidak membaca pengaturan pengguna."""

import json
import sys
from pathlib import Path

# app/penyimpanan.py mengimpor modul sejawatnya (pengaturan) secara mutlak,
# jadi direktori app/ repo harus ada di sys.path sebelum impor di bawah.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))

from app.penyimpanan import PembacaLokal

def snapshot(base):
    # Area ditunjuk eksplisit ke fixture, bukan dari_pengaturan() produksi.
    config = PembacaLokal(base)
    templates = PembacaLokal(base / "template")
    lama = PembacaLokal(base / "data lama")
    return {
        "perkara": sorted(p.name for p in (base / "perkara").iterdir() if p.is_dir()),
        "template": templates.baca("contoh.docx"),
        "config": json.loads(config.baca("config.json").decode("utf-8")),
        "lama": lama.baca("Arsip 'A.bin"),
    }
