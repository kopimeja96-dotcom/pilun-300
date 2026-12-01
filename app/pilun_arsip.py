# pilun_arsip.py - Langkah K196 (22 Nov 2026): tombol "hitung arsip", panel arsip, tanda warna arsip,
# dan Daftar Laporan yang menampilkan 200 baris dulu.
# Perintah:  python pilun_arsip.py uji     -> uji + periksa jangkar di berkas asli, tidak menulis apa pun
#            python pilun_arsip.py pasang  -> menyambung (dengan cadangan); dikembalikan sendiri bila gagal
# Tidak menyentuh Drive, perkara.json, data_lama, maupun spreadsheet.
import os, shutil, sys, time, traceback
from pathlib import Path
from urllib.parse import urlencode

try:
    from flask import redirect, request
    from markupsafe import Markup
except Exception:
    redirect = request = Markup = None

AKAR = Path(r"E:\PILUN")
TAMPILAN = AKAR / "tampilan"
KUE = "pilun_arsip"
BATAS = 200
TANDA = "Langkah K196"
G = None


# ---------- bagian yang dipakai aplikasi ----------

def nyala():
    """True bila pengguna menyalakan tombol hitung arsip (diingat sampai browser ditutup)."""
    try:
        return request.cookies.get(KUE) == "1"
    except Exception:
        return False


def saring_daftar(rows, a):
    """Dipanggil ui.daftar: ?arsip=0 hanya perkara aplikasi, ?arsip=1 hanya arsip data lama."""
    v = a.get("arsip", "")
    if v == "0":
        return [r for r in rows if not r.get("arsip")]
    if v == "1":
        return [r for r in rows if r.get("arsip")]
    return rows


def untuk_dashboard(semua):
    """-> (baris yang dihitung DASHBOARD, keterangan untuk tombol dan panel arsip)."""
    n = nyala()
    arsip = [r for r in semua if r.get("arsip")]
    rows = list(semua) if n else [r for r in semua if not r.get("arsip")]
    unit, status = {}, {}
    for r in arsip:
        u = unit.setdefault(str(r.get("unit") or ""), [0, 0])
        u[0] += 1
        if r.get("status") != "lidik":
            u[1] += 1
        s = str(r.get("status") or "")
        status[s] = status.get(s, 0) + 1
    return rows, {
        "hitung": n, "q": None if n else "0", "total": len(arsip),
        "unit": [(u, v[0], v[0] - v[1], v[1], "/?" + urlencode({"arsip": 1, "unit": u}))
                 for u, v in sorted(unit.items())],
        "status": [(s, k, "/?" + urlencode({"arsip": 1, "status": s}))
                   for s, k in sorted(status.items(), key=lambda x: (-x[1], x[0]))]}


def _tombol():
    """Tombol geser untuk templat: {{ arsip_tombol() }}."""
    n = nyala()
    kembali = (request.full_path or "/dashboard").rstrip("?")
    href = "/arsip-hitung?" + urlencode({"nyala": "0" if n else "1", "kembali": kembali})
    return Markup(
        '<div class="arsip-tombol" style="margin:10px 0">'
        '<a href="%s" role="switch" aria-checked="%s" title="Klik untuk %s" '
        'style="display:inline-flex;align-items:center;gap:8px;text-decoration:none;color:inherit;font-size:13px">'
        '<span style="display:inline-block;position:relative;width:38px;height:20px;border-radius:10px;background:%s">'
        '<span style="position:absolute;top:2px;left:%s;width:16px;height:16px;border-radius:50%%;background:#fff"></span></span>'
        '<span>Arsip data lama: <b>%s</b></span></a></div>'
    ) % (href, "true" if n else "false", "mematikan" if n else "menyalakan",
         "#26a269" if n else "#9aa0a6", "20px" if n else "2px", "ikut dihitung" if n else "tidak dihitung")


def _ubah():
    s = G("_saya")()
    if not s.get("ok"):
        return redirect("/login")
    k = request.args.get("kembali", "") or "/dashboard"
    if not k.startswith("/") or k.startswith("//") or "\\" in k:
        k = "/dashboard"
    r = redirect(k)
    if request.args.get("nyala") == "1":
        r.set_cookie(KUE, "1", samesite="Lax", httponly=True)
    else:
        r.delete_cookie(KUE)
    return r


