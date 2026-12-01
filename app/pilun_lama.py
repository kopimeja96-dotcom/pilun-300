# pilun_lama.py - data lama (spreadsheet unit) untuk PILUN. Langkah K195, menggantikan pembaca K194.
# Perintah:  python pilun_lama.py uji             -> uji di folder sementara, tidak menyentuh Drive/ui.py
#            python pilun_lama.py sinkron         -> ringkasan saja, tidak menyimpan
#            python pilun_lama.py sinkron simpan  -> menyimpan ke G:\My Drive\PILUN\data_lama
#            python pilun_lama.py pasang          -> menyambung ke ui.py (dengan cadangan)
# Spreadsheet asli tidak pernah disentuh; yang dibaca hanya *.xlsx terbaru di E:\PILUN\lokal\impor.
import colorsys, datetime, hashlib, json, os, re, shutil, sys, tempfile, time, traceback
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode

import openpyxl

try:
    from flask import abort, redirect, render_template_string, request
except Exception:
    abort = redirect = render_template_string = request = None

AKAR = Path(r"E:\PILUN")
IMPOR = AKAR / "lokal" / "impor"
SIMPAN = Path(r"G:\My Drive\PILUN\data_lama")
AWALAN = "lama:"
G = None
UNIT = {"UNIT I": "Unit 1", "UNIT II": "Unit 2", "UNIT III": "Unit 3", "UNIT IV": "Unit 4", "UNIT SIBUS": "Unit 5"}
WARNA_SELESAI = {"Unit 1": {"merah"}, "Unit 2": {"kuning", "hijau"}, "Unit 3": {"kuning"},
                 "Unit 4": {"kuning"}, "Unit 5": {"kuning"}}
STATUS_TAMPIL = {"lidik": "lidik", "hl": "henti_lidik", "rj": "rj", "naik": "naik LP",
                 "tak_tertulis": "selesai (jenis tidak tertulis)"}
STATUS_NAMA = {"lidik": "masih lidik", "hl": "henti lidik", "naik": "naik LP/naik sidik", "rj": "RJ",
               "tak_tertulis": "selesai, jenis tidak tertulis"}
SELESAI_LAMA = ("naik LP", "selesai (jenis tidak tertulis)")
BANDING = ("kasus", "terlapor", "penyidik_teks", "ket", "tgl", "tahun", "sumber_tgl", "warna", "status")
SUB = {"LIDIK", "SIDIK", "HAP I", "HAP II", "RJ"}
PANGKAT = {"AIPTU", "AIPDA", "BRIPKA", "BRIGPOL", "BRIGADIR", "BRIPTU", "BRIPDA", "IPTU", "IPDA", "AKP",
           "KOMPOL", "BHARADA", "BHARATU", "BHARAKA", "ABRIP", "ABRIPTU", "ABRIPDA", "PENATA", "PENGATUR", "PNS"}
BLN = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MEI": 5, "JUN": 6, "JUL": 7, "AGU": 8, "AGS": 8, "AGT": 8,
       "SEP": 9, "OKT": 10, "NOV": 11, "NOP": 11, "DES": 12}
BLN_PENDEK = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split()
BULAN = ("JANUARI|FEBRUARI|MARET|APRIL|MEI|JUNI|JULI|AGUSTUS|SEPTEMBER|OKTOBER|NOVEMBER|NOPEMBER|DESEMBER|"
         "JAN|FEB|MAR|APR|JUN|JUL|AGU|AGS|AGT|SEPT|SEP|OKT|NOV|NOP|DES")
RE_TGL1 = re.compile(r"(?<![\w./\-])(\d{1,2})\s*([/\-.])\s*(\d{1,2})\s*\2\s*((?:19|20)?\d{2})(?![\w/])")
RE_TGL2 = re.compile(r"(?<!\d)(\d{1,2})\s+(%s)\.?\s+((?:19|20)\d{2})(?!\d)" % BULAN)
RE_THN = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
RE_PENANDA = re.compile(r"^(?:TAHUN|TH\.?)?\s*((?:19|20)\d\d)(?:\.0)?$")
RE_BANYAK = re.compile(r"[>/&]|\bDAN\b")
_CACHE = {"kunci": None, "t": 0.0, "rows": [], "peta": {}}


# ---------- membaca spreadsheet ----------

def kosong(v):
    return v is None or (isinstance(v, str) and not v.strip())


def norm(v):
    return "" if kosong(v) else " ".join(str(v).split()).upper()


