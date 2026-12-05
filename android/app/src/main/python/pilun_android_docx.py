"""Pembuat bukti DOCX untuk gerbang Fitur 3 versi HP PILUN."""

from pathlib import Path

from docx import Document


def buat_bukti(tujuan, penanda: str) -> Path:
    penanda = str(penanda).strip()
    if not penanda:
        raise ValueError("Penanda bukti tidak boleh kosong.")

    tujuan = Path(tujuan)
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    dokumen = Document()
    dokumen.add_heading("Bukti DOCX PILUN", level=1)
    dokumen.add_paragraph(penanda)
    dokumen.save(tujuan)
    return tujuan