def init_app(app, ambil):
    global G
    G = ambil
    app.add_url_rule("/arsip-hitung", "arsip_hitung", _ubah)
    app.add_template_global(_tombol, "arsip_tombol")


# ---------- sambungan: (nama, teks lama, teks baru, jumlah kemunculan) ----------

UI = [
    ("saringan daftar",
     '        rows = _pilun_kanit.saring_daftar(rows, request.args)\n    except Exception:\n        pass\n',
     '        rows = _pilun_kanit.saring_daftar(rows, request.args)\n    except Exception:\n        pass\n'
     '    try:      # Langkah K196: ?arsip=0 hanya perkara aplikasi, ?arsip=1 hanya arsip data lama\n'
     '        rows = _pilun_arsip.saring_daftar(rows, request.args)\n'
     '    except Exception:\n'
     '        pass\n', 1),
    ("awal dashboard",
     '    rows = _rows_daftar(None)\n    per_status, per_unit = {}, {}\n',
     '    semua_k196 = _rows_daftar(None)      # Langkah K196: arsip dihitung hanya bila tombolnya dinyalakan\n'
     '    try:\n'
     '        rows, arsip_k196 = _pilun_arsip.untuk_dashboard(semua_k196)\n'
     '    except Exception:\n'
     '        rows, arsip_k196 = semua_k196, {}\n'
     '    per_status, per_unit = {}, {}\n', 1),
    ("kiriman dashboard",
     'perlu=(belum + lain)[:12], rows=rows,',
     'perlu=(belum + lain)[:12], rows=semua_k196, arsip=arsip_k196,', 1),
    ("status sistem",
     '"jumlah_indeks": len(_rows_daftar(None)),',
     '"jumlah_indeks": len([_r for _r in _rows_daftar(None) if request.cookies.get("pilun_arsip") == "1" or not _r.get("arsip")]), '
     '"jumlah_arsip": len([_r for _r in _rows_daftar(None) if _r.get("arsip")]), '
     '"arsip_hitung": request.cookies.get("pilun_arsip") == "1",', 1),
    ("blok K195",
     '    print("PILUN_LAMA gagal dimuat:", _pilun_lama_err)\n',
     '    print("PILUN_LAMA gagal dimuat:", _pilun_lama_err)\n'
     '\n# Langkah K196 (22 Nov 2026): tombol hitung arsip dan panel arsip (pilun_arsip.py). Hapus blok ini untuk mematikannya.\n'
     'try:\n'
     '    import pilun_arsip as _pilun_arsip\n'
     '    _pilun_arsip.init_app(app, lambda _n: globals()[_n])\n'
     '    app.config["PILUN_ARSIP"] = True\n'
     'except Exception as _pilun_arsip_err:\n'
     '    print("PILUN_ARSIP gagal dimuat:", _pilun_arsip_err)\n', 1),
]

KANIT = [
    ("baris dashboard kanit",
     '    semua = G("_rows_daftar")(None)\n',
     '    semua = G("_rows_daftar")(None)\n'
     '    try:      # Langkah K196: arsip data lama dihitung hanya bila tombolnya dinyalakan\n'
     '        import pilun_arsip as _pa\n'
     '        arsip = _pa.nyala()\n'
     '    except Exception:\n'
     '        arsip = True\n'
     '    if not arsip:\n'
     '        semua = [r for r in semua if not r.get("arsip")]\n', 1),
    ("tautan kartu kanit",
     'dict({"kanit": 1, "unit": unit}, pesan=',
     'dict({"kanit": 1, "unit": unit} if arsip else {"kanit": 1, "unit": unit, "arsip": "0"}, pesan=', 1),
    ("tautan batang kanit",
     '        q = {"kanit": 1, "unit": unit, "pj": pid}\n',
     '        q = {"kanit": 1, "unit": unit, "pj": pid}\n'
     '        if not any(r.get("arsip") for r in rows):      # K196: tanpa arsip, daftar juga tanpa arsip\n'
     '            q["arsip"] = "0"\n', 1),
]