def warna(cell):
    """Golongan warna isian sel: merah, kuning, hijau, lain, atau None."""
    try:
        f = cell.fill
        if f is None or f.fill_type != "solid" or f.fgColor is None or f.fgColor.type != "rgb":
            return None
        s = str(f.fgColor.rgb).upper()
        if s in ("00000000", "FFFFFFFF", "00FFFFFF") or len(s) < 6:
            return None
        r, g, b = (int(s[-6:][k:k + 2], 16) / 255.0 for k in (0, 2, 4))
        h, sat, val = colorsys.rgb_to_hsv(r, g, b)
        if sat < 0.12 or val < 0.3:
            return "lain"
        if h < 0.045 or h > 0.95:
            return "merah"
        if 0.11 <= h <= 0.19:
            return "kuning"
        if 0.22 <= h <= 0.45:
            return "hijau"
        return "lain"
    except Exception:
        return None


def baca_tanggal(v):
    """Mengembalikan (tanggal ISO atau '', tahun atau '')."""
    if isinstance(v, datetime.date):
        return v.strftime("%Y-%m-%d"), str(v.year)
    s = norm(v)
    calon = []
    for m in RE_TGL2.finditer(s):
        calon.append((m.start(), int(m.group(1)), BLN[m.group(2)[:3]], int(m.group(3))))
    for m in RE_TGL1.finditer(s):
        y = int(m.group(4))
        calon.append((m.start(), int(m.group(1)), int(m.group(3)), y + 2000 if y < 100 else y))
    for _, d, b, y in sorted(calon):
        try:
            return datetime.date(y, b, d).isoformat(), str(y)
        except ValueError:
            pass
    m = RE_THN.search(s)
    return "", (m.group(0) if m else "")


def baca_status(ket, tindak, sidik, wrn, unit):
    for s in (ket, tindak):
        if re.search(r"\bRJ\b", s):
            return "rj"
        if re.search(r"\bNAIK\b|\bTERBIT LP\b|^LP$", s):
            return "naik"
        if re.search(r"\bHL\b|HENTI LIDIK|CABUT|\bSP\W?3\b", s):
            return "hl"
    if any(re.search(r"\bSIDIK\b", s or "") for s in (ket, tindak, sidik)):   # Langkah K205: SIDIK / NAIK SIDIK di kolom mana pun = Naik LP
        return "naik"
    if wrn in WARNA_SELESAI[unit]:
        return "tak_tertulis"
    return "lidik"


def baca_tab(ws, unit):
    """Mengembalikan (daftar baris, jumlah baris judul terulang yang dilewati)."""
    sel = [list(r) for r in ws.iter_rows()]
    rows = [[c.value for c in r] for r in sel]
    j = next((i for i, r in enumerate(rows[:20]) if any(norm(v) == "LPM" for v in r)), None)
    if j is None:
        raise ValueError("baris judul (sel bertulisan LPM) tidak ditemukan di tab %s" % ws.title)
    bawah = rows[j + 1] if j + 1 < len(rows) else []
    c0 = next(c for c, v in enumerate(rows[j]) if norm(v) == 'LPM')
    if c0 < len(bawah) and norm(bawah[c0]) not in ('', 'LPM'):
        bawah = []      # baris di bawah judul berisi data, bukan subjudul
    kol = {}
    for c, v in enumerate(rows[j]):
        a, b = norm(v), (norm(bawah[c]) if c < len(bawah) else "")
        nama = b if b in SUB else a
        if nama and nama not in kol:
            kol[nama] = c
    cL = kol["LPM"]
    awal = j + 2 if any(norm(x) in SUB for x in bawah) else j + 1
    kolom_judul = sorted(kol.values())
    k_tindak = next((n for n in ("LIDIK", "TINDAK LAJUT", "TINDAK LANJUT") if n in kol), None)
    hasil, lewati, tahun_kini, hit = [], 0, "", Counter()
    for i, r in enumerate(rows):
        isi = [v for v in r if not kosong(v)]
        if 1 <= len(isi) <= 2:
            m = next((x for x in (RE_PENANDA.match(norm(v)) for v in isi) if x), None)
            if m:
                tahun_kini = m.group(1)
                continue
        if i < awal or kosong(r[cL]):
            continue
        if sum(1 for n, c in kol.items() if n not in SUB and norm(r[c]) == n) >= 2:
            lewati += 1
            continue

        def ambil(nama):
            return norm(r[kol[nama]]) if nama and nama in kol else ""

        n = Counter(warna(sel[i][c]) for c in kolom_judul)
        n.pop(None, None)
        wrn = None
        if n:
            w, k = n.most_common(1)[0]
            wrn = w if k >= 3 else None
        tgl, thn = baca_tanggal(r[cL])
        sumber = "lengkap" if tgl else ("tahun dari teks" if thn else ("tahun dari penanda" if tahun_kini else "tanpa tahun"))
        lpm, pelapor = norm(r[cL]), ambil("PELAPOR")
        hit[(lpm, pelapor)] += 1
        urutan = hit[(lpm, pelapor)]
        kunci = "|".join((unit, lpm, pelapor, str(urutan)))
        hasil.append({
            "id": hashlib.sha1(kunci.encode("utf-8")).hexdigest()[:12], "urutan": urutan,
            "unit": unit, "baris": i + 1, "lpm": lpm, "kasus": ambil("KASUS"),
            "pelapor": pelapor, "terlapor": ambil("TERLAPOR"), "penyidik_teks": ambil("PENYIDIK"),
            "ket": ambil("KET"), "tgl": tgl, "tahun": thn or tahun_kini, "sumber_tgl": sumber, "warna": wrn,
            "status": baca_status(ambil("KET"), ambil(k_tindak), ambil("SIDIK"), wrn, unit),
        })
    return hasil, lewati


