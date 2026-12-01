# pilun_selra.py - Langkah K206 (23 Nov 2026): submenu Penyelesaian Perkara dan kartu SELRA.
# Hanya membaca baris daftar. Tidak mengubah perkara, indeks, Drive, maupun spreadsheet.
# Pakai:  python pilun_selra.py pasang   |   python pilun_selra.py uji
import os
import re
import shutil
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

from markupsafe import Markup, escape

AKAR = Path(r"E:\PILUN")
TANDA = "Langkah K206"
SELESAI = ("tahap2", "henti_lidik", "sp3", "rj", "naik LP", "selesai (jenis tidak tertulis)")
NAMA = {"lpm": "LPM dan Pengaduan", "lp": "LP"}
GAYA_K = "background:#fff;border-radius:10px;padding:14px 16px;box-shadow:0 1px 3px rgba(0,0,0,.08)"
GAYA_J = "font-size:12px;font-weight:700;letter-spacing:.08em;color:#555"
GAYA_A = ("display:block;background:none;padding:0;border-radius:0;box-shadow:none;transform:none;"
          "color:inherit;text-decoration:none")
GAYA_N = "font-size:30px;font-weight:700;line-height:1.1;color:#26a269"
GAYA_L = "font-size:12px;color:#555;margin-top:4px"


class Tolak(Exception):
    pass


# ---------- dipakai aplikasi ----------

def jenis(r):
    """-> "lp" atau "lpm" (LPM dan Pengaduan digabung). Arsip data lama selalu "lpm"."""
    if r.get("arsip"):
        return "lpm"
    return "lp" if re.match(r"LP(?![A-Z])", str(r.get("label") or "").strip().upper()) else "lpm"


def selesai(r):
    return r.get("status") in SELESAI


def saring_daftar(rows, a):
    """Dipanggil ui.daftar: ?selesai=1 hanya yang sudah selesai; ?selra=lp / lpm menyaring jenis laporan."""
    if a.get("selesai") == "1":
        rows = [r for r in rows if selesai(r)]
    j = a.get("selra", "")
    if j in NAMA:
        rows = [r for r in rows if jenis(r) == j]
    return rows


def kartu(rows, dasar=None, dari="DASHBOARD"):
    """-> kartu SELRA siap tampil. rows = baris yang dihitung dashboard; dasar = parameter tautan (unit, arsip)."""
    n = {"lpm": 0, "lp": 0}
    for r in rows:
        if selesai(r):
            n[jenis(r)] += 1

    def sel(k, label):
        q = dict(dasar or {}, selesai=1, selra=k, pesan="Dari %s: %s yang sudah selesai" % (dari, NAMA[k]))
        return ('<a href="/?%s" title="Buka daftarnya" style="%s"><div style="%s">%d</div><div style="%s">%s</div></a>'
                % (escape(urlencode(q)), GAYA_A, GAYA_N, n[k], GAYA_L, escape(label)))

    return Markup('<div class="selra-kartu" style="%s"><div style="%s">SELRA</div>'
                  '<div style="display:flex;gap:22px;margin-top:6px">%s%s</div></div>'
                  % (GAYA_K, GAYA_J, sel("lpm", "LPM + Pengaduan"), sel("lp", "LP")))


# ---------- pemasangan ----------

def _nl(t):
    return "\r\n" if "\r\n" in t else "\n"


def _blok(i, nl, baris):
    return "".join(i + b + nl for b in baris)


def _satu(pola, t, apa):
    m = list(re.finditer(pola, t, re.M))
    if len(m) != 1:
        raise Tolak("%s ditemukan %d kali, seharusnya 1" % (apa, len(m)))
    return m[0]


def _ganti(t, lama, baru, apa):
    if t.count(lama) != 1:
        raise Tolak("%s ditemukan %d kali, seharusnya 1" % (apa, t.count(lama)))
    return t.replace(lama, baru, 1)


