# pilun_lama_kelola.py - Langkah K197 (22 Nov 2026): halaman Data Lama (hanya pengelola).
# Isi halaman: tombol Sinkronkan dari berkas .xlsx unduhan, dan pemasangan penyidik data lama.
# Perintah:  python pilun_lama_kelola.py uji     -> uji di folder sementara + periksa jangkar, tidak menulis apa pun
#            python pilun_lama_kelola.py pasang  -> menyambung ui.py dan kerangka.html (dengan cadangan)
# Spreadsheet asli tidak disentuh. Yang ditulis hanya folder impor dan G:\My Drive\PILUN\data_lama.
import io, json, os, shutil, sys, tempfile, threading, time, traceback
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import openpyxl
import pilun_lama as L

try:
    from flask import abort, redirect, render_template_string, request
    from werkzeug.utils import secure_filename
except Exception:
    abort = redirect = render_template_string = request = secure_filename = None

AKAR = Path(r"E:\PILUN")
ALAMAT = "/developer/data-lama/"
NAMA_PETA = "pemetaan_penyidik.json"
MAKS = 40 * 1024 * 1024
TANDA = "Langkah K197"
G = None
_KUNCI = threading.Lock()
KET_GOL = {"terpasang otomatis": "cocok otomatis",
           "perlu dipilih": "cocok ke lebih dari satu orang, atau berisi dua nama",
           "orang unit lain": "cocok ke orang yang sekarang di unit lain",
           "tidak aktif": "tidak cocok dengan personel aktif"}


# ---------- pembantu ----------

def _gerbang():
    """None bila pemakai adalah pengelola; selain itu jawaban penolakan."""
    s = G("_saya")()
    if not s.get("ok"):
        return redirect("/login")
    p = s.get("peran") or []
    if isinstance(p, str):
        p = [p]
    if "pengelola" not in {str(v).strip().lower() for v in p}:
        return redirect("/?" + urlencode({"salah": "Ditolak: halaman Data Lama hanya untuk pengelola."}))
    if request.method == "POST":
        o = request.headers.get("Origin")
        if o and urlparse(o).netloc != request.host:
            abort(403)
    return None


def _ke(jangkar="", **k):
    k = {a: b for a, b in k.items() if b}
    return redirect(ALAMAT + ("?" + urlencode(k) if k else "") + jangkar)


def _berkas(nama):
    """Nama berkas di folder impor -> Path, atau None bila tidak sah."""
    nama = str(nama or "")
    if (not nama or nama != os.path.basename(nama) or not nama.lower().endswith(".xlsx")
            or nama.startswith("~$")):
        return None
    f = L.IMPOR / nama
    return f if f.is_file() else None


def _sinkron(simpan, f):
    """L.sinkron untuk satu berkas tertentu (bukan sekadar yang terbaru di folder impor)."""
    with _KUNCI:
        asli = L.berkas_terbaru
        L.berkas_terbaru = lambda: f
        try:
            return L.sinkron(simpan)
        finally:
            L.berkas_terbaru = asli


def _unit(unit):
    try:
        d = L.muat_unit(unit)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _pemetaan():
    f = L.SIMPAN / NAMA_PETA
    if not f.exists():
        return {}
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception as e:
        raise RuntimeError("Berkas %s rusak dan tidak diubah (%s)." % (NAMA_PETA, type(e).__name__))
    if not isinstance(d, dict):
        raise RuntimeError("Berkas %s tidak seperti perkiraan dan tidak diubah." % NAMA_PETA)
    return d


def _ragam(unit, peta, personel):
    """Tiap tulisan nama penyidik di unit: jumlah baris, hasil cocok otomatis, dan pilihan tersimpan."""
    hit = Counter((b.get("penyidik_teks") or "") for b in _unit(unit).get("baris") or [])
    pilih = peta.get(unit)
    pilih = pilih if isinstance(pilih, dict) else {}
    out = []
    for t, n in hit.items():
        if not t:
            continue
        gol, auto = L.pasangan(t, unit, personel)
        out.append({"teks": t, "n": n, "gol": gol, "auto": auto, "v": str(pilih.get(t) or "")})
    return out


def _perlu_semua():
    """-> (jumlah tulisan nama, jumlah baris) yang belum terpasang di semua unit."""
    peta, personel = _pemetaan(), L._personel()
    r = [x for u in L.UNIT.values() for x in _ragam(u, peta, personel) if not x["v"] and not x["auto"]]
    return len(r), sum(x["n"] for x in r)