DAFTAR = [
    ("baris tabel",
     '<tr class="baris" tabindex="0" data-href=',
     '<tr class="baris{% if r.arsip %} arsip{% endif %}"{% if loop.index > 200 %} hidden{% endif %} tabindex="0" data-href=', 1),
    ("gaya tabel",
     '<style>#tbl_perkara tr[hidden]{display:none}</style>',
     '<style>#tbl_perkara tr[hidden]{display:none}#lebih_bar[hidden]{display:none}'
     '#tbl_perkara tr.arsip td{background:rgba(229,165,10,.13)}'
     '#tbl_perkara tr.arsip td:first-child{box-shadow:inset 4px 0 0 #e5a50a}</style>', 1),
    ("keterangan saringan",
     '<span id="cari_saring"></span>',
     '''<span id="cari_saring"></span>
  {# Langkah K196: keterangan bila daftar hanya berisi arsip atau hanya perkara aplikasi. #}
  {% if request.args.get('arsip') in ('0', '1') %}<span class="kecil">Hanya {{ 'arsip data lama' if request.args.get('arsip') == '1' else 'perkara aplikasi' }} &middot; <a href="{{ url_for('daftar') }}">tampilkan semua</a></span>{% endif %}''', 1),
    ("akhir tabel",
     '</tbody></table>',
     '''</tbody></table>
{# Langkah K196: hanya 200 baris yang digambar dulu supaya halaman cepat; cari dan urutkan tetap menjangkau semuanya. #}
<div class="bar" id="lebih_bar" hidden><span class="kecil" id="lebih_ket"></span> <button type="button" id="lebih_tombol">Tampilkan 200 lagi</button> <button type="button" id="lebih_semua">Tampilkan semua</button></div>''', 1),
    ("fungsi saring",
     "function saring(){",
     "var batas=200,lb=document.getElementById('lebih_bar'),lk=document.getElementById('lebih_ket');\n"
     "  function lebih(n){if(!lb)return;lb.hidden=!(n>batas);if(lk)lk.textContent=n>batas?('Menampilkan '+batas+' dari '+n+' laporan. Cari dan urutkan tetap menjangkau semuanya.'):'';}\n"
     "  function saring(){", 1),
    ("putaran baris",
     "rs.forEach(function(tr){",
     "Array.prototype.forEach.call(t.tBodies[0].querySelectorAll('tr.baris'),function(tr){", 1),
    ("sembunyikan baris",
     "tr.hidden=!ok;if(ok)n++;",
     "if(ok)n++;tr.hidden=!ok||n>batas;", 1),
    ("jumlah hasil",
     "hasil.textContent=ada?(n+' dari '+rs.length+' laporan tampil'):'';",
     "hasil.textContent=ada?(n+' dari '+rs.length+' laporan tampil'):'';lebih(n);", 1),
    ("tombol lebih",
     "c.addEventListener('input',saring);",
     "c.addEventListener('input',saring);\n"
     "  var l1=document.getElementById('lebih_tombol'),l2=document.getElementById('lebih_semua');\n"
     "  if(l1)l1.addEventListener('click',function(){batas+=200;saring();});\n"
     "  if(l2)l2.addEventListener('click',function(){batas=1e9;saring();});\n"
     "  window._pilunSaring=saring;", 1),
    ("setelah mengurutkan",
     "kini=v;",
     "kini=v;if(window._pilunSaring)window._pilunSaring();", 1),
]