def ubah_ui(t):
    nl = _nl(t)
    m = _satu(r'^([ \t]*)return render_template\("dashboard\.html", total=len\(rows\),', t, "baris tampil dashboard di ui.py")
    i = m.group(1)
    t = (t[:m.start()] + _blok(i, nl, [
        "try:      # Langkah K206: kartu SELRA (jumlah yang sudah selesai)",
        "    import pilun_selra as _selra_k206",
        '    selra_k206 = _selra_k206.kartu(rows, {"arsip": "0"} if (arsip_k196 or {}).get("q") == "0" else None, "DASHBOARD")',
        "except Exception:",
        "    selra_k206 = None"])
         + i + 'return render_template("dashboard.html", selra=selra_k206, total=len(rows),' + t[m.end():])
    m = _satu(r"^([ \t]*)s_d = _saya\(\)[ \t]*# Langkah K98", t, "baris K98 di ui.daftar")
    i = m.group(1)
    return t[:m.start()] + _blok(i, nl, [
        "try:      # Langkah K206: ?selesai=1 = Penyelesaian Perkara; ?selra=lp / lpm dari kartu SELRA",
        "    import pilun_selra as _selra_k206",
        "    rows = _selra_k206.saring_daftar(rows, request.args)",
        "except Exception:",
        "    pass"]) + t[m.start():]


def ubah_kanit(t):
    nl = _nl(t)
    m = _satu(r'^([ \t]*)return render_template\("dashboard_kanit\.html", unit=unit,', t, "baris tampil di pilun_kanit.py")
    i = m.group(1)
    return (t[:m.start()] + _blok(i, nl, [
        "try:      # Langkah K206: kartu SELRA untuk unit ini",
        "    import pilun_selra as _selra_k206",
        '    selra_k206 = _selra_k206.kartu(rows, {"kanit": 1, "unit": unit} if arsip else {"kanit": 1, "unit": unit, "arsip": "0"}, "DASHBOARD KANIT " + unit)',
        "except Exception:",
        "    selra_k206 = None"])
            + i + 'return render_template("dashboard_kanit.html", selra=selra_k206, unit=unit,' + t[m.end():])


TAUT_MENU = (r'''<a href="{{ url_for('daftar', selesai=1) }}"{% if request.endpoint == 'daftar' and request.args.get('selesai') == '1' %} aria-current="page"{% endif %}>'''
             r'''<span class="ic"><svg viewBox="0 0 24 24"><path d="M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z"/></svg></span>'''
             r'''<span class="lbl">Penyelesaian Perkara</span></a>''')


def ubah_menu(t):
    nl = _nl(t)
    t = _ganti(t, "{% if request.endpoint == 'daftar' and not saya_saja %}",
               "{% if request.endpoint == 'daftar' and not saya_saja and request.args.get('selesai') != '1' %}",
               "tanda aktif Daftar Laporan di menu")
    akhir = "{% endif %}"
    p = t.rfind(akhir)
    if p < 0:
        raise Tolak("penutup menu tidak ditemukan")
    p += len(akhir)
    return (t[:p] + nl + "    {# Langkah K206: Penyelesaian Perkara = Daftar Laporan yang sudah selesai saja #}"
            + nl + "    " + TAUT_MENU + t[p:])


def ubah_daftar(t):
    return _ganti(t, "<h1>Daftar Perkara</h1>",
                  "<h1>{% if request.args.get('selesai') == '1' %}Penyelesaian Perkara{% else %}Daftar Perkara{% endif %}</h1>"
                  "{# Langkah K206 #}", "judul halaman daftar")


def _sisip_kartu(t, jangkar, apa):
    nl = _nl(t)
    return _ganti(t, jangkar, jangkar + nl + "  {# Langkah K206: kartu SELRA #}" + nl
                  + "  {% if selra %}{{ selra }}{% endif %}", apa)


def ubah_dashboard(t):
    return _sisip_kartu(t, '<div class="lbl">Tahap Tersangka</div></a>', "kartu Tahap Tersangka di dashboard.html")


def ubah_dashboard_kanit(t):
    return _sisip_kartu(t, '<div class="lbl">{{ lbl }}</div></a>{% endfor %}', "deret kartu di dashboard_kanit.html")


DAFTAR = [("ui.py", ubah_ui), ("pilun_kanit.py", ubah_kanit),
          ("tampilan/menu_sub_perkara.html", ubah_menu), ("tampilan/daftar.html", ubah_daftar),
          ("tampilan/dashboard.html", ubah_dashboard), ("tampilan/dashboard_kanit.html", ubah_dashboard_kanit)]


