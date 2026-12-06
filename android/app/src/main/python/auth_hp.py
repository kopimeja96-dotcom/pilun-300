"""Entrypoint HP; tidak menyimpan sesi, PIN, atau penghitung percobaan."""

import hmac

import auth_langganan
import auth_personel
import pilun_pin


def _hasil(kode, autentikasi=False, akses=False, orang=None, penanda="",
        sampai="", ket="", ulang=False):
    return {
        "kode": kode,
        "autentikasi": bool(autentikasi),
        "akses": bool(akses),
        "identitas": orang,
        "validasi_pin": penanda,
        "sampai": sampai,
        "ket": ket,
        "dapat_dicoba_ulang": bool(ulang),
    }


def _galat(exc):
    return _hasil(exc.kode, ulang=exc.dapat_dicoba_ulang)


def _langganan(orang, penanda):
    try:
        aktif, sampai, ket = auth_langganan.status(
            orang["id"], orang["email"], orang["peran"])
    except auth_personel.GalatAuth as exc:
        return _hasil(
            exc.kode, autentikasi=True, orang=orang, penanda=penanda,
            ulang=exc.dapat_dicoba_ulang)
    return _hasil(
        "OK" if aktif else "LANGGANAN_DITOLAK",
        autentikasi=True, akses=aktif, orang=orang,
        penanda=penanda, sampai=sampai, ket=ket)


def login(username, pin):
    """Input tidak sah tidak memicu Drive; limiter dimiliki Kotlin."""
    if not isinstance(username, str) or not username.strip():
        return _hasil("INPUT_TIDAK_SAH")
    if not pilun_pin.sah_pin(pin):
        return _hasil("INPUT_TIDAK_SAH")
    try:
        data = auth_personel.baca_personel()
        orang = auth_personel.periksa(data, username, pin)
    except auth_personel.GalatAuth as exc:
        return _galat(exc)
    if orang is None:
        return _hasil("KREDENSIAL_DITOLAK", ket="username atau PIN tidak sah")
    sumber = auth_personel.cari(data, username)
    return _langganan(orang, sumber["pin_hash"])


def revalidasi(identitas, validasi_pin):
    """Kotlin memeriksa umur sesi dan generasi sebelum memakai hasil ini."""
    if not isinstance(identitas, dict):
        return _hasil("SESI_DIBATALKAN")
    pid = identitas.get("id")
    if not isinstance(pid, str) or not isinstance(validasi_pin, str):
        return _hasil("SESI_DIBATALKAN")
    if not validasi_pin:
        return _hasil("SESI_DIBATALKAN")
    try:
        data = auth_personel.baca_personel()
    except auth_personel.GalatAuth as exc:
        return _galat(exc)
    sumber = auth_personel.cari(data, pid)
    if sumber is None or not auth_personel._aktif(sumber):
        return _hasil("SESI_DIBATALKAN")
    sekarang = sumber.get("pin_hash") or ""
    if not hmac.compare_digest(
            sekarang.encode("utf-8"), validasi_pin.encode("utf-8")):
        return _hasil("SESI_DIBATALKAN")
    orang = auth_personel.identitas(sumber)
    return _langganan(orang, sekarang)