def berkas_terbaru():
    berkas = [f for f in IMPOR.glob("*.xlsx") if not f.name.startswith("~$")]
    return max(berkas, key=lambda f: f.stat().st_mtime) if berkas else None


def baca_berkas(path):
    """Mengembalikan {unit: (daftar baris, baris judul dilewati)} untuk tab yang ada."""
    wb = openpyxl.load_workbook(path, data_only=True)
    return {unit: baca_tab(wb[tab], unit) for tab, unit in UNIT.items() if tab in wb.sheetnames}


# ---------- penyidik ----------

def token(v):
    return frozenset(t for t in re.findall(r"[A-Z']+", norm(v)) if len(t) >= 3 and t not in PANGKAT)


def _personel():
    """Daftar (kata nama, unit, id) personel aktif."""
    if G is not None:
        data = G("_personel_aktif")()
    else:
        sys.path.insert(0, str(AKAR))
        import ui
        data = ui._personel_aktif()
    data = [p for p in data if isinstance(p, dict)]
    kunci = next((k for k in ("nama", "nama_lengkap", "name") if any(p.get(k) for p in data)), None)
    if not kunci:
        return []
    return [(token(p.get(kunci)), str(p.get("unit") or "").strip(), str(p.get("id") or ""))
            for p in data if p.get(kunci) and token(p.get(kunci))]


def pasangan(teks, unit, personel):
    """-> (golongan, id personel atau ''). Hanya cocok tepat satu orang di unit yang sama yang dipasang."""
    if not teks:
        return "kosong", ""
    if RE_BANYAK.search(teks):
        return "perlu dipilih", ""
    t = token(teks)
    calon = [(u, i) for p, u, i in personel if t and (t <= p or p <= t)]
    if len(calon) == 1:
        return ("terpasang otomatis", calon[0][1]) if calon[0][0] == unit else ("orang unit lain", "")
    return ("perlu dipilih" if calon else "tidak aktif"), ""


# ---------- simpanan dan sinkron ----------

def _berkas_unit(unit):
    return SIMPAN / ("unit_%s.json" % unit.split()[-1])


def muat_unit(unit):
    f = _berkas_unit(unit)
    if not f.exists():
        return None
    return json.loads(f.read_text(encoding="utf-8"))


def _tulis(f, data):
    f.parent.mkdir(parents=True, exist_ok=True)
    t = f.with_name(f.name + ".tmp")
    t.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    json.loads(t.read_text(encoding="utf-8"))
    if f.exists():
        shutil.copy2(f, f.with_name(f.name + ".bak"))
    os.replace(t, f)


def bandingkan(baru, lama, kini):
    """-> (gabungan, ringkasan). Baris yang hilang dari spreadsheet tetap disimpan dengan tanda."""
    lama_id = {b["id"]: b for b in lama}
    baru_id = {b["id"] for b in baru}
    r = {"total": len(baru), "baru": 0, "berubah": 0, "hilang": 0, "kembali": 0}
    gab = []
    for b in baru:
        b = dict(b, hilang=False)
        l = lama_id.get(b["id"])
        if l is None:
            r["baru"] += 1
            b["pertama"] = kini
        else:
            b["pertama"] = l.get("pertama", "")
            if l.get("hilang"):
                r["kembali"] += 1
            elif any(l.get(k) != b.get(k) for k in BANDING):
                r["berubah"] += 1
        gab.append(b)
    for l in lama:
        if l["id"] not in baru_id:
            if not l.get("hilang"):
                r["hilang"] += 1
            gab.append(dict(l, hilang=True))
    return gab, r


