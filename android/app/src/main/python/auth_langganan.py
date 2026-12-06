"""Sisi baca/verifikasi langganan laptop; tanpa penerbitan atau kunci privat."""

import base64
import datetime
import json
import re

from auth_personel import GalatAuth, galat_drive

PUBLIK = "i1NSwzuqO/SGpSRrKNk1tWujzU0JW1du50sBrPjcR1E="
SELALU_AKTIF = {"pengelola", "kasat", "kbo", "kanit", "operator"}


def _nama(sid):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(sid)) + ".json"

def jalur(sid):
    return "config/langganan/aktif/" + _nama(sid)


def _pesan(c):
    return json.dumps(
        ["PILUN-LANGGANAN-1", str(c.get("id", "")),
         str(c.get("email", "")), str(c.get("sampai", "")),
         str(c.get("dibuat", ""))],
        separators=(",", ":"),
    ).encode("utf-8")


def nilai(c, sid, email, hari_ini=None, *, publik=PUBLIK):
    """Kontrak laptop: (aktif, sampai, keterangan).
    
    publik dapat diinjeksi oleh tes Python; entrypoint HP tidak mengeksposnya.
    """
    hari_ini = hari_ini or datetime.date.today()
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PublicKey,
        )
        Ed25519PublicKey.from_public_bytes(base64.b64decode(publik)).verify(
            base64.b64decode(c["ttd"]), _pesan(c))
    except Exception:
        return False, "", "catatan langganan tidak sah"
    if c.get("id") != sid or str(c.get("email", "")).lower() != str(email).lower():
        return False, "", "catatan langganan bukan untuk akun ini"
    try:
        sampai = datetime.date.fromisoformat(c["sampai"])
    except Exception:
        return False, "", "tanggal langganan rusak"
    if hari_ini > sampai:
        return False, c["sampai"], "langganan berakhir " + c["sampai"]
    return True, c["sampai"], ""


def status(sid, email, peran, hari_ini=None, *, publik=PUBLIK):
    """Baca Drive saja; galat transport bukan kegagalan kredensial."""
    if set(peran or []) & SELALU_AKTIF:
        return True, "", "aktif karena peran"
    gagal = None
    try:
        import drive_baca
        catatan = drive_baca.baca_json(jalur(sid))
    except Exception as exc:
        gagal = galat_drive(exc)
    if gagal is not None:
        if gagal.kode == "TIDAK_DITEMUKAN":
            return False, "", "belum ada langganan"
        if gagal.kode in {"FORMAT_TIDAK_SAH", "TIPE_TIDAK_DIDUKUNG"}:
            return False, "", "catatan langganan tidak terbaca"
        raise GalatAuth(gagal.kode, gagal.dapat_dicoba_ulang)
    return nilai(catatan, sid, email, hari_ini, publik=publik)
