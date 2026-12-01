# pilun_lama_tulis.py - Langkah K200 (23 Nov 2026): tombol penyelesaian arsip (HL, Naik LP, RJ)
# yang menulis ke Google Sheets. Sasaran hanya spreadsheet di config\google_sheets_uji.txt dan
# hanya bila judulnya memuat "SALINAN UJI".
# Pakai:  python pilun_lama_tulis.py uji | pasang | periksa | kembalikan
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode, urlparse

try:
    from flask import abort, redirect, render_template_string, request
except Exception:
    abort = redirect = render_template_string = request = None

import pilun_lama as L

AKAR = Path(r"E:\PILUN")
KUNCI = AKAR / "config" / "google_sheets_kunci.json"
SASARAN = AKAR / "config" / "google_sheets_uji.txt"
# Langkah K202 (23 Nov 2026): bila berkas ini ada, sasarannya spreadsheet asli. Hapus berkasnya untuk kembali ke salinan uji.
SASARAN_ASLI = AKAR / "config" / "google_sheets_asli.txt"
CATATAN = AKAR / "lokal" / "tulis_sheets.jsonl"
WAJIB_JUDUL = "SALINAN UJI"
TEKS = {"hl": "HL", "naik": "NAIK LP", "rj": "RJ"}
NAMA = {"hl": "Henti Lidik", "naik": "Naik LP", "rj": "RJ"}
WARNA = {"Unit 1": ("merah", "ff0000"), "Unit 2": ("kuning", "ffff00")}
GANTI = {"DISPOSISI PENYIDIK", "-"}
SEMUA_UNIT = {"pengelola", "kasat", "kbo"}
UNIT_SENDIRI = {"kanit", "operator"}
F_WARNA = "userEnteredFormat.backgroundColor,userEnteredFormat.backgroundColorStyle"
G = None


class Tolak(Exception):
    pass


def _kini():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _huruf(c):
    s, c = "", c + 1
    while c:
        c, r = divmod(c - 1, 26)
        s = chr(65 + r) + s
    return s


def _rgb(h):
    return {"red": int(h[0:2], 16) / 255.0, "green": int(h[2:4], 16) / 255.0, "blue": int(h[4:6], 16) / 255.0}


def _rapi(v):
    return " ".join(str(v or "").split())


# ---------- aturan ----------

def boleh(s, b):
    """Kasat/KBO/Pengelola: semua unit. Kanit/Operator: hanya unitnya sendiri."""
    if not s or not s.get("ok") or not b:
        return False
    p = s.get("peran") or []
    if isinstance(p, str):
        p = [p]
    p = {str(v).strip().lower() for v in p}
    if p & SEMUA_UNIT:
        return True
    u = str(s.get("unit") or "").strip().lower()
    return bool(p & UNIT_SENDIRI) and u != "" and u == str(b.get("unit") or "").strip().lower()


def susun_ket(lama, kode, unit):
    """Teks KET yang baru. Menolak bila KET sudah berisi status."""
    asli = _rapi(lama)
    n = L.norm(asli) if asli else ""
    if n and L.baca_status(n, "", "", None, unit) != "lidik":
        raise Tolak('kolom KET di spreadsheet sudah berisi status ("%s")' % asli[:40])
    baru = TEKS[kode] if (not n or n in GANTI) else "%s - %s" % (TEKS[kode], asli)
    if L.baca_status(L.norm(baru), "", "", None, unit) != kode:
        raise Tolak("tulisan KET yang ada akan membuat status terbaca salah")
    return baru


def cari_baris(nilai, b):
    """-> (indeks baris mulai 0, indeks kolom KET mulai 0)."""
    rows = [[(L.norm(c) if str(c).strip() else "") for c in r] for r in nilai]
    j = next((i for i, r in enumerate(rows[:20]) if "LPM" in r), None)
    if j is None:
        raise Tolak("baris judul tidak ditemukan di tab")
    H = rows[j]
    for n in ("PELAPOR", "KET"):
        if n not in H:
            raise Tolak("kolom %s tidak ditemukan di tab" % n)
    cL, cP, cK = H.index("LPM"), H.index("PELAPOR"), H.index("KET")

    def sel(r, c):
        return r[c] if c < len(r) else ""

    lpm, pelapor = b.get("lpm") or "", b.get("pelapor") or ""
    sama = [i for i in range(j + 1, len(rows)) if lpm and sel(rows[i], cL) == lpm]
    if not sama:
        raise Tolak("nomor LPM ini tidak ditemukan di spreadsheet")
    cocok = [i for i in sama if sel(rows[i], cP) == pelapor]
    if not cocok:
        raise Tolak("nomor LPM ditemukan tetapi pelapornya berbeda")
    if len(cocok) > 1:
        raise Tolak("ada %d baris dengan nomor LPM dan pelapor yang sama" % len(cocok))
    return cocok[0], cK