def _pilihan(unit):
    """Personel aktif untuk dipilih: unit itu dulu, lalu unit lain. -> [(id, nama tampil)]"""
    peta, sebut = G("_peta_sebutan")(), G("_sebut")
    a = []
    for x in G("_personel_aktif")():
        if isinstance(x, dict) and x.get("id"):
            u = str(x.get("unit") or "").strip()
            a.append((0 if u == unit else 1, u, str(sebut(x["id"], peta) or x["id"]), str(x["id"])))
    a.sort(key=lambda r: (r[0], r[1], r[2].lower()))
    return [(i, nama if k == 0 else "%s (%s)" % (nama, u or "lintas unit")) for k, u, nama, i in a]


# ---------- halaman ----------

HALAMAN = """{% extends "kerangka.html" %}
{% block judul %}PILUN &mdash; Data Lama{% endblock %}
{% block isi %}
{# Langkah K198: tanda tanya di pojok kanan atas; petunjuk muncul saat mouse di atasnya. #}
{# Langkah K233: gaya Biru Dinas dan Emas ada di static/pilun.css (.k233-*). #}
<div class="k233">
<div class="kepala-hal">
  <div>
    <div class="k233-atas">Developer</div>
    <h1 class="k211-judul">Data <em>Lama</em></h1>
    <div class="sub">Arsip dari spreadsheet unit (sebelum aplikasi) &middot; hanya untuk pengelola</div>
  </div>
  <div class="k233-bantu" tabindex="0" role="button" aria-label="Petunjuk penggunaan">
    <span class="k233-bantu-ikon">?</span>
    <div class="k233-bantu-isi">
      <b>Petunjuk halaman Data Lama</b>
      <div>Halaman ini mengelola arsip laporan dari spreadsheet unit (sebelum aplikasi). Arsip hanya bisa dilihat dan bertanda [ARSIP] di Daftar Laporan.</div>
      <b class="k233-jdl">Sinkronkan (memperbarui arsip dari spreadsheet)</b>
      <ol>
        <li>Di Google Sheets: File &gt; Download &gt; Microsoft Excel (.xlsx).</li>
        <li>Di kotak "Sinkronkan dari spreadsheet", pilih berkas unduhan itu lalu tekan Sinkronkan.</li>
        <li>Baca ringkasan per unit: baru, berubah, hilang. Pada tahap ini belum ada yang disimpan.</li>
        <li>Tekan "Simpan hasil sinkron" bila sesuai, atau Batal.</li>
      </ol>
      <ul>
        <li>Spreadsheet asli tidak pernah diubah.</li>
        <li>Yang dibaca hanya tab UNIT I, II, III, IV, dan UNIT SIBUS.</li>
        <li>Baris yang hilang dari spreadsheet tetap disimpan dengan tanda hilang.</li>
        <li>Bila terlalu banyak baris hilang, unit itu ditolak dan tidak disimpan; periksa berkasnya.</li>
        <li>Berkas yang sama boleh disinkronkan berulang; hasilnya "tidak ada perubahan".</li>
      </ul>
      <b class="k233-jdl">Pemasangan penyidik</b>
      <ol>
        <li>Pilih unit. Tiap tombol unit menampilkan jumlah baris yang belum terpasang.</li>
        <li>Baris berwarna emas adalah tulisan nama yang belum terpasang ke personel.</li>
        <li>Di kolom "Dipasangkan ke", pilih satu personel aktif atau "biarkan sebagai arsip".</li>
        <li>Tekan "Simpan pemasangan".</li>
      </ol>
      <ul>
        <li>Setelah dipasangkan, laporan itu masuk Laporan Saya orang tersebut dan grafik per penyidik.</li>
        <li>Pemasangan tetap berlaku pada sinkron berikutnya.</li>
        <li>Membatalkan: kembalikan pilihan ke baris paling atas, lalu simpan.</li>
        <li>Tulisan berisi dua nama dipasangkan ke satu orang saja, yaitu penanggung jawabnya.</li>
        <li>"Tampilkan juga yang terpasang otomatis" dipakai untuk mengoreksi pasangan otomatis yang keliru.</li>
      </ul>
      <b class="k233-jdl">Catatan</b>
      <ul>
        <li>Arsip ikut dihitung di DASHBOARD, DASHBOARD KANIT, dan Status Sistem hanya bila tombol "Arsip data lama" dinyalakan.</li>
        <li>Data arsip tersimpan di G:\\My Drive\\PILUN\\data_lama; berkas unduhan disalin ke E:\\PILUN\\lokal\\impor.</li>
      </ul>
    </div>
  </div>
</div>
{% if pesan %}<div class="pesan">{{ pesan }}</div>{% endif %}
{% if salah %}<div class="salah">{{ salah }}</div>{% endif %}

<div class="k233-kartu">
  <h2>Sinkronkan dari spreadsheet</h2>
  <div class="k233-gulir"><table class="k233-tbl">
    <thead><tr><th>Unit</th><th>Baris tersimpan</th><th>Tidak ada lagi di spreadsheet</th><th>Terakhir disinkronkan</th><th>Berkas sumber</th></tr></thead>
    <tbody>
    {% for u, n, hilang, kapan, sumber in keadaan %}<tr><td>{{ u }}</td><td class="k233-angka">{{ n }}</td><td class="k233-angka">{{ hilang }}</td><td>{{ kapan }}</td><td class="k233-kc">{{ sumber }}</td></tr>{% endfor %}
    </tbody>
  </table></div>
  <form method="post" action="/developer/data-lama/unggah" enctype="multipart/form-data" class="k233-unggah">
    <input type="file" name="berkas" accept=".xlsx" required>
    <button type="submit" class="k233-utama">Sinkronkan</button>
  </form>
  <div class="k233-kc">Unduh spreadsheet sebagai .xlsx (File &gt; Download &gt; Microsoft Excel), pilih berkasnya, lalu tekan Sinkronkan. Ringkasan tampil lebih dulu; belum ada yang disimpan sampai Anda menyetujuinya. Spreadsheet asli tidak disentuh.</div>
  {% if terbaru %}<div class="k233-kc">Berkas terbaru di folder impor: {{ terbaru }} &middot; <a href="{{ terbaru_href }}">periksa berkas ini</a></div>{% endif %}
  {% if ring %}
  <h3>Ringkasan berkas {{ berkas }}</h3>
  <div class="k233-gulir"><table class="k233-tbl">
    <thead><tr><th>Unit</th><th>Baris</th><th>Baru</th><th>Berubah</th><th>Hilang</th><th>Muncul lagi</th><th>Keterangan</th></tr></thead>
    <tbody>
    {% for r in ring %}<tr>{% for v in r %}<td>{{ v }}</td>{% endfor %}</tr>{% endfor %}
    </tbody>
  </table></div>
  {% if bisa %}
  <form method="post" action="/developer/data-lama/simpan" class="k233-bar">
    <input type="hidden" name="berkas" value="{{ berkas }}">
    <button type="submit" class="k233-utama">Simpan hasil sinkron</button>
    <a class="k233-tb" href="/developer/data-lama/">Batal</a>
  </form>
  {% else %}<div class="k233-kc k233-sela">Tidak ada yang perlu disimpan dari berkas ini.</div>{% endif %}
  {% endif %}
</div>

<div class="k233-kartu" id="pasang">
  <h2>Pemasangan penyidik</h2>
  <div class="k233-kc">Tulisan nama di spreadsheet yang belum terpasang ke personel. Baris yang belum terpasang tetap tampil sebagai arsip, tetapi tidak masuk Laporan Saya dan grafik per penyidik.</div>
  <div class="k233-bar">
    {% for u, n, href, aktif in tab %}<a class="k233-tab{% if aktif %} k233-aktif{% endif %}" href="{{ href }}" title="{{ n }} baris belum terpasang">{{ u }} <em{% if n %} class="k233-ada"{% endif %}>{{ n }}</em></a>{% endfor %}
  </div>
  {% if ragam %}
  <form method="post" action="/developer/data-lama/pasang">
    <input type="hidden" name="unit" value="{{ unit }}">
    <input type="hidden" name="n" value="{{ ragam|length }}">
    {% if semua %}<input type="hidden" name="semua" value="1">{% endif %}
    <table class="k233-tbl">
      <thead><tr><th>Tulisan di spreadsheet</th><th>Baris</th><th>Keadaan</th><th>Dipasangkan ke</th></tr></thead>
      <tbody>
      {% for x in ragam %}
      <tr{% if x.perlu %} class="k233-perlu"{% endif %}>
        <td>{{ x.teks }}<input type="hidden" name="t{{ loop.index0 }}" value="{{ x.teks }}"></td>
        <td class="k233-angka">{{ x.n }}</td>
        <td class="k233-kc">{{ x.ket }}</td>
        <td><select name="p{{ loop.index0 }}">
          <option value="">{{ x.kosong }}</option>
          <option value="-"{% if x.v == '-' %} selected{% endif %}>biarkan sebagai arsip</option>
          {% if x.lain %}<option value="{{ x.v }}" selected>{{ x.lain }}</option>{% endif %}
          {% for i, nama in pilihan %}<option value="{{ i }}"{% if i == x.v %} selected{% endif %}>{{ nama }}</option>{% endfor %}
        </select></td>
      </tr>
      {% endfor %}
      </tbody>
    </table>
    <div class="k233-bar"><button type="submit" class="k233-utama">Simpan pemasangan {{ unit }}</button></div>
  </form>
  {% else %}<div class="k233-kc k233-sela">Tidak ada tulisan nama yang perlu dipasangkan di {{ unit }}.</div>{% endif %}
  <div class="k233-kc"><a href="{{ semua_href }}">{{ 'Tampilkan hanya yang belum terpasang otomatis' if semua else 'Tampilkan juga yang terpasang otomatis' }}</a>{% if kosong %} &middot; {{ kosong }} baris di {{ unit }} kolom penyidiknya kosong dan tidak bisa dipasangkan dari sini.{% endif %}</div>
</div>
</div>
{% endblock %}"""


