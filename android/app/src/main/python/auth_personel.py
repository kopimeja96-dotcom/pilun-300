"""Pembacaan personel dan verifikasi PIN HP; tanpa mutasi Drive."""

import pilun_pin

JALUR_PERSONEL = "config/personel.json"
KODE_DRIVE = frozenset({
    "LAYANAN_SEMENTARA", "JARINGAN_TIDAK_TERSEDIA",
    "AKSES_DITOLAK", "TIDAK_DITEMUKAN", "KUNCI_RUSAK",
    "KUNCI_BELUM_DIPASANG", "NAMA_AMBIGU", "FORMAT_TIDAK_SAH",
    "TIPE_TIDAK_DIDUKUNG",
})


class GalatAuth(Exception):
    """Galat tersanitasi; tidak membawa exception atau dokumen asal."""

    def __init__(self, kode, dapat_dicoba_ulang=False):
        self.kode = kode
        self.dapat_dicoba_ulang = bool(dapat_dicoba_ulang)
        super().__init__(kode)


def galat_drive(exc):
    kode = getattr(exc, "kode", "")
    if not isinstance(kode, str) or kode not in KODE_DRIVE:
        kode = "DRIVE_GAGAL"
    ulang = kode in {"LAYANAN_SEMENTARA", "JARINGAN_TIDAK_TERSEDIA"}
    return GalatAuth(kode, ulang)


def _aktif(x):
    v = x.get("aktif", True)
    return not (v is False or str(v).strip().lower() in
            ("false", "0", "tidak", "nonaktif"))


def _email(x):
    return str(x.get("email") or "").strip().lower()


def validasi_personel(data):
    """Tolak struktur ambigu; field opsional mengikuti default helper UI."""
    if not isinstance(data, list):
        raise GalatAuth("PERSONEL_TIDAK_SAH")
    ids = set()
    for orang in data:
        if not isinstance(orang, dict):
            raise GalatAuth("PERSONEL_TIDAK_SAH")
        pid = orang.get("id")
        if not isinstance(pid, str) or not pid.strip() or pid in ids:
            raise GalatAuth("PERSONEL_TIDAK_SAH")
        ids.add(pid)
        if not isinstance(orang.get("unit", ""), str):
            raise GalatAuth("PERSONEL_TIDAK_SAH")
        peran = orang.get("peran", [])
        if not isinstance(peran, list) or any(
            not isinstance(p, str) for p in peran):
            raise GalatAuth("PERSONEL_TIDAK_SAH")
        if orang.get("email") is not None and not isinstance(
            orang["email"], str):
            raise GalatAuth("PERSONEL_TIDAK_SAH")
        if orang.get("pin_hash") is not None and not isinstance(
            orang["pin_hash"], str):
            raise GalatAuth("PERSONEL_TIDAK_SAH")
    return data


def baca_personel():
    """Dipanggil pada utas pekerja; impor Drive ditunda sampai diperlukan."""
    gagal = None
    try:
        import drive_baca
        data = drive_baca.baca_json(JALUR_PERSONEL)
    except Exception as exc:
        gagal = galat_drive(exc)
    if gagal is not None:
        raise gagal
    return validasi_personel(data)


def cari(personel, pid):
    """Pencocokan ID persis, tanpa strip/case folding."""
    return next((x for x in personel if x.get("id") == pid), None)


def identitas(orang):
    return {
        "id": orang["id"],
        "unit": orang.get("unit", ""),
        "peran": list(orang.get("peran", [])),
        "email": _email(orang),
        "ok": True,
        "ket": "",
    }


def periksa(personel, pid, pin):
    """Identitas bila sah, None untuk seluruh penolakan kredensial."""
    validasi_personel(personel)
    if not isinstance(pid, str) or not pid.strip():
        return None
    if not pilun_pin.sah_pin(pin):
        return None
    orang = cari(personel, pid)
    if orang is None or not _aktif(orang):
        return None
    if not pilun_pin.cocok(orang, pin):
        return None
    return identitas(orang)