def permintaan(sheet_id, i, cK, teks, latar=None):
    """Satu kiriman: isi sel KET, dan warna latar kolom A sampai KET bila latar diberikan."""
    def rg(a, z):
        return {"sheetId": sheet_id, "startRowIndex": i, "endRowIndex": i + 1,
                "startColumnIndex": a, "endColumnIndex": z}

    isi = {"userEnteredValue": {"stringValue": teks}} if teks else {}
    req = [{"updateCells": {"range": rg(cK, cK + 1), "rows": [{"values": [isi]}], "fields": "userEnteredValue"}}]
    if latar is not None:
        sel = [({"userEnteredFormat": {"backgroundColor": w, "backgroundColorStyle": {"rgbColor": w}}} if w else {})
               for w in latar]
        req.append({"updateCells": {"range": rg(0, cK + 1), "rows": [{"values": sel}], "fields": F_WARNA}})
    return req


# ---------- sambungan Google Sheets ----------

class Lembar:
    def __init__(self):
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
        self.asli = SASARAN_ASLI.exists()
        t = (SASARAN_ASLI if self.asli else SASARAN).read_text(encoding="utf-8-sig")
        m = re.search(r"/d/([A-Za-z0-9_-]+)", t)
        self.sid = m.group(1) if m else t.strip()
        if not self.sid:
            raise Tolak("berkas sasaran spreadsheet kosong")
        cred = Credentials.from_service_account_file(
            str(KUNCI), scopes=["https://www.googleapis.com/auth/spreadsheets"])
        self.s = build("sheets", "v4", credentials=cred, cache_discovery=False).spreadsheets()

    def info(self):
        m = self.s.get(spreadsheetId=self.sid, fields="properties.title,sheets.properties(sheetId,title)").execute()
        return m["properties"]["title"], {x["properties"]["title"]: x["properties"]["sheetId"] for x in m["sheets"]}

    def nilai(self, tab):
        return self.s.values().get(spreadsheetId=self.sid, range="'%s'!A1:Z" % tab).execute().get("values", [])

    def baris(self, tab, r, n):
        """[(isi, warna latar)] untuk n sel pertama baris r (mulai 1)."""
        d = self.s.get(spreadsheetId=self.sid, ranges=["'%s'!A%d:%s%d" % (tab, r, _huruf(n - 1), r)],
                       fields="sheets.data.rowData.values(formattedValue,userEnteredFormat.backgroundColor)").execute()
        data = (d.get("sheets") or [{}])[0].get("data") or [{}]
        v = ((data[0].get("rowData") or [{}])[0].get("values") or [])
        v = list(v) + [{}] * (n - len(v))
        return [(c.get("formattedValue", ""), (c.get("userEnteredFormat") or {}).get("backgroundColor")) for c in v[:n]]

    def kirim(self, req):
        self.s.batchUpdate(spreadsheetId=self.sid, body={"requests": req}).execute()


BUAT_LEMBAR = Lembar


# ---------- catatan dan arsip ----------