def _susun():
    a = request.args
    pesan, salah = a.get("pesan", ""), a.get("salah", "")
    units = list(L.UNIT.values())
    keadaan = []
    for u in units:
        d = _unit(u)
        b = d.get("baris") or []
        hilang = sum(1 for x in b if x.get("hilang"))
        keadaan.append((u, len(b) - hilang, hilang, d.get("disinkronkan") or "belum pernah", d.get("sumber") or "-"))

    ring, bisa, berkas = None, False, a.get("berkas", "")
    if berkas:
        f = _berkas(berkas)
        if f is None:
            salah = salah or "Berkas itu tidak ada di folder impor."
        else:
            try:
                _, out = _sinkron(False, f)
                ring = [(r["unit"],) + tuple(r.get(k, "-") for k in ("total", "baru", "berubah", "hilang", "kembali"))
                        + (r.get("ket", ""),) for r in out]
                bisa = any(r.get("ket") == "belum disimpan" for r in out)
            except Exception as e:
                salah = "Berkas tidak bisa dibaca: %s: %s" % (type(e).__name__, e)
    try:
        t = L.berkas_terbaru()
    except Exception:
        t = None
    terbaru = t.name if t else ""

    try:
        peta = _pemetaan()
    except RuntimeError as e:
        peta, salah = {}, (salah or str(e))
    personel = L._personel()
    data = {u: _ragam(u, peta, personel) for u in units}
    perlu = {u: sum(x["n"] for x in data[u] if not x["v"] and not x["auto"]) for u in units}
    unit, semua = a.get("unit", ""), bool(a.get("semua"))
    if unit not in units:
        unit = next((u for u in units if perlu[u]), units[0])
    pil = _pilihan(unit)
    ids = {i for i, _ in pil}
    sebut, ps = G("_sebut"), G("_peta_sebutan")()
    ragam = []
    for x in data[unit]:
        if not (semua or x["v"] or not x["auto"]):
            continue
        lain = ""
        if x["v"] not in ("", "-") and x["v"] not in ids:
            lain = "%s (tidak aktif)" % (sebut(x["v"], ps) or x["v"])
        ragam.append(dict(x, perlu=not x["v"] and not x["auto"], ket=KET_GOL.get(x["gol"], x["gol"]), lain=lain,
                          kosong=("otomatis: %s" % (sebut(x["auto"], ps) or x["auto"])) if x["auto"] else "belum dipasangkan"))
    ragam.sort(key=lambda x: (not x["perlu"], -x["n"], x["teks"]))

    def href(u, s):
        q = {"unit": u}
        if s:
            q["semua"] = 1
        return ALAMAT + "?" + urlencode(q) + "#pasang"

    kosong = sum(1 for b in _unit(unit).get("baris") or [] if not (b.get("penyidik_teks") or ""))
    return render_template_string(
        HALAMAN, pesan=pesan, salah=salah, keadaan=keadaan, ring=ring, bisa=bisa, berkas=berkas, terbaru=terbaru,
        terbaru_href=ALAMAT + "?" + urlencode({"berkas": terbaru}), unit=unit, semua=semua, ragam=ragam, pilihan=pil,
        tab=[(u, perlu[u], href(u, semua), u == unit) for u in units], semua_href=href(unit, not semua), kosong=kosong)