def periksa(nama, teks):
    if nama.endswith(".py"):
        compile(teks.lstrip("\ufeff"), nama, "exec")
    else:
        import jinja2
        jinja2.Environment().parse(teks)
    return True


def pasang():
    if uji() != 0:
        print("Uji tidak lulus; tidak ada yang dipasang.")
        return 1
    rencana = []
    for nama, fn in DAFTAR:
        f = AKAR / nama
        if not f.exists():
            print("Berkas tidak ada: %s. Tidak ada yang diubah." % f)
            return 1
        t = f.read_bytes().decode("utf-8")
        if TANDA in t:
            print("Sudah terpasang:", nama)
            continue
        try:
            baru = fn(t)
            periksa(nama, baru)
        except Exception as e:
            print("Dibatalkan di %s: %s: %s. Tidak ada yang diubah." % (nama, type(e).__name__, e))
            return 1
        rencana.append((nama, f, baru))
    if not rencana:
        print("Semua sudah terpasang; tidak ada yang diubah.")
        return 0
    cad = AKAR / "cadangan" / ("k206_" + time.strftime("%Y%m%d_%H%M%S"))
    for nama, f, _ in rencana:
        (cad / nama).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, cad / nama)
    ditulis = []
    try:
        for nama, f, baru in rencana:
            tmp = f.with_name(f.name + ".k206tmp")
            tmp.write_bytes(baru.encode("utf-8"))
            os.replace(tmp, f)
            ditulis.append((nama, f))
    except Exception as e:
        for nama, f in ditulis:
            shutil.copy2(cad / nama, f)
        print("Gagal menulis (%s: %s); semua berkas dikembalikan seperti semula." % (type(e).__name__, e))
        return 1
    for nama, _, _ in rencana:
        print("Diubah:", nama)
    print("Terpasang. Cadangan:", cad)
    print("Jalankan ulang PILUN supaya perubahan berlaku.")
    return 0


# ---------- uji ----------

