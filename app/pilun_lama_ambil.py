# BERKAS: E:\PILUN\pilun_lama_ambil.py
"""K261 (25 Nov 2026): tombol "Ambil dari spreadsheet" di halaman Data Lama.
Mengunduh spreadsheet sebagai .xlsx (izin baca-saja) ke lokal/impor. Spreadsheet tidak pernah ditulis.
Penyimpanan ke data_lama tetap lewat rute simpan milik pilun_lama_kelola.
Uji: python pilun_lama_ambil.py uji  (tidak menghubungi spreadsheet, memakai folder sementara)."""
import datetime
import html
import io
import os
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlencode

ALAMAT = "/developer/data-lama/"
POLA_NAMA = re.compile(r"^unggah_\d{8}_\d{6}_ambil_spreadsheet\.xlsx$")
MAKS = 40 * 1024 * 1024
IZIN = "https://www.googleapis.com/auth/drive.readonly"
IMPOR_UJI = None


def _impor():
    if IMPOR_UJI:
        return Path(IMPOR_UJI)
    import pilun_lama as L
    return Path(str(L.IMPOR))


def _tab_wajib():
    import pilun_lama as L
    return list(L.UNIT)


def _dilarang(*a, **k):
    raise RuntimeError("K261 hanya membaca spreadsheet")


def _unduh():
    import pilun_lama_tulis as T
    from google.oauth2.service_account import Credentials
    lb = T.BUAT_LEMBAR()
    lb.kirim = _dilarang
    judul = str(lb.info()[0])
    cr = Credentials.from_service_account_file(str(T.KUNCI), scopes=[IZIN])
    try:
        import google.auth.transport.requests as gr
        cr.refresh(gr.Request())
    except ImportError:
        import httplib2
        import google_auth_httplib2
        cr.refresh(google_auth_httplib2.Request(httplib2.Http()))
    rq = urllib.request.Request("https://docs.google.com/spreadsheets/d/%s/export?format=xlsx" % lb.sid,
                                headers={"Authorization": "Bearer " + cr.token})
    with urllib.request.urlopen(rq, timeout=120) as h:
        data = h.read(MAKS + 1)
    return judul, data


def _periksa(data):
    if len(data) > MAKS:
        raise ValueError("unduhan lebih dari 40 MB")
    if data[:2] != b"PK":
        raise ValueError("unduhan bukan berkas .xlsx")
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True)
    try:
        ada = set(wb.sheetnames)
    finally:
        wb.close()
    kurang = [t for t in _tab_wajib() if t not in ada]
    if kurang:
        raise ValueError("tab tidak ditemukan: " + ", ".join(kurang))


def _titik(app, alamat):
    for r in app.url_map.iter_rules():
        if r.rule == alamat:
            return r.endpoint
    return None


def _ambil():
    from flask import current_app, redirect
    app = current_app
    r = app.make_response(app.view_functions[_titik(app, ALAMAT)]())
    if r.status_code != 200:
        return r
    try:
        judul, data = _unduh()
        _periksa(data)
        d = _impor()
        d.mkdir(parents=True, exist_ok=True)
        nama = "unggah_%s_ambil_spreadsheet.xlsx" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        tmp = d / (nama + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, d / nama)
    except Exception as e:
        return redirect(ALAMAT + "?" + urlencode({"k261g": ("%s: %s" % (type(e).__name__, e))[:300]}))
    return redirect(ALAMAT + "?" + urlencode({"k261": nama, "k261j": judul[:80]}))


def _tersembunyi(t, m):
    if m:
        akhir = t.lower().find("</form>", m.end())
        ruang = t[m.end():akhir] if akhir > 0 else ""
    else:
        ruang = t
    out = []
    for x in re.findall(r"<input\b[^>]*>", ruang, re.I):
        if (re.search(r"type=[\"']?hidden", x, re.I) and re.search(r"name=[\"']?[\w\-]*(csrf|token)", x, re.I)
                and x not in out):
            out.append(x)
    return "".join(out)


def _kotak(rahasia, args):
    info = ""
    nama = args.get("k261", "")
    if args.get("k261g"):
        info = ("<p><b>Gagal mengambil dari spreadsheet:</b> %s<br>Tidak ada data lama yang diubah.</p>"
                % html.escape(args["k261g"][:300]))
    elif POLA_NAMA.match(nama) and (_impor() / nama).is_file():
        info = ('<p><b>Terunduh dari spreadsheet "%s":</b> %s (%d byte). Data lama belum diubah.</p>'
                '<form method="post" action="%ssimpan" style="display:inline">%s'
                '<input type="hidden" name="berkas" value="%s">'
                '<button type="submit">Simpan hasil sinkron dari unduhan ini</button></form> '
                % (html.escape(args.get("k261j", "")[:80]), nama, (_impor() / nama).stat().st_size,
                   ALAMAT, rahasia, nama))
    return ('<div id="k261-ambil" style="border:1px solid #999;padding:10px;margin:10px 0">%s'
            '<form method="post" action="%sambil" style="display:inline">%s'
            '<button type="submit">Ambil dari spreadsheet</button></form>'
            ' <small>Mengunduh isi spreadsheet saat ini (hanya membaca). '
            'Data lama baru berubah setelah tombol Simpan ditekan.</small></div>' % (info, ALAMAT, rahasia))