def halaman():
    g = _gerbang()
    return g if g is not None else _susun()


def unggah():
    g = _gerbang()
    if g is not None:
        return g
    up = request.files.get("berkas")
    if up is None or not up.filename or not up.filename.lower().endswith(".xlsx"):
        return _ke(salah="Pilih berkas .xlsx hasil unduhan dari Google Sheets.")
    L.IMPOR.mkdir(parents=True, exist_ok=True)
    nama = "unggah_%s_%s" % (time.strftime("%Y%m%d_%H%M%S"), secure_filename(up.filename) or "berkas.xlsx")
    if not nama.lower().endswith(".xlsx"):
        nama += ".xlsx"
    t = L.IMPOR / (nama + ".tmp")
    try:
        up.save(str(t))
        if t.stat().st_size > MAKS:
            raise ValueError("berkas lebih besar dari 40 MB")
        with open(t, "rb") as h:
            wb = openpyxl.load_workbook(h, read_only=True)
            ada = [x for x in L.UNIT if x in wb.sheetnames]
            wb.close()
        if not ada:
            raise ValueError("tidak ada tab UNIT I sampai UNIT SIBUS di berkas ini")
        os.replace(t, L.IMPOR / nama)
    except Exception as e:
        try:
            t.unlink()
        except Exception:
            pass
        return _ke(salah="Berkas ditolak: %s" % (e if isinstance(e, ValueError) else "bukan berkas .xlsx yang sah"))
    return _ke(berkas=nama)


