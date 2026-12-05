"""Backend baca Drive PILUN. Tidak menyimpan file, kredensial, atau token."""

import json


class GalatDrive(Exception):
    """Kontrak galat stabil untuk mesin Flask."""

    def __init__(self, kode, dapat_dicoba_ulang=False):
        self.kode = str(kode)
        self.dapat_dicoba_ulang = bool(dapat_dicoba_ulang)
        super().__init__(self.kode)


class GalatKredensial(GalatDrive):
    pass


class GalatAkses(GalatDrive):
    pass


class GalatSementara(GalatDrive):
    pass


class GalatJalur(GalatDrive):
    pass


class GalatIsi(GalatDrive):
    pass


_TIPE = {
    "KUNCI_BELUM_DIPASANG": GalatKredensial,
    "KUNCI_RUSAK": GalatKredensial,
    "AUTENTIKASI_GAGAL": GalatKredensial,
    "AKSES_DITOLAK": GalatAkses,
    "TLS_TIDAK_SAH": GalatAkses,
    "JARINGAN_TIDAK_TERSEDIA": GalatSementara,
    "LAYANAN_SEMENTARA": GalatSementara,
    "ROOT_TIDAK_TERSEDIA": GalatJalur,
    "TIDAK_DITEMUKAN": GalatJalur,
    "JALUR_TIDAK_SAH": GalatJalur,
    "NAMA_AMBIGU": GalatJalur,
    "TIPE_TIDAK_DIDUKUNG": GalatIsi,
    "MELEBIHI_BATAS": GalatIsi,
    "FORMAT_TIDAK_SAH": GalatIsi,
    "RESPONS_TIDAK_SAH": GalatIsi,
}


def _bridge():
    from java import jclass

    return jclass("id.pilun.app.PilunDriveBridge")


def _jalur(rel):
    if not isinstance(rel, str):
        raise GalatJalur("JALUR_TIDAK_SAH")
    return rel


def _sukses(hasil):
    if hasil.getBerhasil():
        return hasil
    kode = str(hasil.getKodeGalat())
    tipe = _TIPE.get(kode)
    if tipe is None:
        raise GalatIsi("RESPONS_TIDAK_SAH")
    raise tipe(kode, hasil.getDapatDicobaUlang())


def daftar(rel=""):
    """Daftar anak langsung; tidak menjanjikan urutan tampilan tertentu."""
    hasil = _sukses(_bridge().daftar(_jalur(rel)))
    rows = hasil.getEntri()
    if rows is None:
        raise GalatIsi("RESPONS_TIDAK_SAH")
    entri = []
    for i in range(rows.size()):
        row = rows.get(i)
        size = row.getUkuran()
        entri.append({
            "nama": str(row.getNama()),
            "jenis": str(row.getJenis().name()),
            "mime": str(row.getMime()),
            "ukuran": None if size is None else int(size),
        })
    return entri


def baca_bytes(rel):
    """Byte berkas apa adanya, termasuk berkas kosong dan dokumen biner."""
    hasil = _sukses(_bridge().bacaBytes(_jalur(rel)))
    isi = hasil.getIsi()
    if isi is None:
        raise GalatIsi("RESPONS_TIDAK_SAH")
    # Buffer protocol Chaquopy: pertahankan pola bit jbyte, termasuk 0x80..0xff.
    return memoryview(isi).tobytes()


def _konstanta_tidak_sah(_):
    # json.loads Python menerima NaN/Infinity secara default; itu bukan JSON.
    raise ValueError()


def baca_json(rel):
    """Baca JSON UTF-8; terima juga BOM UTF-8 pada awal dokumen."""
    raw = baca_bytes(rel)
    try:
        return json.loads(raw.decode("utf-8-sig"), parse_constant=_konstanta_tidak_sah)
    except (ValueError, RecursionError):
        pass
    # Raise di luar except agar exception decoder yang menyimpan dokumen
    # tidak dirantai sebagai konteks galat yang melintasi batas aplikasi.
    raise GalatIsi("FORMAT_TIDAK_SAH")