def _catat(d):
    CATATAN.parent.mkdir(parents=True, exist_ok=True)
    with open(CATATAN, "a", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")


def _baca_catatan():
    if not CATATAN.exists():
        return []
    out = []
    for x in CATATAN.read_text(encoding="utf-8").splitlines():
        if x.strip():
            out.append(json.loads(x))
    return out


def cari_arsip(aid):
    for unit in L.UNIT.values():
        d = L.muat_unit(unit)
        for b in (d or {}).get("baris") or []:
            if b.get("id") == aid:
                return unit, d, b
    return None, None, None


def _sasaran(lb, tab):
    judul, tabs = lb.info()
    if getattr(lb, "asli", False):
        if WAJIB_JUDUL in str(judul).upper():
            raise Tolak("google_sheets_asli.txt ternyata menunjuk ke salinan uji")
        kurang = [t for t in L.UNIT if t not in tabs]
        if kurang:
            raise Tolak("tab %s tidak ada di spreadsheet" % ", ".join(kurang))
    elif WAJIB_JUDUL not in str(judul).upper():
        raise Tolak('spreadsheet sasaran berjudul "%s", bukan salinan uji' % judul)
    if tab not in tabs:
        raise Tolak("tab %s tidak ada di spreadsheet" % tab)
    return tabs[tab]


def selesaikan(aid, kode, oleh, lembar=None):
    """Menulis status ke spreadsheet lalu ke arsip PILUN. -> pesan berhasil; Tolak bila dibatalkan."""
    if kode not in TEKS:
        raise Tolak("pilihan tidak dikenal")
    unit, data, b = cari_arsip(aid)
    if b is None:
        raise Tolak("arsip tidak ditemukan")
    if b.get("hilang"):
        raise Tolak("baris ini tidak ada lagi di spreadsheet")
    if b.get("status") != "lidik":
        raise Tolak("arsip ini sudah tidak berstatus masih lidik")
    tab = next((t for t, u in L.UNIT.items() if u == unit), "")
    lb = lembar or BUAT_LEMBAR()
    sheet_id = _sasaran(lb, tab)
    i, cK = cari_baris(lb.nilai(tab), b)
    sebelum = lb.baris(tab, i + 1, cK + 1)
    ket_lama = str(sebelum[cK][0] or "")
    baru = susun_ket(ket_lama, kode, unit)
    w = WARNA.get(unit)
    latar = [_rgb(w[1])] * (cK + 1) if w else None
    op = time.strftime("%Y%m%d-%H%M%S-") + aid
    _catat({"op": op, "tahap": "akan", "waktu": _kini(), "oleh": oleh, "spreadsheet": lb.sid, "tab": tab,
            "baris": i + 1, "kolom": cK, "arsip": aid, "unit": unit, "lpm": b.get("lpm"), "kode": kode,
            "ket_lama": ket_lama, "ket_baru": baru, "warna_lama": [x[1] for x in sebelum] if w else None,
            "arsip_lama": {k: b.get(k) for k in ("ket", "warna", "status")}})
    lb.kirim(permintaan(sheet_id, i, cK, baru, latar))
    _catat({"op": op, "tahap": "tertulis", "waktu": _kini()})
    b["ket"] = L.norm(baru)
    if w:
        b["warna"] = w[0]
    b["status"] = kode
    L._tulis(L._berkas_unit(unit), data)
    L._CACHE["kunci"] = None
    _catat({"op": op, "tahap": "selesai", "waktu": _kini()})
    return "Berhasil: tab %s baris %d ditandai %s di spreadsheet dan di PILUN." % (tab, i + 1, TEKS[kode])


def kembalikan(lembar=None):
    """Membatalkan penulisan terakhir yang belum dikembalikan (spreadsheet dan arsip PILUN)."""
    ops = _baca_catatan()
    balik = {c.get("op") for c in ops if c.get("tahap") == "dikembalikan"}
    tertulis = {c.get("op") for c in ops if c.get("tahap") in ("tertulis", "selesai")}
    c = next((x for x in reversed(ops)
              if x.get("tahap") == "akan" and x.get("op") in tertulis and x.get("op") not in balik), None)
    if c is None:
        raise Tolak("tidak ada penulisan yang bisa dikembalikan")
    lb = lembar or BUAT_LEMBAR()
    if lb.sid != c["spreadsheet"]:
        raise Tolak("spreadsheet sasaran sekarang berbeda dari saat penulisan")
    sheet_id = _sasaran(lb, c["tab"])
    cK = c["kolom"]
    kini = lb.baris(c["tab"], c["baris"], cK + 1)
    if _rapi(kini[cK][0]) != _rapi(c["ket_baru"]):
        raise Tolak("isi sel KET tab %s baris %s sudah berubah sejak ditulis; kembalikan dengan tangan"
                    % (c["tab"], c["baris"]))
    lb.kirim(permintaan(sheet_id, c["baris"] - 1, cK, c["ket_lama"], c["warna_lama"]))
    unit, data, b = cari_arsip(c["arsip"])
    if b is not None and b.get("status") == c["kode"]:
        b.update(c["arsip_lama"])
        L._tulis(L._berkas_unit(unit), data)
        L._CACHE["kunci"] = None
    _catat({"op": c["op"], "tahap": "dikembalikan", "waktu": _kini()})
    return "Dikembalikan: tab %s baris %s (KET kembali menjadi \"%s\")." % (c["tab"], c["baris"], c["ket_lama"])


# ---------- halaman ----------

JANGKAR_HALAMAN = '<p class="bawah">'
TOMBOL = """{% if request.args.get('pesan') %}<p class="cat">{{ request.args.get('pesan') }}</p>{% endif %}
{% if b.status == 'lidik' and not b.hilang and lama_boleh_tulis(b) %}
<form method="post" action="/lama/selesai" style="margin:14px 0 0;padding:10px 12px;border:1px solid #e6e8eb;border-radius:8px;font-size:14px">
<input type="hidden" name="id" value="{{ b.id }}">
<b>Tandai selesai</b> (ikut ditulis ke spreadsheet unit):<br>
{% for k, n in lama_pilihan %}<button type="submit" name="kode" value="{{ k }}" style="margin:8px 8px 0 0;padding:7px 16px;border:1px solid #1a5fb4;border-radius:6px;background:#fff;color:#1a5fb4;font-weight:600;cursor:pointer" onclick="return confirm('Tandai laporan ini {{ n }}? Tulisan dan warna di spreadsheet unit ikut diubah.')">{{ n }}</button>{% endfor %}
</form>{% endif %}
{# Langkah K201: setelah penulisan, Tutup membuka daftar yang dimuat ulang. #}
<script>
(function () {
  var K = 'pilun_lama_asal';
  var adaPesan = {{ 'true' if request.args.get('pesan') else 'false' }};
  var asal = document.referrer || '';
  try {
    if (!adaPesan && asal.indexOf(location.origin + '/') === 0 && asal.indexOf('p=lama') < 0) {
      sessionStorage.setItem(K, asal);
    }
  } catch (e) {}
  if (!adaPesan) { return; }
  document.addEventListener('click', function (e) {
    var t = e.target && e.target.closest ? e.target.closest('#tutup') : null;
    if (!t) { return; }
    e.preventDefault();
    e.stopPropagation();
    var u = '/';
    try { u = sessionStorage.getItem(K) || '/'; } catch (x) {}
    location.href = u;
  }, true);
})();
</script>
"""


def _kirim():
    s = G("_saya")()
    if not s.get("ok"):
        return redirect("/login")
    asal = request.headers.get("Origin") or request.headers.get("Referer") or ""
    if urlparse(asal).netloc != request.host:
        abort(403)
    aid, kode = str(request.form.get("id", "")), str(request.form.get("kode", ""))
    if not re.fullmatch(r"[0-9a-f]{12}", aid) or kode not in TEKS:
        abort(400)
    unit, data, b = cari_arsip(aid)
    if b is None:
        abort(404)
    if not boleh(s, b):
        pesan = "Ditolak: penyelesaian hanya untuk Kanit/Operator unit ini, Kasat, KBO, dan Pengelola."
    else:
        try:
            pesan = selesaikan(aid, kode, str(s.get("id") or ""))
        except Tolak as e:
            pesan = "Dibatalkan: %s. Tidak ada yang diubah." % e
        except Exception as e:
            print("PILUN_LAMA_TULIS galat:", type(e).__name__, e)
            pesan = "Gagal (%s). Periksa spreadsheet dan catatan lokal\\tulis_sheets.jsonl." % type(e).__name__
    return redirect("/perkara?" + urlencode({"p": L.AWALAN + aid, "pesan": pesan}))


def init_app(app, ambil):
    global G
    G = ambil
    if "/lama/selesai" not in L.HALAMAN:
        if JANGKAR_HALAMAN not in L.HALAMAN:
            raise RuntimeError("halaman rincian arsip tidak dikenali")
        L.HALAMAN = L.HALAMAN.replace(JANGKAR_HALAMAN, TOMBOL + JANGKAR_HALAMAN, 1)
    app.jinja_env.globals["lama_boleh_tulis"] = lambda b: boleh(G("_saya")(), b)
    app.jinja_env.globals["lama_pilihan"] = [(k, NAMA[k]) for k in ("hl", "naik", "rj")]
    app.add_url_rule("/lama/selesai", "lama_selesai", _kirim, methods=["POST"])


# ---------- uji (tidak menyentuh Google Sheets maupun Drive) ----------

class Palsu:
    sid = "uji"

    def __init__(self, judul, tabel):
        self.judul, self.tabel, self.latar, self.terkirim = judul, tabel, {}, []

    def info(self):
        return self.judul, {t: n for n, t in enumerate(self.tabel)}

    def nilai(self, tab):
        return [list(r) for r in self.tabel[tab]]

    def baris(self, tab, r, n):
        row = self.tabel[tab][r - 1]
        return [((row[c] if c < len(row) else ""), self.latar.get((tab, r - 1, c))) for c in range(n)]

    def kirim(self, req):
        self.terkirim.append(req)
        nama = list(self.tabel)
        for q in req:
            u = q["updateCells"]
            tab, i, c0 = nama[u["range"]["sheetId"]], u["range"]["startRowIndex"], u["range"]["startColumnIndex"]
            row = self.tabel[tab][i]
            for k, v in enumerate(u["rows"][0]["values"]):
                c = c0 + k
                if u["fields"] == "userEnteredValue":
                    while len(row) <= c:
                        row.append("")
                    row[c] = (v.get("userEnteredValue") or {}).get("stringValue", "")
                else:
                    self.latar[(tab, i, c)] = (v.get("userEnteredFormat") or {}).get("backgroundColor")


def uji():
    global CATATAN, BUAT_LEMBAR
    hasil = []

    def cek(nama, ok):
        hasil.append(bool(ok))
        print(("LULUS  " if ok else "GAGAL  ") + nama)

    def tolak(f):
        try:
            f()
        except Tolak:
            return True
        return False

    def B(aid, unit, lpm, pelapor, status="lidik"):
        return {"id": aid, "urutan": 1, "unit": unit, "baris": 0, "lpm": lpm, "pelapor": pelapor, "ket": "",
                "warna": None, "status": status, "hilang": False}

    J2 = ["NO", "LPM", "KASUS", "PELAPOR", "TERLAPOR", "TINDAK LAJUT", "", "", "", "HAMBATAN", "PENYIDIK", "KET"]
    K = [""] * 6
    T2 = [[], ["DATA UJI"], [], [], J2, ["", "", "", "", "", "LIDIK", "SIDIK", "HAP I", "HAP II"],
          ["1", "LPM/1/I/2025", "TIPU", "PELAPOR A", "X"],
          ["2", "LPM/2/I/2025", "TIPU", "PELAPOR B", "X"] + K + ["HL"],
          ["3", "LPM/3/I/2025", "TIPU", "PELAPOR C", "X"] + K + ["tunggu saksi"],
          ["4", "LPM/4/I/2025", "TIPU", "PELAPOR D", "X"],
          ["5", "LPM/4/I/2025", "TIPU", "PELAPOR D", "X"],
          ["6", "LPM/6/I/2025", "TIPU", "ORANG LAIN", "X"]]
    J4 = ["NO", "LPM", "KASUS", "PELAPOR", "TERLAPOR", "TINDAK LAJUT", "HAMBATAN", "PENYIDIK", "KET"]
    T4 = [[], [], [], J4, ["1", "LPM/9/I/2025", "TIPU", "PELAPOR Z", "X", "LIDIK", "", "", "DISPOSISI PENYIDIK"]]
    A1, A2, A3, A4, A6, A7, A8, Z1 = ("a0000000000%d" % n for n in range(1, 9))
    U2 = [B(A1, "Unit 2", "LPM/1/I/2025", "PELAPOR A"), B(A2, "Unit 2", "LPM/2/I/2025", "PELAPOR B"),
          B(A3, "Unit 2", "LPM/3/I/2025", "PELAPOR C"), B(A4, "Unit 2", "LPM/4/I/2025", "PELAPOR D"),
          B(A6, "Unit 2", "LPM/6/I/2025", "PELAPOR F"), B(A7, "Unit 2", "LPM/7/I/2025", "PELAPOR G"),
          B(A8, "Unit 2", "LPM/1/I/2025", "PELAPOR A", "hl")]
    U4 = [B(Z1, "Unit 4", "LPM/9/I/2025", "PELAPOR Z")]
    KUNING = {"red": 1.0, "green": 1.0, "blue": 0.0}
    simpan_lama, catatan_lama, buat_lama = L.SIMPAN, CATATAN, BUAT_LEMBAR
    tmp = tempfile.TemporaryDirectory()
    try:
        L.SIMPAN = Path(tmp.name) / "data_lama"
        CATATAN = Path(tmp.name) / "tulis.jsonl"
        L._tulis(L._berkas_unit("Unit 2"), {"versi": 1, "unit": "Unit 2", "baris": U2})
        L._tulis(L._berkas_unit("Unit 4"), {"versi": 1, "unit": "Unit 4", "baris": U4})
        P = Palsu("SALINAN UJI PILUN", {"UNIT II": T2, "UNIT IV": T4})
        BUAT_LEMBAR = lambda: P

        def arsip(aid):
            return cari_arsip(aid)[2]

        cek("teks KET: kosong, DISPOSISI PENYIDIK diganti, tulisan lain dipertahankan",
            susun_ket("", "hl", "Unit 1") == "HL" and susun_ket("Disposisi Penyidik", "naik", "Unit 4") == "NAIK LP"
            and susun_ket("tunggu saksi", "rj", "Unit 2") == "RJ - tunggu saksi")
        cek("teks KET: menolak bila sudah berisi status",
            tolak(lambda: susun_ket("HL", "rj", "Unit 2")) and tolak(lambda: susun_ket("cabut", "hl", "Unit 3")))
        cek("mencari baris: letak baris dan kolom KET benar", cari_baris(T2, U2[0]) == (6, 11) and cari_baris(T4, U4[0]) == (4, 8))
        cek("mencari baris: LPM tidak ada, pelapor berbeda, dan baris kembar dibatalkan",
            tolak(lambda: cari_baris(T2, U2[5])) and tolak(lambda: cari_baris(T2, U2[4])) and tolak(lambda: cari_baris(T2, U2[3])))
        izin = lambda peran, unit: boleh({"ok": True, "id": "x", "peran": [peran], "unit": unit}, U2[0])
        cek("izin: Pengelola/Kasat/KBO semua unit; Kanit/Operator hanya unitnya; peran lain tidak",
            izin("pengelola", "") and izin("Kasat", "") and izin("KBO", "") and izin("kanit", "Unit 2")
            and izin("operator", "Unit 2") and not izin("kanit", "Unit 1") and not izin("operator", "Unit 1")
            and not izin("penyidik", "Unit 2") and not boleh({"ok": False}, U2[0]))
        pesan = selesaikan(A1, "hl", "p1")
        b = arsip(A1)
        cek("Unit 2: KET ditulis HL, kolom A sampai KET kuning, arsip PILUN ikut berubah",
            T2[6][11] == "HL" and all(P.latar.get(("UNIT II", 6, c)) == KUNING for c in range(12))
            and ("UNIT II", 6, 12) not in P.latar and b["status"] == "hl" and b["warna"] == "kuning" and b["ket"] == "HL"
            and L.baca_status(b["ket"], "", "", b["warna"], "Unit 2") == "hl" and "Berhasil" in pesan)
        selesaikan(Z1, "naik", "p1")
        b = arsip(Z1)
        cek("Unit 4: DISPOSISI PENYIDIK diganti NAIK LP, tanpa warna",
            T4[4][8] == "NAIK LP" and len(P.terkirim[-1]) == 1 and b["status"] == "naik" and b["warna"] is None)
        n = len(P.terkirim)
        cek("dibatalkan tanpa menulis: KET sudah berstatus, baris kembar, arsip bukan lidik",
            tolak(lambda: selesaikan(A2, "rj", "p1")) and tolak(lambda: selesaikan(A4, "hl", "p1"))
            and tolak(lambda: selesaikan(A8, "hl", "p1")) and len(P.terkirim) == n and arsip(A2)["status"] == "lidik")
        P.judul = "DATA SELRA LPM"
        cek("spreadsheet yang judulnya bukan SALINAN UJI ditolak",
            tolak(lambda: selesaikan(A3, "hl", "p1")) and len(P.terkirim) == n and T2[8][11] == "tunggu saksi")
        P5 = Palsu("DATA SELRA LPM", {t: [] for t in L.UNIT})
        P5.asli = True
        P6 = Palsu("DATA SELRA LPM", {"UNIT II": []})
        P6.asli = True
        P7 = Palsu("SALINAN UJI PILUN", {t: [] for t in L.UNIT})
        P7.asli = True
        cek("sasaran asli: diterima bila kelima tab ada; ditolak bila ternyata salinan uji atau tab kurang",
            _sasaran(P5, "UNIT II") == list(L.UNIT).index("UNIT II") and tolak(lambda: _sasaran(P7, "UNIT II"))
            and tolak(lambda: _sasaran(P6, "UNIT II")))
        P.judul = "SALINAN UJI PILUN"
        kembalikan()
        k1 = T4[4][8] == "DISPOSISI PENYIDIK" and arsip(Z1)["status"] == "lidik"
        kembalikan()
        b = arsip(A1)
        cek("kembalikan: isi KET, warna, dan arsip pulih; setelah habis tidak ada lagi yang dikembalikan",
            k1 and T2[6][11] == "" and all(P.latar.get(("UNIT II", 6, c)) is None for c in range(12))
            and b["status"] == "lidik" and b["warna"] is None and b["ket"] == "" and tolak(kembalikan))
        from flask import Flask
        app = Flask("uji_k200")
        keadaan = {"saya": {"ok": False}}
        init_app(app, lambda nm: {"_saya": lambda: keadaan["saya"]}[nm])
        c = app.test_client()
        kirim = lambda asal: c.post("/lama/selesai", data={"id": A3, "kode": "rj"}, headers={"Origin": asal})
        h1 = kirim("http://localhost")
        keadaan["saya"] = {"ok": True, "id": "p5", "peran": ["kanit"], "unit": "Unit 1"}
        h2 = kirim("http://jahat.example")
        h3 = kirim("http://localhost")
        n = len(P.terkirim)
        cek("alamat kirim: belum masuk ke login, kiriman situs lain 403, Kanit unit lain ditolak tanpa menulis",
            h1.status_code == 302 and "/login" in h1.headers.get("Location", "") and h2.status_code == 403
            and h3.status_code == 302 and "pesan=Ditolak" in h3.headers.get("Location", "") and T2[8][11] == "tunggu saksi")
        keadaan["saya"] = {"ok": True, "id": "p6", "peran": ["operator"], "unit": "Unit 2"}
        h4 = kirim("http://localhost")
        cek("alamat kirim: Operator unit yang sama berhasil, tulisan lama dipertahankan",
            h4.status_code == 302 and "pesan=Berhasil" in h4.headers.get("Location", "")
            and T2[8][11] == "RJ - tunggu saksi" and arsip(A3)["status"] == "rj" and len(P.terkirim) == n + 1)
        with app.test_request_context("/perkara?pesan=Halo+uji"):
            ada = render_template_string(L.HALAMAN, b=arsip(A7), isi=[])
            selesai = render_template_string(L.HALAMAN, b=arsip(A3), isi=[])
            keadaan["saya"] = {"ok": True, "id": "p7", "peran": ["penyidik"], "unit": "Unit 2"}
            tanpa = render_template_string(L.HALAMAN, b=arsip(A7), isi=[])
        cek("halaman rincian: tombol tampil hanya untuk yang berhak dan arsip yang masih lidik; pesan tampil",
            'action="/lama/selesai"' in ada and "Henti Lidik" in ada and "Halo uji" in ada
            and 'action="/lama/selesai"' not in selesai and 'action="/lama/selesai"' not in tanpa)
    except Exception as e:
        cek("uji berhenti karena galat: %s %s" % (type(e).__name__, e), False)
    finally:
        L.SIMPAN, CATATAN, BUAT_LEMBAR = simpan_lama, catatan_lama, buat_lama
        L._CACHE["kunci"] = None
        try:
            tmp.cleanup()
        except Exception:
            pass
    print("Hasil uji: %d dari %d lulus" % (sum(hasil), len(hasil)))
    return all(hasil)


# ---------- pemasang ----------

JANGKAR = '    print("PILUN_LAMA_KELOLA gagal dimuat:", _pilun_lama_kelola_err)'
BLOK = ['',
        '# Langkah K200 (23 Nov 2026): tombol penyelesaian arsip yang menulis ke Google Sheets (pilun_lama_tulis.py). Hapus blok ini untuk mematikannya.',
        'try:',
        '    import pilun_lama_tulis as _pilun_lama_tulis',
        '    _pilun_lama_tulis.init_app(app, lambda _n: globals()[_n])',
        '    app.config["PILUN_LAMA_TULIS"] = True',
        'except Exception as _pilun_lama_tulis_err:',
        '    print("PILUN_LAMA_TULIS gagal dimuat:", _pilun_lama_tulis_err)']


def pasang():
    if not uji():
        print("Uji tidak lulus; tidak ada yang dipasang.")
        return 1
    for f in (KUNCI, SASARAN):
        if not f.exists():
            print("Berkas tidak ada:", f, "- tidak ada yang dipasang.")
            return 1
    f = AKAR / "ui.py"
    teks = f.read_bytes().decode("utf-8")
    if "pilun_lama_tulis" in teks:
        print("Sudah terpasang; ui.py tidak diubah.")
        return 0
    if teks.count(JANGKAR) != 1:
        print("Baris jangkar K197 tidak ditemukan tepat satu kali di ui.py; tidak ada yang diubah.")
        return 1
    nl = "\r\n" if "\r\n" in teks else "\n"
    z = teks.index(JANGKAR) + len(JANGKAR)
    baru = teks[:z] + nl.join([""] + BLOK) + teks[z:]
    compile(baru.lstrip("\ufeff"), "ui.py", "exec")
    cad = AKAR / "cadangan" / ("k200_" + time.strftime("%Y%m%d_%H%M%S"))
    cad.mkdir(parents=True)
    shutil.copy2(f, cad / "ui.py")
    t = f.with_name("ui.py.k200tmp")
    t.write_bytes(baru.encode("utf-8"))
    os.replace(t, f)
    print("Terpasang. Cadangan ui.py:", cad)
    print("Jalankan ulang PILUN supaya tombol tampil.")
    return 0


def periksa():
    lb = Lembar()
    judul, tabs = lb.info()
    print("Spreadsheet sasaran:", judul)
    print("Jenis sasaran:", "SPREADSHEET ASLI" if lb.asli else "salinan uji")
    try:
        _sasaran(lb, next(iter(L.UNIT)))
        print("Boleh ditulis: ya")
    except Tolak as e:
        print("Boleh ditulis: TIDAK -", e)
    for tab in L.UNIT:
        print("tab", tab, "ada" if tab in tabs else "TIDAK ADA")
    print("Catatan penulisan:", CATATAN, "(%d baris)" % len(_baca_catatan()))
    ops = _baca_catatan()
    balik = {c.get("op") for c in ops if c.get("tahap") == "dikembalikan"}
    jadi = {c.get("op") for c in ops if c.get("tahap") in ("tertulis", "selesai")}
    sisa = [c for c in ops if c.get("tahap") == "akan" and c.get("op") in jadi and c.get("op") not in balik]
    print("Penulisan yang belum dikembalikan:", len(sisa))
    for c in sisa[-20:]:
        print("  ", c.get("waktu"), "tab", c.get("tab"), "baris", c.get("baris"), "->", c.get("ket_baru"),
              "" if c.get("spreadsheet") == lb.sid else "(di spreadsheet lain)")
    return 0


def utama(arg):
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:
        pass
    perintah = arg[0] if arg else ""
    if perintah == "uji":
        return 0 if uji() else 1
    if perintah == "pasang":
        return pasang()
    if perintah == "periksa":
        return periksa()
    if perintah == "kembalikan":
        try:
            print(kembalikan())
            return 0
        except Tolak as e:
            print("Tidak dikembalikan:", e)
            return 1
    print("Pakai: python pilun_lama_tulis.py uji | pasang | periksa | kembalikan")
    return 1


if __name__ == "__main__":
    sys.exit(utama(sys.argv[1:]))