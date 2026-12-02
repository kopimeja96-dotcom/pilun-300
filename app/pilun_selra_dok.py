# pilun_selra_dok.py - Dokumen SELRA aplikasi 300 (v0.3.0-uji).
# Satu kerangka template untuk semua penyelesaian; yang berbeda hanya ALASAN.
# Pasangan template mengikuti tahap perkara: lidik -> Henti Lidik, sidik -> Henti Sidik (SP3).
# Keputusan developer 2 Des 2026 (12 butir) — lihat docs/SELRA-DOKUMEN.md.
# Logika murni di modul ini; route UI ada di ui.py (rute /selra).
import copy
import zipfile
from pathlib import Path

from lxml import etree


class Tolak(Exception):
    pass


# kode -> teks alasan. 1-9 penghentian, 10 peningkatan (Naik LP).
ALASAN = [
    {"kode": 1, "teks": "bukan merupakan tindak pidana", "hasil": "henti"},
    {"kode": 2, "teks": "tidak terdapat cukup alat bukti", "hasil": "henti"},
    {"kode": 3, "teks": "terdapat putusan pengadilan yang telah memperoleh kekuatan hukum tetap terhadap tersangka atas perkara yang sama", "hasil": "henti"},
    {"kode": 4, "teks": "kedaluarsa", "hasil": "henti"},
    {"kode": 5, "teks": "ditariknya pengaduan pada tindak pidana aduan", "hasil": "henti"},
    {"kode": 6, "teks": "tercapainya penyelesaian perkara melalui mekanisme keadilan restoratif", "hasil": "rj"},
    {"kode": 7, "teks": "tersangka meninggal dunia", "hasil": "henti"},
    {"kode": 8, "teks": "dihentikan demi hukum", "hasil": "henti"},
    {"kode": 9, "teks": "Lain-lain (tulis manual)", "hasil": "henti"},
    {"kode": 10, "teks": "Naik LP — ditingkatkan ke penyidikan", "hasil": "naik"},
]
FRASA_NAIK = ("disimpulkan bahwa peristiwa yang dilaporkan merupakan tindak pidana, "
              "sehingga status penanganan ditingkatkan dari tahap penyelidikan ke tahap "
              "penyidikan dan terhadap pengaduan tersebut dibuatkan Laporan Polisi.")
ALASAN_BAKU_LIDIK = "bukan merupakan tindak pidana"   # alasan contoh yang tertanam di template lidik

PASANGAN = {"lidik": ("sp_henti_lidik", "tap_henti_lidik"),
            "sidik": ("sp_henti_sidik", "tap_henti_sidik")}
TEMPLATE = {"lidik": ("SP HENTI LIDIK.docx", "S. TAP HENTI LIDIK.docx"),
            "sidik": ("SP HENTI SIDIK.docx", "S. TAP HENTI SIDIK.docx")}
NAMA_DOK = {"sp_henti_lidik": "SP Henti Lidik", "tap_henti_lidik": "S.Tap Henti Lidik",
            "sp_henti_sidik": "SP Henti Sidik", "tap_henti_sidik": "S.Tap Henti Sidik"}
TAHAP_FOLDER = {"lidik": "01 Lidik", "sidik": "02 Sidik"}
STATUS_SELESAI_SELRA = ("henti_lidik", "sp3", "rj", "naik LP")


def alasan(kode):
    a = next((x for x in ALASAN if x["kode"] == kode), None)
    if a is None:
        raise Tolak("alasan tidak dikenal: %r" % (kode,))
    return a


def frasa_naik(konteks):
    """Kalimat kesimpulan Naik LP utuh; konteks = awalan gelar perkara dari formulir."""
    k = str(konteks or "").strip()
    return ((k + " ") if k else "") + FRASA_NAIK


def tahap_dari(P):
    """Tahap dokumen dari status perkara berjalan: sidik/tersangka/tahap2 -> 'sidik'."""
    st = str(((P or {}).get("kelola") or {}).get("status") or "").strip().lower()
    return "sidik" if st in ("sidik", "tersangka", "pemberkasan", "tahap2", "sp3") else "lidik"


def status_hasil(kode, tahap):
    h = alasan(kode)["hasil"]
    if h == "naik":
        return "naik LP"
    if h == "rj":
        return "rj"
    return "sp3" if tahap == "sidik" else "henti_lidik"


def pasangan(tahap):
    return PASANGAN[tahap]


def template_pasangan(tahap):
    return TEMPLATE[tahap]


def nomor_sp(tahap, no, bulan, tahun):
    pola = "SP. Henti.Sidik/%s/%s/%s/Reskrim" if tahap == "sidik" else "SPPP/Henti.Lidik/%s/%s/%s/Reskrim"
    return pola % (no, bulan, tahun)


def nomor_tap(tahap, no, bulan, tahun):
    pola = "S.Tap/Henti.Sidik/%s/%s/%s/Reskrim" if tahap == "sidik" else "S.Tap/Henti.Lidik/%s.A/%s/%s/Reskrim"
    return pola % (no, bulan, tahun)


def wajib_dokumen(P):
    """Keputusan 11: perkara input aplikasi wajib ber-dokumen SELRA; arsip spreadsheet tidak."""
    return not (P or {}).get("arsip")