DASH = [
    ("tombol dan gaya",
     '<div class="kartu-dash">',
     '''{# Langkah K196: tombol hitung arsip. arsip_q dipakai tautan kartu supaya Daftar Laporan ikut tersaring. #}
{% set arsip_q = (arsip.q if arsip else none) %}
<style>
  .dc-butir.dc-arsip{background:#fff4ce;box-shadow:inset 4px 0 0 #e5a50a}
  .arsip-panel{background:#fff8e1;border-left:4px solid #e5a50a;border-radius:10px;padding:12px 16px;margin:18px 0}
  .arsip-panel summary{cursor:pointer;font-weight:700;font-size:15px}
</style>
{% if arsip_tombol is defined %}{{ arsip_tombol() }}{% endif %}
<div class="kartu-dash">''', 1),
    ("kartu total",
     '''href="{{ url_for('daftar') }}"><div class="angka">{{ total }}</div>''',
     '''href="{{ url_for('daftar', arsip=arsip_q) }}"><div class="angka">{{ total }}</div>''', 1),
    ("tautan status",
     "url_for('daftar', status=",
     "url_for('daftar', arsip=arsip_q, status=", 5),
    ("tautan unit",
     "url_for('daftar', unit=",
     "url_for('daftar', arsip=arsip_q, unit=", 1),
    ("hasil cari",
     '''<a class="dc-butir" href="{{ url_for('detail', p=r.path) }}"''',
     '''<a class="dc-butir{% if r.arsip %} dc-arsip{% endif %}" href="{{ url_for('detail', p=r.path) }}"''', 1),
    ("panel arsip",
     "{# Langkah K174: panel 'Perlu perhatian' dihapus",
     '''{# Langkah K196: panel arsip data lama, terpisah dari perkara aplikasi; bisa dibuka dan ditutup. #}
{% if arsip and arsip.total %}
<details class="arsip-panel">
  <summary>Arsip data lama (sebelum aplikasi) &middot; {{ arsip.total }} laporan</summary>
  <div class="kecil" style="margin:8px 0">Disalin dari spreadsheet unit dan hanya bisa dilihat. {{ 'Saat ini ikut dihitung pada angka di atas.' if arsip.hitung else 'Saat ini tidak ikut dihitung pada angka di atas.' }}</div>
  <div class="dua-dash">
    <table class="tbl-dash"><tr><th>Unit</th><th>Jumlah</th><th>Masih lidik</th><th>Selesai</th></tr>
      {% for u, n, jalan, beres, href in arsip.unit %}<tr><td><a href="{{ href }}">{{ u or '(tanpa unit)' }}</a></td><td>{{ n }}</td><td>{{ jalan }}</td><td>{{ beres }}</td></tr>{% endfor %}
    </table>
    <table class="tbl-dash"><tr><th>Status</th><th>Jumlah</th></tr>
      {% for s, n, href in arsip.status %}<tr><td><a href="{{ href }}">{{ s }}</a></td><td>{{ n }}</td></tr>{% endfor %}
    </table>
  </div>
  <div style="margin-top:10px"><a href="/?arsip=1">Buka semua arsip di Daftar Laporan</a></div>
</details>
{% endif %}

{# Langkah K174: panel 'Perlu perhatian' dihapus''', 1),
]

DEV = [
    ("baris indeks",
     '<tr><td>Indeks lokal</td><td>{{ info.jumlah_indeks }} perkara &middot; {{ info.ukuran_db }}</td></tr>',
     '''<tr><td>Indeks lokal</td><td>{{ info.jumlah_indeks }} perkara{% if info.arsip_hitung %} (termasuk {{ info.jumlah_arsip }} arsip){% endif %} &middot; {{ info.ukuran_db }}</td></tr>
    {# Langkah K196: arsip data lama ditampilkan terpisah; tombolnya menentukan ikut dihitung atau tidak. #}
    <tr><td>Arsip data lama</td><td>{{ info.jumlah_arsip }} laporan{% if arsip_tombol is defined %}{{ arsip_tombol() }}{% endif %}</td></tr>''', 1),
]

SISIP_KANIT = ("\n{# Langkah K196: tombol hitung arsip data lama. #}\n"
               "{% if arsip_tombol is defined %}{{ arsip_tombol() }}{% endif %}")


def terapkan(teks, daftar):
    """-> (teks baru, None) | (teks, 'sudah') | (None, alasan). Tidak menulis apa pun."""
    if TANDA in teks:
        return teks, "sudah"
    for nama, lama, baru, jml in daftar:
        if teks.count(lama) != jml:
            return None, "jangkar '%s' ditemukan %d kali (seharusnya %d)" % (nama, teks.count(lama), jml)
    for nama, lama, baru, jml in daftar:
        teks = teks.replace(lama, baru)
    return teks, None