def simpan():
    g = _gerbang()
    if g is not None:
        return g
    f = _berkas(request.form.get("berkas", ""))
    if f is None:
        return _ke(salah="Berkas itu tidak ada di folder impor. Tidak ada yang disimpan.")
    try:
        nama, out = _sinkron(True, f)
    except Exception as e:
        return _ke(salah="Sinkron gagal, tidak ada yang disimpan: %s: %s" % (type(e).__name__, e))
    jadi = [r for r in out if r.get("ket") == "disimpan"]
    tolak = [r["unit"] for r in out if str(r.get("ket", "")).startswith("DITOLAK")]
    pesan = "Sinkron dari %s: %d unit disimpan (baru %d, berubah %d, hilang %d)." % (
        nama, len(jadi), sum(r["baru"] for r in jadi), sum(r["berubah"] for r in jadi), sum(r["hilang"] for r in jadi))
    salah = ("Ditolak dan tidak disimpan: %s (terlalu banyak baris hilang; periksa berkasnya)." % ", ".join(tolak)) if tolak else ""
    return _ke(pesan=pesan, salah=salah)


def pasang_penyidik():
    g = _gerbang()
    if g is not None:
        return g
    unit = request.form.get("unit", "")
    semua = "1" if request.form.get("semua") else ""
    if unit not in L.UNIT.values():
        return _ke(salah="Unit tidak dikenal. Tidak ada yang disimpan.")
    try:
        peta = _pemetaan()
    except RuntimeError as e:
        return _ke("#pasang", unit=unit, semua=semua, salah=str(e))
    pu = peta.get(unit)
    pu = dict(pu) if isinstance(pu, dict) else {}
    dikenal = {(b.get("penyidik_teks") or "") for b in _unit(unit).get("baris") or []}
    boleh = {i for i, _ in _pilihan(unit)} | {"", "-"}
    try:
        n = min(int(request.form.get("n", "0")), 5000)
    except Exception:
        n = 0
    ubah = 0
    for i in range(n):
        t, v = request.form.get("t%d" % i, ""), request.form.get("p%d" % i, "")
        if not t or t not in dikenal or (v not in boleh and v != pu.get(t)):
            continue
        if v and pu.get(t) != v:
            pu[t] = v
            ubah += 1
        elif not v and t in pu:
            del pu[t]
            ubah += 1
    if ubah:
        peta[unit] = pu
        L._tulis(L.SIMPAN / NAMA_PETA, peta)
        L._CACHE["kunci"] = None
    return _ke("#pasang", unit=unit, semua=semua,
               pesan=("Pemasangan %s disimpan: %d tulisan nama diubah." % (unit, ubah)) if ubah
               else "Tidak ada pemasangan yang berubah.")


def init_app(app, ambil):
    global G
    G = ambil
    app.add_url_rule(ALAMAT, "data_lama", halaman)
    app.add_url_rule(ALAMAT + "unggah", "data_lama_unggah", unggah, methods=["POST"])
    app.add_url_rule(ALAMAT + "simpan", "data_lama_simpan", simpan, methods=["POST"])
    app.add_url_rule(ALAMAT + "pasang", "data_lama_pasang", pasang_penyidik, methods=["POST"])


# ---------- pemasang ----------

A_UI = '    print("PILUN_ARSIP gagal dimuat:", _pilun_arsip_err)\n'
B_UI = (A_UI + '\n# Langkah K197 (22 Nov 2026): halaman Data Lama untuk pengelola (pilun_lama_kelola.py). Hapus blok ini untuk mematikannya.\n'
        'try:\n'
        '    import pilun_lama_kelola as _pilun_lama_kelola\n'
        '    _pilun_lama_kelola.init_app(app, lambda _n: globals()[_n])\n'
        '    app.config["PILUN_LAMA_KELOLA"] = True\n'
        'except Exception as _pilun_lama_kelola_err:\n'
        '    print("PILUN_LAMA_KELOLA gagal dimuat:", _pilun_lama_kelola_err)\n')
MENU = """          {# Langkah K197: halaman Data Lama (sinkron spreadsheet dan pemasangan penyidik). Hanya pengelola. #}
          {% if config.get('PILUN_LAMA_KELOLA') %}<a href="/developer/data-lama/"{% if _jalur.startswith('/developer/data-lama') %} aria-current="page"{% endif %}><span class="ic"><svg viewBox="0 0 24 24"><path d="M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3v12c0 1.7-3.6 3-8 3s-8-1.3-8-3zm2 3.2V12c.9.6 3.2 1.1 6 1.1s5.1-.5 6-1.1V9.2c-1.5.6-3.6.9-6 .9s-4.5-.3-6-.9z"/></svg></span><span class="lbl">Data Lama</span></a>{% endif %}
"""


