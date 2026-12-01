"""Penentu letak PILUN.

PROGRAM : folder kode dan bahan program (hanya dibaca).
DATA    : folder data lokal yang ditulisi (lokal, config).
Dijalankan lewat Python : DATA sama dengan PROGRAM.
Sudah berupa installer  : DATA = %LOCALAPPDATA%/PILUN.
"""
import os, sys
from pathlib import Path

PROGRAM = Path(__file__).resolve().parent
BEKU = bool(getattr(sys, "frozen", False))

def _data():
    if not BEKU:
        return PROGRAM
    dasar = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    d = Path(dasar) / "PILUN"
    (d / "lokal" / "tmp").mkdir(parents=True, exist_ok=True)
    (d / "config").mkdir(parents=True, exist_ok=True)
    return d

DATA = _data()