def _sisip(resp):
    from flask import request
    try:
        if request.path != ALAMAT or request.method != "GET" or resp.status_code != 200:
            return resp
        if resp.direct_passthrough or "html" not in (resp.mimetype or ""):
            return resp
        t = resp.get_data(as_text=True)
        if 'id="k261-ambil"' in t:
            return resp
        m = re.search(r"<form\b[^>]*data-lama[^>]*>", t, re.I)
        pos = m.start() if m else t.lower().rfind("</body>")
        if pos < 0:
            return resp
        resp.set_data(t[:pos] + _kotak(_tersembunyi(t, m), request.args) + t[pos:])
    except Exception:
        pass
    return resp


def init_app(app):
    if not _titik(app, ALAMAT) or not _titik(app, ALAMAT + "simpan"):
        raise RuntimeError("halaman Data Lama atau rute simpan tidak terdaftar")
    app.add_url_rule(ALAMAT + "ambil", "data_lama_ambil", _ambil, methods=["POST"])
    app.after_request(_sisip)


def _uji():
    global IMPOR_UJI, _unduh
    import tempfile
    import openpyxl
    from flask import Flask, redirect
    hasil = []

    def cek(nama, ok):
        hasil.append(bool(ok))
        print("  [%s] %s" % ("LULUS" if ok else "GAGAL", nama))

    HAL = ('<html><body><nav><form action="/keluar" method="post"><button>Keluar</button></form></nav>'
           '<h1>Data Lama</h1><form method="post" action="/developer/data-lama/unggah">'
           '<input type="hidden" name="csrf_token" value="abc123"><button>Sinkronkan</button></form></body></html>')
    izin = {"ok": True}

    def hal():
        return HAL if izin["ok"] else redirect("/login")

    app = Flask("k261uji")
    app.add_url_rule(ALAMAT, "data_lama", hal)
    app.add_url_rule(ALAMAT + "simpan", "data_lama_simpan", lambda: redirect(ALAMAT), methods=["POST"])
    app.add_url_rule("/lain/", "lain", lambda: HAL)
    init_app(app)

    def buku(tabs):
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        for t in tabs:
            wb.create_sheet(t)
        b = io.BytesIO()
        wb.save(b)
        return b.getvalue()

    wajib = _tab_wajib()
    palsu = {"n": 0, "data": buku(wajib + ["TOTAL"])}

    def unduh_palsu():
        palsu["n"] += 1
        return "JUDUL <UJI>", palsu["data"]

    asli = _unduh
    with tempfile.TemporaryDirectory() as td:
        IMPOR_UJI, _unduh = td, unduh_palsu
        try:
            c = app.test_client()
            t = c.get(ALAMAT).get_data(as_text=True)
            a, u, k = t.find(ALAMAT + "ambil"), t.find(ALAMAT + "unggah"), t.find("/keluar")
            cek("tombol tersisip di atas formulir Data Lama, bukan di menu", 0 <= k < a < u)
            cek("isian tersembunyi csrf ikut disalin", t.count('value="abc123"') == 2)
            cek("halaman lain tidak disisipi", "k261" not in c.get("/lain/").get_data(as_text=True))
            r = c.post(ALAMAT + "ambil")
            isi = os.listdir(td)
            cek("ambil: satu berkas .xlsx tersimpan di impor", r.status_code == 302 and len(isi) == 1
                and bool(POLA_NAMA.match(isi[0])) and (Path(td) / isi[0]).read_bytes() == palsu["data"])
            t = c.get(r.headers["Location"]).get_data(as_text=True)
            cek("sesudah ambil: tombol simpan membawa nama berkas", len(isi) == 1
                and ('name="berkas" value="%s"' % isi[0]) in t and (ALAMAT + "simpan") in t
                and t.count('value="abc123"') == 3)
            cek("judul spreadsheet ditampilkan aman", "JUDUL &lt;UJI&gt;" in t and "JUDUL <UJI>" not in t)
            palsu["data"] = b"<html>bukan xlsx</html>"
            r = c.post(ALAMAT + "ambil")
            cek("unduhan bukan xlsx ditolak, tidak ada berkas baru", "k261g=" in r.headers["Location"]
                and os.listdir(td) == isi)
            palsu["data"] = buku(wajib[:-1])
            r = c.post(ALAMAT + "ambil")
            cek("tab kurang ditolak, tidak ada berkas baru", "k261g=" in r.headers["Location"]
                and os.listdir(td) == isi)
            t = c.get(r.headers["Location"]).get_data(as_text=True)
            cek("pesan gagal tampil tanpa tombol simpan", "Gagal mengambil" in t and 'name="berkas"' not in t)
            izin["ok"], n = False, palsu["n"]
            r = c.post(ALAMAT + "ambil")
            cek("tanpa hak buka halaman: tidak mengunduh", r.status_code == 302
                and r.headers["Location"].endswith("/login") and palsu["n"] == n)
            izin["ok"] = True
            t = c.get(ALAMAT + "?k261=..%2F..%2Fui.py").get_data(as_text=True)
            cek("nama berkas sembarang diabaikan", 'name="berkas"' not in t)
            try:
                init_app(Flask("k261kosong"))
                cek("menolak dipasang tanpa halaman Data Lama", False)
            except RuntimeError:
                cek("menolak dipasang tanpa halaman Data Lama", True)
        finally:
            IMPOR_UJI, _unduh = None, asli
    print("UJI K261: %d dari %d LULUS" % (sum(hasil), len(hasil)))
    return 0 if all(hasil) else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["uji"]:
        sys.exit(_uji())
    print("pakai: python pilun_lama_ambil.py uji")