def tambal_ui(teks):
    """-> (teks baru, None) | (teks, 'sudah') | (None, alasan). Tidak menulis apa pun."""
    if TANDA in teks:
        return teks, "sudah"
    if teks.count(A_UI) != 1:
        return None, "jangkar blok K196 ditemukan %d kali (seharusnya 1)" % teks.count(A_UI)
    return teks.replace(A_UI, B_UI), None


def sisip_menu(teks):
    """Menambah tautan Data Lama sebagai butir terakhir sub menu DEVELOPER."""
    if TANDA in teks:
        return teks, "sudah"
    if teks.count("</nav>") != 1:
        return None, "</nav> ditemukan %d kali (seharusnya 1)" % teks.count("</nav>")
    i = teks.index("</nav>")
    j = teks.rfind("</div>", 0, i)
    if j < 0 or "/developer/" not in teks[:j] or "</details>" not in teks[j:i]:
        return None, "susunan menu DEVELOPER tidak seperti perkiraan"
    k = teks.rfind("\n", 0, j) + 1
    return teks[:k] + MENU + teks[k:], None


def siapkan():
    """Membaca dua sasaran dan menghitung isi barunya. Tidak menulis apa pun. -> (rencana, masalah)."""
    rencana, masalah = [], []
    for f, fn, jenis in ((AKAR / "ui.py", tambal_ui, "py"), (AKAR / "tampilan" / "kerangka.html", sisip_menu, "html")):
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
    """Setelah pemasangan: menyusun halaman Data Lama dengan data sungguhan. Isi halaman tidak ditampilkan."""
    sys.path.insert(0, str(AKAR))
    import ui
    m = getattr(ui, "_pilun_lama_kelola", None)
    if m is None:
        raise RuntimeError("ui.py tidak memuat pilun_lama_kelola")
    with ui.app.test_request_context(ALAMAT):
        h = m._susun()
    if "Pemasangan penyidik" not in h or ALAMAT + "unggah" not in h:
        raise RuntimeError("halaman Data Lama tidak tersusun seperti perkiraan")
    return m._perlu_semua()


def pasang():
    rencana, masalah = siapkan()
    if masalah:
        print("BERHENTI, tidak ada berkas yang diubah:")
        for x in masalah:
            print("  " + x)
        return 1
    tulis = [(f, b) for f, b, k in rencana if b is not None]
    if not tulis:
        print("K197 sudah terpasang; tidak ada yang diubah.")
        return 0
    cad = AKAR / "cadangan" / ("k197_" + time.strftime("%Y%m%d_%H%M%S"))
    for f, b in tulis:
        tujuan = cad / f.relative_to(AKAR)
        tujuan.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, tujuan)
    for f, b in tulis:
        t = f.with_name(f.name + ".k197tmp")
        t.write_bytes(b)
        os.replace(t, f)
    try:
        n_ragam, n_baris = cek()
    except BaseException:
        traceback.print_exc()
        for f, b in tulis:
            shutil.copy2(cad / f.relative_to(AKAR), f)
        print("BERHENTI: pemeriksaan setelah pemasangan gagal. Semua berkas sudah dikembalikan seperti semula.")
        return 1
    print("K197 terpasang di %d berkas: %s" % (len(tulis), ", ".join(f.name for f, b in tulis)))
    print("Halaman Data Lama tersusun. Belum terpasang: %d tulisan nama, %d baris." % (n_ragam, n_baris))
    print("Cadangan: %s" % cad)
    print('Membatalkan: xcopy /E /Y "%s\\*" "%s\\"' % (cad, AKAR))
    print("Aplikasi perlu dihidupkan ulang supaya perubahan terbaca.")
    return 0


# ---------- uji ----------