def sisip_kanit(teks):
    if TANDA in teks:
        return teks, "sudah"
    i = teks.find("</h1>")
    if i >= 0:
        i += len("</h1>")
    else:
        j = teks.find("{% block isi %}")
        if j < 0:
            return None, "tidak ada </h1> maupun {% block isi %}"
        i = j + len("{% block isi %}")
    return teks[:i] + SISIP_KANIT + teks[i:], None


def _sasaran():
    return [(AKAR / "ui.py", lambda t: terapkan(t, UI), "py"),
            (AKAR / "pilun_kanit.py", lambda t: terapkan(t, KANIT), "py"),
            (TAMPILAN / "daftar.html", lambda t: terapkan(t, DAFTAR), "html"),
            (TAMPILAN / "dashboard.html", lambda t: terapkan(t, DASH), "html"),
            (TAMPILAN / "developer.html", lambda t: terapkan(t, DEV), "html"),
            (TAMPILAN / "dashboard_kanit.html", sisip_kanit, "html")]


def siapkan():
    """Membaca semua sasaran dan menghitung isi barunya. Tidak menulis apa pun. -> (rencana, masalah)."""
    rencana, masalah = [], []
    for f, fn, jenis in _sasaran():
        try:
            mentah = f.read_bytes().decode("utf-8")
        except Exception as e:
            masalah.append("%s: tidak terbaca (%s)" % (f.name, e))
            continue
        crlf = "\r\n" in mentah
        baru, ket = fn(mentah.replace("\r\n", "\n"))
        if baru is None:
            masalah.append("%s: %s" % (f.name, ket))
            continue
        if ket == "sudah":
            rencana.append((f, None, "sudah terpasang"))
            continue
        try:
            if jenis == "py":
                compile(baru.lstrip("\ufeff"), f.name, "exec")
            else:
                import jinja2
                jinja2.Environment().parse(baru)
        except Exception as e:
            masalah.append("%s: hasil sambungan tidak sah (%s)" % (f.name, e))
            continue
        rencana.append((f, (baru.replace("\n", "\r\n") if crlf else baru).encode("utf-8"), "siap disambung"))
    return rencana, masalah


def cek():
    """Setelah pemasangan: menyusun tiga halaman dengan data sungguhan. Isi halaman tidak ditampilkan."""
    sys.path.insert(0, str(AKAR))
    import ui
    from flask import render_template
    pa = getattr(ui, "_pilun_arsip", None)
    if pa is None or getattr(ui, "_pilun_kanit", None) is None:
        raise RuntimeError("ui.py tidak memuat pilun_arsip atau pilun_kanit")

    def harus(ok, apa):
        if not ok:
            raise RuntimeError("pemeriksaan gagal: " + apa)

    for kue in ("", KUE + "=1"):
        with ui.app.test_request_context("/dashboard", headers={"Cookie": kue} if kue else None):
            semua = ui._rows_daftar(None)
            for r in semua:
                r.setdefault("tunjuk", False)
            n_arsip = sum(1 for r in semua if r.get("arsip"))
            rows, info = pa.untuk_dashboard(semua)
            harus(info["hitung"] == bool(kue) and len(rows) == (len(semua) if kue else len(semua) - n_arsip),
                  "jumlah baris yang dihitung")
            per_status, per_unit = {}, {}
            for r in rows:
                per_status[r["status"]] = per_status.get(r["status"], 0) + 1
                u = r["unit"] or "(belum ada unit)"
                per_unit[u] = per_unit.get(u, 0) + 1
            h = render_template("dashboard.html", total=len(rows), per_status=per_status, urut_status=ui.STATUS,
                                per_unit=sorted(per_unit.items(), key=lambda x: (-x[1], x[0])), belum_tunjuk=0,
                                perlu=[], rows=semua, arsip=info, waktu="", pesan="", salah="")
            harus(("arsip=0" in h) == (not kue), "tautan kartu DASHBOARD")
            harus(('<details class="arsip-panel">' in h) == (n_arsip > 0), "panel arsip DASHBOARD")
            harus(h.count("dc-butir dc-arsip") == n_arsip, "tanda arsip di Cari laporan")
            harus("/arsip-hitung?" in h, "tombol hitung arsip di DASHBOARD")
            h = render_template("daftar.html", rows=semua, n=len(semua), personel="", sumber="", boleh_buat=False,
                                alasan_buat="", pesan="", salah="")
            harus(h.count('class="baris arsip"') == n_arsip, "tanda arsip di Daftar Laporan")
            harus(h.count(' hidden tabindex="0"') == max(0, len(semua) - BATAS), "batas 200 baris Daftar Laporan")
            h = render_template("developer.html", minta=[], aktif=[], waktu="", pesan="", salah="",
                                info={"python": "", "program": "", "perkara_dir": "", "port_hidup": True,
                                      "kunci_ada": True, "jumlah_indeks": len(rows), "jumlah_file": 0, "ukuran_db": "",
                                      "konflik": [], "langganan_aktif": 0, "langganan_minta": 0,
                                      "jumlah_arsip": n_arsip, "arsip_hitung": bool(kue)})
            harus("Arsip data lama" in h and "/arsip-hitung?" in h, "baris arsip di Status Sistem")
    return n_arsip