def uji():
    hasil = []

    def cek(nama, fn):
        try:
            ok = bool(fn())
        except Exception as e:
            ok, nama = False, "%s [%s: %s]" % (nama, type(e).__name__, e)
        hasil.append(ok)
        print(("LULUS  " if ok else "GAGAL  ") + nama)

    R = [{"label": "LP/B/12/XI/2026", "status": "tahap2"},
         {"label": "LP/B/13/XI/2026", "status": "sidik"},
         {"label": "LPM/5/XI/2026", "status": "henti_lidik"},
         {"label": "LPM/6/XI/2026", "status": "lidik"},
         {"label": "SPM_BUDI_2026", "status": "rj"},
         {"label": "[ARSIP] LPM/7", "status": "naik LP", "arsip": True},
         {"label": "[ARSIP] LP lama", "status": "lidik", "arsip": True},
         {"label": "[ARSIP] x", "status": "selesai (jenis tidak tertulis)", "arsip": True}]
    cek("arsip selalu masuk LPM + Pengaduan", lambda: jenis(R[5]) == "lpm" and jenis(R[6]) == "lpm")
    cek("nomor berawalan LP dikenali sebagai LP", lambda: jenis(R[0]) == "lp" and jenis({"label": "LP_12_2026"}) == "lp")
    cek("LPM tidak terbaca sebagai LP", lambda: jenis(R[2]) == "lpm")
    cek("pengaduan (SPM) masuk LPM + Pengaduan", lambda: jenis(R[4]) == "lpm")
    cek("?selesai=1 hanya yang sudah selesai", lambda: [R.index(r) for r in saring_daftar(R, {"selesai": "1"})] == [0, 2, 4, 5, 7])
    cek("?selesai=1&selra=lp hanya LP yang selesai", lambda: saring_daftar(R, {"selesai": "1", "selra": "lp"}) == [R[0]])
    cek("tanpa parameter daftar tidak berubah", lambda: saring_daftar(R, {}) == R)
    cek("kartu: 4 LPM + Pengaduan dan 1 LP", lambda: re.findall(r">(\d+)</div>", str(kartu(R))) == ["4", "1"])

    def taut():
        h = str(kartu(R, {"kanit": 1, "unit": "Unit 1", "arsip": "0"}, "DASHBOARD KANIT Unit 1"))
        return "unit=Unit+1" in h and "arsip=0" in h and "&amp;selra=lp" in h and "&amp;selesai=1" in h
    cek("tautan kartu membawa unit dan pilihan arsip", taut)
    cek("kartu kosong menampilkan 0 dan 0", lambda: re.findall(r">(\d+)</div>", str(kartu([]))) == ["0", "0"])

    U = ('def daftar():\n    rows = []\n    s_d = _saya()   # Langkah K98: x\n    return rows\n\n'
         'def dashboard():\n    rows = []\n    arsip_k196 = {}\n'
         '    return render_template("dashboard.html", total=len(rows), per_status={},\n'
         '                           waktu="")\n')

    def tambal_ui():
        for teks in (U, U.replace("\n", "\r\n")):
            o = ubah_ui(teks)
            periksa("ui.py", o)
            if o.count(TANDA) != 2 or "selra=selra_k206, total=len(rows)," not in o:
                return False
            if ("\r\n" in teks) != ("\r\n" in o) or o.replace("\r\n", "").count("\r") or (("\r\n" in o) and "\n" in o.replace("\r\n", "")):
                return False
        return True
    cek("tambalan ui.py sah (akhir baris ikut berkas)", tambal_ui)

    K = ('def halaman():\n    rows, unit, arsip = [], "Unit 1", True\n'
         '    return render_template("dashboard_kanit.html", unit=unit, units=[],\n'
         '                           waktu="")\n')
    cek("tambalan pilun_kanit.py sah", lambda: periksa("k.py", ubah_kanit(K)) and "selra=selra_k206, unit=unit," in ubah_kanit(K))

    M = ("<div class=\"sub\">\n  <a href=\"/\"{% if request.endpoint == 'daftar' and not saya_saja %} aria-current=\"page\"{% endif %}>Daftar Laporan</a>\n"
         "  <div class=\"baris-sub\">\n    {% if saya.ok %}\n    <a>Laporan Saya</a>\n    {% endif %}\n  </div>\n</div>\n")

    def tambal_menu():
        o = ubah_menu(M)
        periksa("m.html", o)
        return (o.index("Laporan Saya") < o.index("Penyelesaian Perkara") < o.rindex("</div>\n</div>")
                and "request.args.get('selesai') != '1'" in o)
    cek("submenu Penyelesaian Perkara masuk di bawah Daftar Laporan", tambal_menu)

    D = '{% extends "kerangka.html" %}\n{% block isi %}\n<h1>Daftar Perkara</h1>\n{% endblock %}\n'
    DB = '<div class="kartu-dash">\n  <a class="kt" href="#"><div class="lbl">Tahap Tersangka</div></a>\n</div>\n'
    DK = ('<div class="dk-kartu">\n  {% for lbl, n, href, perhatian in kartu %}<a href="{{ href }}">'
          '<div class="lbl">{{ lbl }}</div></a>{% endfor %}\n</div>\n')

    def tambal_tampilan():
        a, b, c = ubah_daftar(D), ubah_dashboard(DB), ubah_dashboard_kanit(DK)
        return (periksa("a.html", a) and periksa("b.html", b) and periksa("c.html", c)
                and "Penyelesaian Perkara" in a and b.index("Tahap Tersangka") < b.index("{{ selra }}") < b.rindex("</div>")
                and c.index("{% endfor %}") < c.index("{{ selra }}") < c.rindex("</div>"))
    cek("judul halaman dan kartu di kedua dashboard sah", tambal_tampilan)

    def tolak():
        try:
            ubah_ui("x = 1\n")
        except Tolak:
            return True
        return False
    cek("jangkar tidak cocok -> ditolak tanpa mengubah", tolak)

    print("Hasil uji K206: %d dari %d lulus" % (sum(hasil), len(hasil)))
    return 0 if all(hasil) else 1


def utama(arg):
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:
        pass
    if arg and arg[0] == "pasang":
        return pasang()
    if arg and arg[0] == "uji":
        return uji()
    print("Pakai: python pilun_selra.py pasang | uji")
    return 1


if __name__ == "__main__":
    sys.exit(utama(sys.argv[1:]))