def uji():
    global G
    from flask import Flask
    asli = (L.SIMPAN, L.IMPOR, L.G, G, L.berkas_terbaru)
    tmp = Path(tempfile.mkdtemp(prefix="k197_uji_"))
    hasil = []

    def catat(nama, ok):
        hasil.append(bool(ok))
        print("  [%s] %s" % ("LULUS" if ok else "GAGAL", nama))

    try:
        L.SIMPAN, L.IMPOR = tmp / "data_lama", tmp / "impor"
        L.IMPOR.mkdir()
        (tmp / "tpl").mkdir()
        (tmp / "tpl" / "kerangka.html").write_text("{% block isi %}{% endblock %}", encoding="utf-8")
        L._CACHE["kunci"] = None
        orang = [{"id": "p1", "nama": "BUDI SANTOSO", "unit": "Unit 2"}, {"id": "p2", "nama": "ANI WIJAYA", "unit": "Unit 2"},
                 {"id": "p3", "nama": "CITRA DEWI", "unit": "Unit 3"}]
        PENGELOLA = {"ok": True, "id": "p9", "peran": ["pengelola"], "unit": ""}
        keadaan = {"saya": PENGELOLA}
        fungsi = {"_personel_aktif": lambda: orang, "_peta_sebutan": lambda: {},
                  "_sebut": lambda i, p=None: ("Nama " + str(i)) if i else "", "_saya": lambda: keadaan["saya"]}
        ambil = lambda n: fungsi[n]
        L.G = ambil
        app = Flask("k197_uji", template_folder=str(tmp / "tpl"))
        init_app(app, ambil)
        c = app.test_client()
        JUDUL = ["NO", "LPM", "KASUS", "PELAPOR", "TERLAPOR", "TINDAK LANJUT", "HAMBATAN", "PENYIDIK", "KET"]

        def B(no, pel, pny, ket):
            return [no, "LPM/%d/I/2025/RES TANGGAL %d JANUARI 2025" % (no, no + 4), "PENIPUAN", pel, "TERLAPOR",
                    "LIDIK", "NIHIL", pny, ket]

        DATA = [B(1, "PELAPOR A", "BRIPKA BUDI SANTOSO", ""), B(2, "PELAPOR B", "CITRA", ""),
                B(3, "PELAPOR C", "ORANG LAMA", "HL"), B(4, "PELAPOR D", "CITRA", "")]

        def buat(tab):
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = tab
            ws.append(JUDUL)
            for r in DATA:
                ws.append(r)
            b = io.BytesIO()
            wb.save(b)
            return b.getvalue()

        def kirim(isi, nama):
            return c.post(ALAMAT + "unggah", data={"berkas": (io.BytesIO(isi), nama)}, content_type="multipart/form-data")

        def lok(h):
            return h.headers.get("Location", "")

        def peta_kini():
            f = L.SIMPAN / NAMA_PETA
            return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None

        keadaan["saya"] = {"ok": False}
        h1 = c.get(ALAMAT)
        keadaan["saya"] = {"ok": True, "id": "p1", "peran": ["kanit"], "unit": "Unit 2"}
        h2, h3 = c.get(ALAMAT), c.post(ALAMAT + "simpan", data={"berkas": "x.xlsx"})
        h4 = c.post(ALAMAT + "pasang", data={"unit": "Unit 2", "n": "1", "t0": "CITRA", "p0": "p3"})
        keadaan["saya"] = PENGELOLA
        h5 = c.get(ALAMAT)
        catat("hanya pengelola: yang belum masuk ke login, peran lain ditolak dan tidak mengubah apa pun",
              h1.status_code == 302 and "/login" in lok(h1) and all(h.status_code == 302 and "salah=" in lok(h) for h in (h2, h3, h4))
              and not L.SIMPAN.exists() and h5.status_code == 200 and b"Pemasangan penyidik" in h5.data)

        t = [kirim(b"bukan excel", "catatan.txt"), kirim(buat("PPA"), "ppa.xlsx"), kirim(b"rusak", "rusak.xlsx")]
        catat("berkas bukan .xlsx, tanpa tab unit, atau rusak ditolak dan tidak tertinggal di folder impor",
              all(h.status_code == 302 and "salah=" in lok(h) for h in t) and not list(L.IMPOR.iterdir()))

        h = kirim(buat("UNIT II"), "DATA (1).xlsx")
        nama = (parse_qs(urlparse(lok(h)).query).get("berkas") or [""])[0]
        p = c.get(ALAMAT + "?" + urlencode({"berkas": nama}))
        catat("Sinkronkan: berkas masuk folder impor, ringkasan tampil, belum ada yang disimpan",
              nama.startswith("unggah_") and (L.IMPOR / nama).is_file() and p.status_code == 200
              and b"belum disimpan" in p.data and (ALAMAT + "simpan").encode() in p.data and not L.SIMPAN.exists())

        h = c.post(ALAMAT + "simpan", data={"berkas": nama})
        f2 = L._berkas_unit("Unit 2")
        ok = h.status_code == 302 and "pesan=" in lok(h) and f2.exists() and len(L.muat_unit("Unit 2")["baris"]) == 4
        isi = f2.read_bytes() if f2.exists() else b""
        c.post(ALAMAT + "simpan", data={"berkas": nama})
        p = c.get(ALAMAT + "?" + urlencode({"berkas": nama}))
        catat("Simpan hasil sinkron menyimpan 4 baris; diulang tidak membuat data ganda",
              ok and f2.read_bytes() == isi and b"tidak ada perubahan" in p.data and (ALAMAT + "simpan").encode() not in p.data)

        t = [c.post(ALAMAT + "simpan", data={"berkas": x}) for x in ("..\\" + nama, "../" + nama, "tidakada.xlsx", "")]
        catat("nama berkas di luar folder impor atau yang tidak ada ditolak",
              all("salah=" in lok(h) for h in t) and f2.read_bytes() == isi and L.berkas_terbaru is asli[4])

        p = c.get(ALAMAT + "?" + urlencode({"unit": "Unit 2"}))
        q = c.get(ALAMAT + "?" + urlencode({"unit": "Unit 2", "semua": 1}))
        catat("layar pemasangan: hanya tulisan yang belum terpasang; yang otomatis tampil bila diminta",
              b'value="CITRA"' in p.data and b'value="ORANG LAMA"' in p.data and b"3 baris belum terpasang" in p.data
              and b'value="BRIPKA BUDI SANTOSO"' not in p.data and b'value="BRIPKA BUDI SANTOSO"' in q.data)

        h = c.post(ALAMAT + "pasang", data={"unit": "Unit 2", "n": "2", "t0": "CITRA", "p0": "p3",
                                            "t1": "ORANG LAMA", "p1": "-"})
        catat("pemasangan tersimpan dan langsung dipakai Daftar Laporan dan Laporan Saya",
              h.status_code == 302 and peta_kini() == {"Unit 2": {"CITRA": "p3", "ORANG LAMA": "-"}}
              and len(L.baris_daftar("p3")) == 2 and len(L.baris_daftar("p1")) == 1)

        c.post(ALAMAT + "pasang", data={"unit": "Unit 2", "n": "3", "t0": "CITRA", "p0": "", "t1": "ORANG LAMA",
                                        "p1": "tidak-ada", "t2": "TIDAK DIKENAL", "p2": "p1"})
        h = c.post(ALAMAT + "pasang", data={"unit": "Unit 9", "n": "1", "t0": "CITRA", "p0": "p3"})
        catat("pemasangan bisa dibatalkan; personel, tulisan, atau unit yang tidak dikenal diabaikan",
              peta_kini() == {"Unit 2": {"ORANG LAMA": "-"}} and L.baris_daftar("p3") == [] and "salah=" in lok(h))

        h = c.post(ALAMAT + "pasang", data={"unit": "Unit 2", "n": "1", "t0": "CITRA", "p0": "p3"},
                   headers={"Origin": "http://jahat.example"})
        catat("kiriman dari situs lain ditolak", h.status_code == 403 and peta_kini() == {"Unit 2": {"ORANG LAMA": "-"}})

        u1, k1 = tambal_ui("try:\n    pass\nexcept Exception:\n" + A_UI)
        palsu = ('<nav>\n      <details>\n        <summary>DEVELOPER</summary>\n        <div class="sub">\n'
                 '          <a href="/developer/akun/">x</a>\n        </div>\n      </details>\n      {% endif %}\n    </nav>\n')
        m1, k2 = sisip_menu(palsu)
        ok = k1 is None and B_UI in u1 and k2 is None
        if ok:
            compile(u1, "palsu.py", "exec")
        catat("penyambung: blok ui.py dan butir menu di tempat yang benar, bisa diulang, berhenti bila jangkar tidak ada",
              ok and tambal_ui(u1)[1] == "sudah" and tambal_ui("x = 1\n")[0] is None
              and m1.index("/developer/akun/") < m1.index("/developer/data-lama/") < m1.index("</div>")
              and sisip_menu(m1)[1] == "sudah" and sisip_menu("<p>x</p>")[0] is None
              and sisip_menu("<div></div><nav></nav>")[0] is None)

        rencana, masalah = siapkan()
        for f, b, k in rencana:
            print("      %s: %s" % (f.name, k))
        for x in masalah:
            print("      MASALAH %s" % x)
        catat("ui.py dan kerangka.html asli terbaca dan jangkarnya cocok (belum ada yang ditulis)",
              not masalah and len(rencana) == 2)
    except Exception:
        traceback.print_exc()
        hasil.append(False)
    finally:
        L.SIMPAN, L.IMPOR, L.G, G, L.berkas_terbaru = asli
        L._CACHE["kunci"] = None
        shutil.rmtree(tmp, ignore_errors=True)
    print("UJI K197: %d dari %d lulus%s" % (sum(hasil), len(hasil), "" if all(hasil) else "  <-- ADA YANG GAGAL"))
    return 0 if all(hasil) else 1


def utama(arg):
    if arg[:1] == ["uji"]:
        return uji()
    if arg[:1] == ["pasang"]:
        return pasang()
    print("Perintah: python pilun_lama_kelola.py uji | pasang")
    return 1


if __name__ == "__main__":
    try:
        kode = utama(sys.argv[1:])
    except BaseException:
        traceback.print_exc()
        kode = 1
    sys.exit(kode)