def pasang():
    rencana, masalah = siapkan()
    if masalah:
        print("BERHENTI, tidak ada berkas yang diubah:")
        for m in masalah:
            print("  " + m)
        return 1
    tulis = [(f, b) for f, b, k in rencana if b is not None]
    if not tulis:
        print("K196 sudah terpasang; tidak ada yang diubah.")
        return 0
    cad = AKAR / "cadangan" / ("k196_" + time.strftime("%Y%m%d_%H%M%S"))
    for f, b in tulis:
        tujuan = cad / f.relative_to(AKAR)
        tujuan.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, tujuan)
    for f, b in tulis:
        t = f.with_name(f.name + ".k196tmp")
        t.write_bytes(b)
        os.replace(t, f)
    try:
        n_arsip = cek()
    except BaseException:
        traceback.print_exc()
        for f, b in tulis:
            shutil.copy2(cad / f.relative_to(AKAR), f)
        print("BERHENTI: pemeriksaan setelah pemasangan gagal. Semua berkas sudah dikembalikan seperti semula.")
        return 1
    print("K196 terpasang di %d berkas: %s" % (len(tulis), ", ".join(f.name for f, b in tulis)))
    print("Pemeriksaan halaman lulus (DASHBOARD, Daftar Laporan, Status Sistem; %d arsip)." % n_arsip)
    print("Cadangan: %s" % cad)
    print('Membatalkan: xcopy /E /Y "%s\\*" "%s\\"' % (cad, AKAR))
    print("Aplikasi perlu dihidupkan ulang supaya perubahan terbaca.")
    return 0


# ---------- uji ----------