def sinkron(simpan=False):
    """-> (nama berkas, daftar ringkasan per unit). Tanpa simpan=True tidak ada yang ditulis."""
    f = berkas_terbaru()
    if f is None:
        raise RuntimeError("tidak ada berkas .xlsx di %s" % IMPOR)
    data = baca_berkas(f)
    kini = time.strftime("%Y-%m-%d %H:%M:%S")
    out = []
    for tab, unit in UNIT.items():
        if unit not in data:
            out.append({"unit": unit, "baris": [], "ket": "tab %s tidak ada di berkas; dilewati" % tab})
            continue
        baru = data[unit][0]
        lama = (muat_unit(unit) or {}).get("baris") or []
        gab, r = bandingkan(baru, lama, kini)
        r.update(unit=unit, baris=gab)
        aktif = sum(1 for l in lama if not l.get("hilang"))
        if aktif and (not baru or r["hilang"] > max(5, aktif // 5)):
            r["ket"] = "DITOLAK: terlalu banyak baris hilang, kemungkinan berkas salah atau tab kosong"
        elif gab == lama:
            r["ket"] = "tidak ada perubahan"
        elif simpan:
            _tulis(_berkas_unit(unit), {"versi": 1, "unit": unit, "sumber": f.name, "disinkronkan": kini, "baris": gab})
            r["ket"] = "disimpan"
        else:
            r["ket"] = "belum disimpan"
        out.append(r)
    _CACHE["kunci"] = None
    return f.name, out


# ---------- baris untuk Daftar Laporan dan dashboard ----------

def _tampil_tgl(b):
    if b.get("tgl"):
        y, m, d = b["tgl"].split("-")
        return "%d %s %s" % (int(d), BLN_PENDEK[int(m) - 1], y)
    return b.get("tahun") or ""


def _muat_semua():
    ada = SIMPAN.is_dir()
    kunci = (str(SIMPAN), tuple((f.name, f.stat().st_mtime_ns) for f in sorted(SIMPAN.glob("*.json"))) if ada else ())
    if _CACHE["kunci"] == kunci and time.time() - _CACHE["t"] < 10:
        return _CACHE["rows"], _CACHE["peta"]
    rows, peta = [], {}
    _milik = _k235_milik()   # Langkah K235: baris yang ditulis PILUN ke spreadsheet tidak tampil lagi sebagai arsip
    if ada:
        personel = _personel()
        peta_sebut, sebut = G("_peta_sebutan")(), G("_sebut")
        try:
            pemetaan = json.loads((SIMPAN / "pemetaan_penyidik.json").read_text(encoding="utf-8"))
        except Exception:
            pemetaan = {}
        for unit in UNIT.values():
            d = muat_unit(unit)
            if not d:
                continue
            pilih, cache = (pemetaan.get(unit) or {}), {}
            for b in d.get("baris") or []:
                if (unit, b.get("lpm") or "", b.get("pelapor") or "") in _milik:
                    continue
                t = b.get("penyidik_teks") or ""
                if t not in cache:
                    v = pilih.get(t)
                    pid = "" if v == "-" else (str(v) if v else pasangan(t, unit, personel)[1])
                    cache[t] = (pid, (str(sebut(pid, peta_sebut) or pid) if pid else t))
                pid, nama = cache[t]
                st = STATUS_TAMPIL.get(b.get("status"), "lidik")
                label = "[ARSIP] " + (b.get("lpm") or "")[:90] + (" (tidak ada lagi di spreadsheet)" if b.get("hilang") else "")
                rows.append({"path": AWALAN + b["id"], "label": label, "status": st, "status_simpan": st,
                             "unit": unit, "pj": pid, "pj_nama": nama, "pelapor": b.get("pelapor") or "",
                             "terlapor": b.get("terlapor") or "", "tgl_iso": b.get("tgl") or "",
                             "tgl_tampil": _tampil_tgl(b), "diubah": d.get("disinkronkan") or "",
                             "pidana": b.get("kasus") or "", "tunjuk": False, "arsip": True})
                peta[b["id"]] = (b, d, pid, nama)
    _CACHE.update(kunci=kunci, t=time.time(), rows=rows, peta=peta)
    return rows, peta


def _k235_milik():
    """Langkah K235: {(unit, lpm, pelapor)} baris spreadsheet yang ditulis PILUN (pilun_sinkron.py)."""
    try:
        d = json.loads((SIMPAN / "sinkron_pilun.json").read_text(encoding="utf-8"))
        return {(x.get("unit"), x.get("lpm"), x.get("pelapor")) for x in d["baris"].values()}
    except Exception:
        return set()


def baris_daftar(personel=None):
    """Dipanggil ui._rows_daftar. Mengembalikan salinan baris data lama; personel = saringan Laporan Saya."""
    rows, _ = _muat_semua()
    if personel:
        rows = [r for r in rows if r["pj"] and str(r["pj"]) == str(personel)]
    return [dict(r) for r in rows]


HALAMAN = """<!doctype html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Data lama - PILUN</title><style>
body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#1c2330;min-height:100vh;display:flex;align-items:center;justify-content:center}
.kotak{background:#fff;color:#1b1f24;max-width:680px;width:92%;margin:24px 0;border-radius:10px;padding:22px 26px;box-shadow:0 10px 40px rgba(0,0,0,.45)}
h1{font-size:17px;margin:0 0 12px;line-height:1.4;word-break:break-word}
.cat{background:#fff4ce;border-left:4px solid #c88a00;padding:9px 12px;margin:0 0 12px;font-size:14px}
table{width:100%;border-collapse:collapse;font-size:14px}
th{text-align:left;width:38%;color:#57606a;font-weight:600;vertical-align:top;padding:6px 10px 6px 0;border-bottom:1px solid #e6e8eb}
td{padding:6px 0;border-bottom:1px solid #e6e8eb;word-break:break-word}
.bawah{text-align:right;margin:16px 0 0}
.tb{display:inline-block;background:#1a5fb4;color:#fff;text-decoration:none;padding:9px 26px;border-radius:6px;font-weight:600}
.tb:focus{outline:3px solid #99c1f1}
</style></head><body><div class="kotak" role="dialog" aria-modal="true" aria-labelledby="jd">
<h1 id="jd">{{ b.lpm }}</h1>
<p class="cat"><b>Data ini ada sebelum aplikasi.</b> Isinya disalin dari spreadsheet {{ b.unit }} dan di sini hanya bisa dilihat.</p>
{% if b.hilang %}<p class="cat">Baris ini tidak ada lagi di spreadsheet.</p>{% endif %}
<table>{% for k, v in isi %}<tr><th>{{ k }}</th><td>{{ v or '-' }}</td></tr>{% endfor %}</table>
<p class="bawah"><a class="tb" id="tutup" href="/">Tutup</a></p></div>
<script>
var t = document.getElementById('tutup');
t.addEventListener('click', function (e) { if (history.length > 1) { e.preventDefault(); history.back(); } });
document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { t.click(); } });
t.focus();
</script></body></html>"""


def _cegat():
    """Alamat perkara yang menunjuk data lama dibelokkan ke kartu lihat saja."""
    p = str(request.values.get("p", "") or "")
    if not p.startswith(AWALAN):
        return None
    s = G("_saya")()
    if not s.get("ok"):
        return redirect("/login")
    if request.endpoint != "detail" or request.method != "GET":
        return redirect("/perkara?" + urlencode({"p": p}))
    _, peta = _muat_semua()
    ada = peta.get(p[len(AWALAN):])
    if ada is None:
        abort(404)
    b, d, pid, nama = ada
    tab = next((t for t, u in UNIT.items() if u == b.get("unit")), "")
    isi = [("Unit", b.get("unit")), ("Tindak pidana", b.get("kasus")), ("Pelapor", b.get("pelapor")),
           ("Terlapor", b.get("terlapor")), ("Tanggal", _tampil_tgl(b)),
           ("Status", STATUS_NAMA.get(b.get("status"), b.get("status"))),
           ("Penyidik (tulisan di spreadsheet)", b.get("penyidik_teks")),
           ("Penanggung jawab di aplikasi", nama if pid else "belum dipasangkan"),
           ("Keterangan", b.get("ket")),
           ("Letak di spreadsheet", "tab %s, baris %s" % (tab, b.get("baris"))),
           ("Terakhir disinkronkan", d.get("disinkronkan"))]
    return render_template_string(HALAMAN, b=b, isi=isi)


def init_app(app, ambil):
    global G
    G = ambil
    app.before_request(_cegat)
    try:      # status selesai milik data lama ikut dianggap selesai oleh DASHBOARD KANIT
        import pilun_kanit as _k
        _k.SELESAI = tuple(_k.SELESAI) + tuple(x for x in SELESAI_LAMA if x not in _k.SELESAI)
    except Exception:
        pass


# ---------- pemasang ----------

TANDA = "Langkah K195"
A1 = '        _r["status"] = _status_tampil(_r["status"], _r["path"])\n    return hasil\n'
B1 = ('        _r["status"] = _status_tampil(_r["status"], _r["path"])\n'
      '    try:      # Langkah K195: data lama dari spreadsheet unit (pilun_lama.py) ikut tampil dan dihitung\n'
      '        hasil.extend(_pilun_lama.baris_daftar(personel))\n'
      '    except Exception as _e_lama:\n'
      '        print("PILUN_LAMA tidak terbaca:", type(_e_lama).__name__, _e_lama)\n'
      '    return hasil\n')
A2 = '    lain = [r for r in rows if r not in belum]\n'
B2 = ('    lain = [r for r in rows if r not in belum and not str(r.get("path") or "").startswith("lama:")]'
      '   # K195: data lama tidak masuk daftar perlu perhatian\n')
A3 = '    print("PILUN_KANIT gagal dimuat:", _pilun_kanit_err)\n'
B3 = (A3 + '\n# Langkah K195 (22 Nov 2026): data lama dari spreadsheet unit (pilun_lama.py). Hapus blok ini untuk mematikannya.\n'
      'try:\n'
      '    import pilun_lama as _pilun_lama\n'
      '    _pilun_lama.init_app(app, lambda _n: globals()[_n])\n'
      '    app.config["PILUN_LAMA"] = True\n'
      'except Exception as _pilun_lama_err:\n'
      '    print("PILUN_LAMA gagal dimuat:", _pilun_lama_err)\n')


def tambal(teks):
    """-> (teks baru, None) | (teks, 'sudah') | (None, alasan). Tidak menulis apa pun."""
    if TANDA in teks:
        return teks, "sudah"
    if not teks.endswith("\n"):
        teks += "\n"
    for nama, a in (("penyusun daftar", A1), ("dashboard", A2), ("blok K191", A3)):
        if teks.count(a) != 1:
            return None, "jangkar %s ditemukan %d kali (seharusnya 1)" % (nama, teks.count(a))
    return teks.replace(A1, B1).replace(A2, B2).replace(A3, B3), None


def pasang():
    f = AKAR / "ui.py"
    teks = f.read_bytes().decode("utf-8")
    crlf = "\r\n" in teks
    baru, ket = tambal(teks.replace("\r\n", "\n"))
    if ket == "sudah":
        print("K195 sudah terpasang di ui.py; tidak ada yang diubah.")
        return 0
    if baru is None:
        print("BERHENTI: %s. ui.py tidak diubah." % ket)
        return 1
    compile(baru.lstrip("\ufeff"), "ui.py", "exec")
    cad = AKAR / "cadangan" / ("k195_" + time.strftime("%Y%m%d_%H%M%S"))
    cad.mkdir(parents=True, exist_ok=True)
    shutil.copy2(f, cad / "ui.py")
    t = f.with_name("ui.py.k195tmp")
    t.write_bytes((baru.replace("\n", "\r\n") if crlf else baru).encode("utf-8"))
    os.replace(t, f)
    print("K195 terpasang: 3 sambungan di ui.py.")
    print("Cadangan: %s" % (cad / "ui.py"))
    print('Membatalkan: copy /Y "%s" "%s"' % (cad / "ui.py", f))
    print("Tempat lain yang memakai daftar perkara (untuk diperiksa):")
    for py in sorted(AKAR.glob("*.py")):
        try:
            baris = py.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            continue
        for i, b in enumerate(baris, 1):
            if "_rows_daftar" in b and not b.lstrip().startswith(("def ", "#")):
                print("  %s:%d: %s" % (py.name, i, b.strip()[:110]))
    print("Aplikasi perlu dihidupkan ulang supaya perubahan terbaca.")
    return 0


# ---------- uji ----------

def uji():
    global SIMPAN, IMPOR, G
    from flask import Flask
    from openpyxl.styles import PatternFill
    asli = (SIMPAN, IMPOR, G)
    tmp = Path(tempfile.mkdtemp(prefix="k195_uji_"))
    hasil = []

    def cek(nama, ok):
        hasil.append(bool(ok))
        print("  [%s] %s" % ("LULUS" if ok else "GAGAL", nama))

    try:
        SIMPAN, IMPOR = tmp / "data_lama", tmp / "impor"
        IMPOR.mkdir()
        _CACHE["kunci"] = None
        orang = [{"id": "p1", "nama": "BUDI SANTOSO", "unit": "Unit 2"}, {"id": "p2", "nama": "ANI WIJAYA", "unit": "Unit 2"},
                 {"id": "p3", "nama": "CITRA DEWI", "unit": "Unit 3"}]
        keadaan = {"saya": {"ok": True, "id": "p1", "peran": ["pembantu"], "unit": "Unit 2"}}
        fungsi = {"_personel_aktif": lambda: orang, "_peta_sebutan": lambda: {},
                  "_sebut": lambda i, p: ("Nama " + str(i)) if i else "", "_saya": lambda: keadaan["saya"]}
        G = lambda n: fungsi[n]
        KUNING, MERAH = PatternFill("solid", fgColor="FFFF00"), PatternFill("solid", fgColor="FF0000")
        JUDUL = ["NO", "LPM", "KASUS", "PELAPOR", "TERLAPOR", "TINDAK LANJUT", "HAMBATAN", "PENYIDIK", "KET"]

        def B(no, lpm, pel, pny, ket):
            return [no, lpm, "PENIPUAN", pel, "TERLAPOR", "LIDIK", "NIHIL", pny, ket]

        def buat(daftar):
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "UNIT II"
            ws.append(JUDUL)
            for isi, w in daftar:
                ws.append(isi)
                if w:
                    for c in ws[ws.max_row]:
                        c.fill = w
            w1 = wb.create_sheet("UNIT I")
            w1.append(JUDUL)
            w1.append(B(1, "LPM/9/II/2025/RES TANGGAL 1 FEBRUARI 2025", "PELAPOR E", "BUDI", ""))
            for c in w1[2]:
                c.fill = MERAH
            w2 = wb.create_sheet("PPA")
            w2.append(JUDUL)
            w2.append(B(1, "LPM/8/II/2025/RES", "PELAPOR Z", "ANI", ""))
            wb.save(IMPOR / "uji.xlsx")

        A = B(1, "LPM/1/I/2025/RES TANGGAL 5 JANUARI 2025", "PELAPOR A", "BRIPKA BUDI SANTOSO", "")
        C = B(3, "LPM/3/I/2025/RES, 7-1-2025", "PELAPOR C", "CITRA", "")
        KEMBAR = B(4, "LPM/1/I/2025/RES TANGGAL 5 JANUARI 2025", "PELAPOR A", "BRIPKA BUDI SANTOSO", "NAIK SIDIK")
        awal = [([None, "2025"], None), (A, None),
                (B(2, "LPM/2/I/2025/RES TANGGAL 6 JANUARI 2025", "PELAPOR B", "ANI", "HL"), KUNING),
                (JUDUL, None), (C, KUNING), (KEMBAR, None),
                (B(5, "PENGADUAN MASYARAKAT", "PELAPOR D", "", "RJ"), None)]
        buat(awal)

        data = baca_berkas(berkas_terbaru())
        u2, lewati = data.get("Unit 2", ([], 0))
        cek("hanya lima tab unit yang dibaca, PPA tidak", set(data) == {"Unit 1", "Unit 2"})
        cek("baris data 5, baris judul terulang dilewati 1", len(u2) == 5 and lewati == 1)
        cek("status dikenali dari KET dan warna",
            [b["status"] for b in u2] == ["lidik", "hl", "tak_tertulis", "naik", "rj"]
            and data["Unit 1"][0][0]["status"] == "tak_tertulis")
        cek("tanggal dan tahun penanda terbaca", u2[0]["tgl"] == "2025-01-05" and u2[2]["tgl"] == "2025-01-07"
            and u2[4]["tgl"] == "" and u2[4]["tahun"] == "2025")
        cek("baris kembar mendapat pengenal berbeda", len({b["id"] for b in u2}) == 5)

        _, r = sinkron(False)
        r2 = next(x for x in r if x["unit"] == "Unit 2")
        cek("sinkron tanpa simpan tidak menulis apa pun", r2["baru"] == 5 and not SIMPAN.exists())
        sinkron(True)
        isi1 = _berkas_unit("Unit 2").read_bytes()
        _, r = sinkron(True)
        r2 = next(x for x in r if x["unit"] == "Unit 2")
        cek("sinkron ulang tidak membuat data ganda", r2["baru"] == 0 and r2["berubah"] == 0
            and r2["ket"] == "tidak ada perubahan" and _berkas_unit("Unit 2").read_bytes() == isi1)

        rows = baris_daftar(None)
        wajib = {"path", "label", "status", "status_simpan", "unit", "pj", "pj_nama", "pelapor", "terlapor",
                 "tgl_iso", "tgl_tampil", "diubah", "pidana"}
        cek("baris daftar lengkap, bertanda arsip, tidak ada yang 'masuk'", len(rows) == 6
            and all(wajib <= set(x) and x["path"].startswith(AWALAN) and x["label"].startswith("[ARSIP]")
                    and x["status"] != "masuk" for x in rows) and "naik LP" in {x["status"] for x in rows})
        per = {(x["unit"], x["pj_nama"]): x["pj"] for x in rows}
        cek("penyidik dipasang hanya bila cocok satu orang di unit yang sama",
            per.get(("Unit 2", "Nama p1")) == "p1" and per.get(("Unit 2", "Nama p2")) == "p2"
            and per.get(("Unit 2", "CITRA")) == "" and per.get(("Unit 1", "BUDI")) == "")
        cek("Laporan Saya hanya berisi baris milik orang itu", len(baris_daftar("p1")) == 2)

        app = Flask("k195_uji")
        app.add_url_rule("/perkara", "detail", lambda: "ASLI")
        app.add_url_rule("/hapus", "hapus", lambda: "HAPUS", methods=["GET", "POST"])
        init_app(app, lambda n: fungsi[n])
        c = app.test_client()
        alamat = "/perkara?" + urlencode({"p": rows[0]["path"]})
        h = c.get(alamat)
        cek("kartu data lama tampil dengan tulisan 'ada sebelum aplikasi'",
            h.status_code == 200 and b"ada sebelum aplikasi" in h.data and b"Tutup" in h.data)
        h = c.post("/hapus", data={"p": rows[0]["path"]})
        cek("data lama tidak bisa dihapus atau diubah lewat alamat perkara",
            h.status_code == 302 and "/perkara" in h.headers.get("Location", ""))
        cek("pengenal yang tidak ada ditolak, perkara biasa tidak terganggu",
            c.get("/perkara?p=lama:tidakada").status_code == 404 and c.get("/perkara?p=x.json").data == b"ASLI")
        keadaan["saya"] = {"ok": False}
        h = c.get(alamat)
        cek("yang belum masuk diarahkan ke halaman login", h.status_code == 302 and "/login" in h.headers.get("Location", ""))
        keadaan["saya"] = {"ok": True, "id": "p1"}

        ubah = [([None, "2025"], None), (A, None),
                (B(2, "LPM/2/I/2025/RES TANGGAL 6 JANUARI 2025", "PELAPOR B", "ANI", ""), KUNING),
                (JUDUL, None), (C, KUNING), (KEMBAR, None),
                (B(6, "LPM/7/I/2025/RES TANGGAL 9 JANUARI 2025", "PELAPOR F", "ANI", ""), None)]
        buat(ubah)
        _, r = sinkron(True)
        r2 = next(x for x in r if x["unit"] == "Unit 2")
        simpanan = muat_unit("Unit 2")["baris"]
        cek("sinkron mengenali 1 baru, 1 berubah, 1 hilang; yang hilang tetap disimpan bertanda",
            (r2["baru"], r2["berubah"], r2["hilang"]) == (1, 1, 1) and len(simpanan) == 6
            and sum(1 for b in simpanan if b.get("hilang")) == 1
            and any("tidak ada lagi" in x["label"] for x in baris_daftar(None)))

        buat([])
        isi2 = _berkas_unit("Unit 2").read_bytes()
        _, r = sinkron(True)
        r2 = next(x for x in r if x["unit"] == "Unit 2")
        cek("tab yang mendadak kosong ditolak, simpanan tidak berubah",
            r2["ket"].startswith("DITOLAK") and _berkas_unit("Unit 2").read_bytes() == isi2)

        palsu = ('hasil = []\ndef _rows_daftar(personel=None):\n    for _r in hasil:\n' + A1
                 + 'def dashboard():\n    belum = []\n    rows = []\n' + A2 + '    return lain\n'
                 + 'try:\n    pass\nexcept Exception as _pilun_kanit_err:\n' + A3)
        baru, ket = tambal(palsu)
        ok = baru is not None and ket is None and B1 in baru and B2 in baru and B3 in baru
        if ok:
            compile(baru, "palsu.py", "exec")
        cek("pemasang menyambung 3 tempat, bisa diulang, dan berhenti bila jangkar tidak ada",
            ok and tambal(baru)[1] == "sudah" and tambal("x = 1\n")[0] is None)
    except Exception:
        traceback.print_exc()
        hasil.append(False)
    finally:
        SIMPAN, IMPOR, G = asli
        _CACHE["kunci"] = None
        shutil.rmtree(tmp, ignore_errors=True)
    print("UJI K195: %d dari %d lulus%s" % (sum(hasil), len(hasil), "" if all(hasil) else "  <-- ADA YANG GAGAL"))
    return 0 if all(hasil) else 1


# ---------- perintah ----------

def perintah_sinkron(simpan):
    nama, out = sinkron(simpan)
    try:
        personel = _personel()
    except Exception:
        personel = None
    print("##### K195 sinkron data lama #####")
    print("berkas: %s | tujuan: %s | %s" % (nama, SIMPAN, "MENYIMPAN" if simpan else "ringkasan saja, tidak menyimpan"))
    total = 0
    for r in out:
        if "total" not in r:
            print("%s: %s" % (r["unit"], r["ket"]))
            continue
        total += r["total"]
        belum = "tidak dihitung"
        if personel is not None:
            cache = {}
            belum = 0
            for b in r["baris"]:
                t = b.get("penyidik_teks") or ""
                if t not in cache:
                    cache[t] = pasangan(t, r["unit"], personel)[1]
                if not b.get("hilang") and not cache[t]:
                    belum += 1
        print("%s: %d baris | baru %d | berubah %d | hilang %d | muncul lagi %d | penyidik belum terpasang %s | %s"
              % (r["unit"], r["total"], r["baru"], r["berubah"], r["hilang"], r["kembali"], belum, r["ket"]))
    print("total baris di spreadsheet: %d" % total)
    print("--- akhir sinkron K195 ---")
    return 0


def utama(arg):
    if arg[:1] == ["uji"]:
        return uji()
    if arg[:1] == ["sinkron"]:
        return perintah_sinkron(arg[1:2] == ["simpan"])
    if arg[:1] == ["pasang"]:
        return pasang()
    print("Perintah: python pilun_lama.py uji | sinkron | sinkron simpan | pasang")
    return 1


if __name__ == "__main__":
    try:
        kode = utama(sys.argv[1:])
    except BaseException:
        traceback.print_exc()
        kode = 1
    sys.exit(kode)