def siapkan_isian(P, kode, isian):
    """Tulis nomor/tanggal/alasan ke data perkara (kunci yang sama dengan dokumen lain).
    -> tahap yang terpilih otomatis. isian: {no_sp, no_tap, tanggal, alasan_manual, konteks_gelar}."""
    a = alasan(kode)
    tahap = tahap_dari(P)
    kunci = {"lidik": ("sp_henti_lidik", "tap_henti_lidik"),
             "sidik": ("sp_henti_sidik", "tap_henti_sidik")}[tahap]
    nom = P.setdefault("nomor", {})
    tgl = P.setdefault("tanggal", {})
    if isian.get("no_sp"):
        nom[kunci[0]] = str(isian["no_sp"]).strip()
    if isian.get("no_tap"):
        nom[kunci[1]] = str(isian["no_tap"]).strip()
    if isian.get("tanggal"):
        tgl[kunci[0]] = str(isian["tanggal"]).strip()
        tgl[kunci[1]] = str(isian["tanggal"]).strip()
    teks = str(isian.get("alasan_manual") or "").strip() if kode == 9 else a["teks"]
    P.setdefault("perkara", {})["alasan_penghentian"] = teks
    return tahap


def terapkan(P, kode, oleh, waktu):
    """Status otomatis berubah (keputusan 6); keadaan sebelum dicatat untuk pembatalan."""
    tahap = tahap_dari(P)
    baru = status_hasil(kode, tahap)
    K = P.setdefault("kelola", {})
    rec = {"aktif": True, "kode_alasan": kode, "alasan_teks": alasan(kode)["teks"],
           "tahap": tahap, "status_sebelum": K.get("status", ""), "status_sesudah": baru,
           "oleh": oleh, "waktu": waktu}
    if kode == 10:
        rec["kesimpulan"] = P.get("selra_kesimpulan", "")
    P["selra"] = rec
    K["status"] = baru
    return rec


def batalkan(P, oleh, waktu):
    """Keputusan 10: dokumen dibatalkan -> status ikut kembali seperti sebelum dibuat."""
    rec = (P or {}).get("selra") or {}
    if not rec.get("aktif"):
        raise Tolak("tidak ada dokumen SELRA aktif yang bisa dibatalkan")
    P["kelola"]["status"] = rec.get("status_sebelum", "")
    rec["aktif"] = False
    rec["dibatalkan_oleh"] = oleh
    rec["dibatalkan_waktu"] = waktu
    return rec


def _ganti_teks_docx(path, lama, baru):
    """Ganti teks di dalam <w:t> word/document.xml (pola rewrite_docx mesin.py, mandiri)."""
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        data = {i.filename: z.read(i.filename) for i in infos}
    root = etree.fromstring(data["word/document.xml"])
    ubah = 0
    for p in root.iter(W + "p"):
        ts = list(p.iter(W + "t"))
        gabung = "".join(t.text or "" for t in ts)
        if lama in gabung:
            ts[0].text = gabung.replace(lama, baru)
            for t in ts[1:]:
                t.text = ""
            ubah += 1
    if not ubah:
        return 0
    data["word/document.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    tmp = Path(str(path) + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for i in infos:
            z.writestr(i, data[i.filename])
    tmp.replace(path)
    return ubah


def buat_dokumen(P, folder, kode, isian, tpl_dir, personel):
    """Render pasangan dokumen SELRA ke folder perkara. -> {berkas: [...], kesimpulan: str|None}.
    Opsi 10 (Naik LP): tanpa berkas Word — hasilnya perubahan status + frasa kesimpulan tercatat."""
    a = alasan(kode)
    tahap = siapkan_isian(P, kode, isian)
    if kode == 10:
        P["selra_kesimpulan"] = frasa_naik(isian.get("konteks_gelar"))
        return {"berkas": [], "kesimpulan": P["selra_kesimpulan"]}
    import mesin  # impor malas: mesin menarik konfigurasi aplikasi
    from docxtpl import DocxTemplate, Listing
    from jinja2 import Environment
    tanggal = str(isian.get("tanggal") or "")
    log = []
    try:
        tur = mesin.cfg("turunan.json")
    except Exception:
        tur = {}
    ctx = mesin.turunan(mesin.bangun_ctx(P, personel, tanggal, log), tur)
    env = Environment(autoescape=True)
    tujuan = Path(folder) / TAHAP_FOLDER[tahap]
    tujuan.mkdir(parents=True, exist_ok=True)
    berkas = []
    for dok_id, nama_tpl in zip(pasangan(tahap), template_pasangan(tahap)):
        tpl_path = Path(tpl_dir) / nama_tpl
        if not tpl_path.exists():
            raise Tolak("template tidak ada: %s" % tpl_path)
        dok = {"id": dok_id, "nama": NAMA_DOK[dok_id], "nomor": {}}
        ph = mesin.placeholders(tpl_path)
        mesin.lengkapi_untuk_dok(ctx, ph, dok, P.get("nomor", {}))
        ctx2 = {k: (Listing(v) if isinstance(v, str) and "\n" in v else v) for k, v in ctx.items()}
        tpl = DocxTemplate(str(tpl_path))
        tpl.render(ctx2, env)
        out = tujuan / (NAMA_DOK[dok_id] + ".docx")
        v = 1
        while out.exists():
            v += 1
            out = tujuan / ("%s v%d.docx" % (NAMA_DOK[dok_id], v))
        tpl.save(str(out))
        if tahap == "lidik" and a["teks"] != ALASAN_BAKU_LIDIK:
            # Template lidik membawa alasan contoh tertanam (belum ber-placeholder seperti sidik);
            # alasan terpilih disisipkan pada posisi yang sama, susunan tidak berubah.
            _ganti_teks_docx(out, ALASAN_BAKU_LIDIK, str(P["perkara"].get("alasan_penghentian") or a["teks"]))
        berkas.append(str(out))
    return {"berkas": berkas, "kesimpulan": None}