def uji():
    global G
    from flask import Flask
    asli = G
    hasil = []

    def catat(nama, ok):
        hasil.append(bool(ok))
        print("  [%s] %s" % ("LULUS" if ok else "GAGAL", nama))

    try:
        keadaan = {"ok": True}
        fungsi = {"_saya": lambda: {"ok": keadaan["ok"]}}
        app = Flask("k196_uji")
        init_app(app, lambda n: fungsi[n])
        app.add_url_rule("/lihat", "lihat", lambda: "NYALA" if nyala() else "MATI")
        app.add_url_rule("/tombol", "tombol", lambda: str(_tombol()))
        c = app.test_client()
        catat("bawaan: arsip tidak dihitung", c.get("/lihat").data == b"MATI")
        h = c.get("/arsip-hitung?nyala=1&kembali=/dashboard%3Fx%3D1")
        catat("menyalakan: kembali ke halaman asal dan pilihan diingat",
              h.status_code == 302 and h.headers.get("Location", "").endswith("/dashboard?x=1")
              and c.get("/lihat").data == b"NYALA")
        t = c.get("/tombol").data.decode("utf-8")
        catat("tombol menampilkan keadaan nyala dan tautan untuk mematikan",
              'aria-checked="true"' in t and "nyala=0" in t and "ikut dihitung" in t)
        c.get("/arsip-hitung?nyala=0&kembali=/dashboard")
        catat("mematikan: arsip kembali tidak dihitung", c.get("/lihat").data == b"MATI")
        h = c.get("/arsip-hitung?nyala=0&kembali=//jahat.example/x")
        lok = h.headers.get("Location", "")
        catat("alamat kembali ke luar aplikasi ditolak", lok.endswith("/dashboard") and "jahat" not in lok)
        keadaan["ok"] = False
        h = c.get("/arsip-hitung?nyala=1&kembali=/dashboard")
        catat("yang belum masuk diarahkan ke login dan tidak mengubah apa pun",
              h.status_code == 302 and "/login" in h.headers.get("Location", "") and "Set-Cookie" not in h.headers)
        keadaan["ok"] = True

        semua = [{"path": "a", "status": "masuk", "unit": "Unit 1"},
                 {"path": "lama:1", "status": "lidik", "unit": "Unit 1", "arsip": True},
                 {"path": "lama:2", "status": "naik LP", "unit": "Unit 2", "arsip": True}]
        with app.test_request_context("/dashboard"):
            r0, i0 = untuk_dashboard(semua)
        with app.test_request_context("/dashboard", headers={"Cookie": KUE + "=1"}):
            r1, i1 = untuk_dashboard(semua)
        catat("DASHBOARD: arsip dihitung hanya saat tombol nyala; panel arsip selalu terisi",
              len(r0) == 1 and i0["q"] == "0" and not i0["hitung"] and len(r1) == 3 and i1["q"] is None
              and i1["hitung"] and i0["total"] == 2 and i0["unit"][0][:4] == ("Unit 1", 1, 1, 0)
              and i0["unit"][1][:4] == ("Unit 2", 1, 0, 1) and len(i0["status"]) == 2)
        catat("Daftar Laporan: arsip=0 hanya aplikasi, arsip=1 hanya arsip, tanpa itu semuanya",
              len(saring_daftar(semua, {"arsip": "0"})) == 1 and len(saring_daftar(semua, {"arsip": "1"})) == 2
              and len(saring_daftar(semua, {})) == 3)

        contoh = [("x", "X\n", "X\n# " + TANDA + "\n", 1)]
        baru, ket = terapkan("a\nX\nb\n", contoh)
        s1, k1 = sisip_kanit("{% block isi %}\n<h1>J</h1>\n<p>x</p>")
        s2, k2 = sisip_kanit("{% block isi %}\n<p>x</p>")
        catat("penyambung: bisa diulang, berhenti bila jangkar tidak ada, tombol Kanit di bawah judul",
              ket is None and TANDA in baru and terapkan(baru, contoh)[1] == "sudah"
              and terapkan("a\n", contoh)[0] is None and terapkan("X\nX\n", contoh)[0] is None
              and k1 is None and s1.index("</h1>") < s1.index("arsip_tombol") < s1.index("<p>x</p>")
              and k2 is None and s2.index("block isi") < s2.index("arsip_tombol") < s2.index("<p>x</p>")
              and sisip_kanit("kosong")[0] is None and sisip_kanit(s1)[1] == "sudah")

        rencana, masalah = siapkan()
        for f, b, k in rencana:
            print("      %s: %s" % (f.name, k))
        for m in masalah:
            print("      MASALAH %s" % m)
        catat("enam berkas asli terbaca dan semua jangkar cocok (belum ada yang ditulis)",
              not masalah and len(rencana) == 6)
    except Exception:
        traceback.print_exc()
        hasil.append(False)
    finally:
        G = asli
    print("UJI K196: %d dari %d lulus%s" % (sum(hasil), len(hasil), "" if all(hasil) else "  <-- ADA YANG GAGAL"))
    return 0 if all(hasil) else 1


def utama(arg):
    if arg[:1] == ["uji"]:
        return uji()
    if arg[:1] == ["pasang"]:
        return pasang()
    print("Perintah: python pilun_arsip.py uji | pasang")
    return 1


if __name__ == "__main__":
    try:
        kode = utama(sys.argv[1:])
    except BaseException:
        traceback.print_exc()
        kode = 1
    sys.exit(kode)