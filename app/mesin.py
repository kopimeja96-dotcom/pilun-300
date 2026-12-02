#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
MESIN PILUN — Tahap 1 (tanpa UI)
==================================
Perintah:
  python mesin.py init                              -> buat config/ + contoh_perkara.json
  python mesin.py normalisasi                       -> salin & rapikan 17 template ke .\templates
  python mesin.py placeholder contoh_perkara.json   -> cek placeholder vs data (tanpa generate)
  python mesin.py generate contoh_perkara.json --semua [--tanggal 2026-11-14] [--buka]
  python mesin.py generate contoh_perkara.json --dok sp_kap,ba_kap
  python mesin.py isi-nomor contoh_perkara.json "perkara\...\SP KAP.docx" sp_kap 123
  python mesin.py baca-ulang contoh_perkara.json "perkara\...\SP KAP.docx" [--dok sp_kap] [--timpa]

Butuh: pip install docxtpl lxml
Prinsip: aplikasi mengisi, Word menyunting, aplikasi tidak pernah menimpa.
Nomor kosong = 10 spasi + bookmark tak terlihat (nama = placeholder).
"""
import argparse, copy, datetime as dt, json, os, re, sys, zipfile
from pathlib import Path
from lxml import etree
import pengaturan

import letak; BASE = Path(__file__).resolve().parent
import pengaturan
CFG_DIR = pengaturan.config_dir()
TPL_DIR = pengaturan.templates_dir()

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = "{%s}" % W_NS
NS = {"w": W_NS}
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
PART_RE = re.compile(r"word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml$")

SENT = "\u2063"                                   # penanda sementara (tak terlihat)
SENT_RE = re.compile(SENT + r"([A-Za-z0-9_]+)" + SENT)
KOSONG = " " * 10                                 # nomor menyusul = 10 spasi
TAG_RE = re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.S)
PH_RE = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")

HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]
ROMAWI = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
SATUAN = ["", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan", "sembilan", "sepuluh", "sebelas"]

# ============================================================ UTIL
def muat(p):  return json.loads(Path(p).read_text("utf-8"))
def simpan(p, data):
    # Satu jalur simpan JSON (mesin & ui): susun di lokal/tmp -> validasi -> backup -> salin SEKALI ke folder perkara -> maks 5 .bak
    import time, shutil
    p = Path(p); tmp_dir = letak.DATA / 'lokal' / 'tmp'; tmp_dir.mkdir(parents=True, exist_ok=True)
    kerja = tmp_dir / (p.name + '.tmp'); kerja.write_text(json.dumps(data, ensure_ascii=False, indent=2), 'utf-8')
    json.loads(kerja.read_text('utf-8'))   # validasi: yang disalin harus JSON sah
    bak = None
    if p.exists():
        bak = p.with_name(p.name + '.bak_' + time.strftime('%Y%m%d_%H%M%S')); shutil.copy2(p, bak)
        for b in sorted(p.parent.glob(p.name + '.bak_*'))[:-5]: b.unlink()   # simpan hanya 5 cadangan terbaru
    shutil.copyfile(kerja, p); kerja.unlink()
    return bak.name if bak else None
def cfg(nama):
    if nama == "config.json": return pengaturan.config()
    if nama == "personel.json": return pengaturan.personel()
    return muat(CFG_DIR / nama)
def aman(s): return re.sub(r"[^A-Za-z0-9_\-]+", "_", str(s)).strip("_") or "X"
def aman_label(s): return re.sub(r'\s+', ' ', re.sub(r'[\\/:*?"<>|\x00-\x1f]+', ' ', str(s))).strip(' .') or 'X'  # label nama file: buang karakter ilegal Windows, spasi/titik/koma tetap

def terbilang(n):
    n = int(n)
    if n < 12: return SATUAN[n]
    if n < 20: return SATUAN[n - 10] + " belas"
    if n < 100: return (SATUAN[n // 10] + " puluh " + SATUAN[n % 10]).strip()
    if n < 200: return ("seratus " + terbilang(n - 100)).strip()
    if n < 1000: return (SATUAN[n // 100] + " ratus " + terbilang(n % 100)).strip()
    if n < 2000: return ("seribu " + terbilang(n - 1000)).strip()
    if n < 1000000: return (terbilang(n // 1000) + " ribu " + terbilang(n % 1000)).strip()
    return str(n)

def parse_tgl(v):
    if isinstance(v, (dt.date, dt.datetime)): return v if isinstance(v, dt.date) else v.date()
    s = str(v or "").strip()
    for f in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try: return dt.datetime.strptime(s, f).date()
        except ValueError: pass
    m = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", s)
    if m and m.group(2).capitalize() in BULAN:
        return dt.date(int(m.group(3)), BULAN.index(m.group(2).capitalize()) + 1, int(m.group(1)))
    return None

def tgl_panjang(d): return f"{d.day} {BULAN[d.month - 1]} {d.year}"

# ============================================================ DOCX XML
def run_text(r): return "".join(t.text or "" for t in r.findall(W + "t"))

def set_run_text(r, s):
    for t in r.findall(W + "t"): r.remove(t)
    t = etree.SubElement(r, W + "t"); t.text = s; t.set(XML_SPACE, "preserve")

def runs_of(p):
    return p.xpath("./w:r | ./w:hyperlink/w:r | ./w:ins/w:r | ./w:smartTag/w:r | ./w:sdt/w:sdtContent/w:r", namespaces=NS)

def rewrite_docx(src, proses, dst=None):
    """proses(nama_part, root) -> True jika berubah. Menulis ke dst (default: timpa src)."""
    dst = Path(dst or src); tmp = dst.with_suffix(".tmp")
    with zipfile.ZipFile(src) as zin:
        infos = zin.infolist(); data = {i.filename: zin.read(i.filename) for i in infos}
    berubah = False
    for nama in data:
        if PART_RE.search(nama):
            root = etree.fromstring(data[nama])
            if proses(nama, root):
                data[nama] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True); berubah = True
    if not berubah and dst == Path(src): return   # tidak ada perubahan: jangan sentuh file
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for i in infos: zout.writestr(i, data[i.filename])
    os.replace(tmp, dst)

def teks_docx(path):
    out = []
    def proses(nama, root):
        for p in root.iter(W + "p"):
            out.append("".join(run_text(r) for r in runs_of(p)))
        return False
    rewrite_docx(path, proses, dst=Path(path))  # tidak mengubah (proses selalu False)
    return out

def placeholders(path): return set(PH_RE.findall("\n".join(teks_docx(path))))

# ============================================================ 1. NORMALISASI RUN
def normalisasi_root(nama, root, log):
    changed = False
    for p in root.iter(W + "p"):
        runs = runs_of(p)
        if len(runs) < 2: continue
        texts = [run_text(r) for r in runs]; full = "".join(texts)
        if "{{" not in full and "{%" not in full: continue
        idx = []
        for i, t in enumerate(texts): idx.extend([i] * len(t))
        matches = list(TAG_RE.finditer(full))
        if full.count("{{") != sum(1 for m in matches if m.group(0).startswith("{{")):
            log.append(f"[PERIKSA] {nama}: ada '{{{{' tanpa penutup di paragraf: {full[:60]!r}")
        for m in reversed(matches):
            a, b = idx[m.start()], idx[m.end() - 1]
            if a == b: continue
            gabung = "".join(texts[a:b + 1])
            set_run_text(runs[a], gabung); texts[a] = gabung
            for k in range(a + 1, b + 1):
                runs[k].getparent().remove(runs[k]); texts[k] = ""
            log.append(f"[GABUNG] {nama}: {b - a + 1} run -> {m.group(0)[:50]}")
            changed = True
    return changed

def cmd_normalisasi(_):
    c = cfg("config.json"); sumber = Path(c["templates_sumber"]); TPL_DIR.mkdir(exist_ok=True)
    total = 0
    for f in sorted(sumber.glob("*.docx")):
        if f.name.startswith(("~", "_")): continue
        log = []
        rewrite_docx(f, lambda n, r: normalisasi_root(n, r, log), dst=TPL_DIR / f.name)
        n = sum(1 for l in log if l.startswith("[GABUNG]")); total += n
        print(f"[{n:2d}] {f.name}")
        for l in log:
            if l.startswith("[PERIKSA]"): print("     " + l)
    print(f"\nSelesai. {total} tag digabung. Template siap di: {TPL_DIR}")

# ============================================================ 2. KONTEKS DATA
def cari_personel(personel, kunci):
    k = str(kunci or "").strip().lower()
    for p in personel:
        if k in (str(p.get("id", "")).lower(), str(p.get("nama", "")).lower()): return p
    return None

def bangun_ctx(perkara, personel, tanggal_surat, log):
    ctx = {}
    for sec, val in perkara.items():
        if not isinstance(val, dict): continue
        if sec == "nomor":
            for k, v in val.items(): ctx["no_" + k] = v
        elif sec == "tanggal":
            for k, v in val.items(): ctx["tanggal_" + k] = v
        elif sec == "tim":
            for peran, pid in val.items():
                p = cari_personel(personel, pid)
                if not p: log.append(f"[TIM] '{pid}' ({peran}) tidak ada di personel.json"); continue
                for f in ("nama", "pangkat", "nrp", "hp", "jabatan"): ctx[f"{peran}_{f}"] = p.get(f, "")
        else:
            ctx.update(val)
    unit = str((perkara.get("kelola") or {}).get("unit", "")).strip().lower()
    penyidik_id = str((perkara.get("tim") or {}).get("penyidik", "")).strip().lower()
    def _pembantu(p):
        peran = p.get("peran") or []
        if isinstance(peran, str): peran = [peran]
        return "pembantu" in [str(x).lower() for x in peran]
    ctx["anggota_unit"] = [{f: p.get(f, "") for f in ("nama", "pangkat", "nrp", "jabatan", "hp")}
                           for p in personel
                           if unit and str(p.get("unit", "")).strip().lower() == unit
                           and _pembantu(p) and str(p.get("id", "")).lower() != penyidik_id]
    ctx["tanggal_surat"] = tanggal_surat
    return ctx

def turunan(ctx, t):
    for k, src in t.get("alias", {}).items():
        if not str(ctx.get(k, "")).strip() and str(ctx.get(src, "")).strip(): ctx[k] = ctx[src]
    for h in t.get("hitung", []):
        d = parse_tgl(ctx.get(h["dari"]))
        if not d or ctx.get(h["hasil"]): continue
        n = h.get("tambah_hari", 0)
        if isinstance(n, str):
            try: n = int(str(ctx.get(n, "")).strip())
            except ValueError: continue
            if n < 1: continue
        ctx[h["hasil"]] = (d + dt.timedelta(days=n - h.get("kurang", 0))).isoformat()
    for k in t.get("huruf", []):
        v = str(ctx.get(k, "")).strip()
        if v.isdigit(): ctx.setdefault(k + "_huruf", terbilang(v))
    # 20 Nov 2026: waktu kejadian boleh teks bebas; tanggal yang dikenali dicetak dengan hari
    _wk = str(ctx.get("tanggal_kejadian", "") or "").strip()
    _dk = parse_tgl(_wk)
    ctx["waktu_kejadian"] = ("hari %s, tanggal %s" % (HARI[_dk.weekday()], tgl_panjang(_dk))) if _dk else _wk
    mode_ba = set(t.get("mode_ba", []))
    for k in list(ctx):
        if not k.startswith("tanggal_"): continue
        d = parse_tgl(ctx[k])
        if not d: continue
        suf = k[len("tanggal_"):]
        ctx.setdefault("hari_" + suf, HARI[d.weekday()])
        ctx.setdefault("tahun_" + suf, str(d.year))
        if k in mode_ba:
            ctx[k] = str(d.day)
            ctx.setdefault(k + "_huruf", terbilang(d.day))
            ctx.setdefault("bulan_" + suf, BULAN[d.month - 1])
            ctx.setdefault("tahun_" + suf + "_huruf", terbilang(d.year))
        else:
            ctx[k] = tgl_panjang(d)
            ctx.setdefault("bulan_" + suf, ROMAWI[d.month - 1])
    # dasar perkara -> satu kalimat siap pakai {{dasar_lp}}; LP (default) / LPM / SPM
    _sap = str(ctx.get("pelapor_sapaan", "") or "").strip()   # sebutan pelapor: sapaan + nama, tanpa spasi berlebih
    ctx["pelapor_sebutan"] = " ".join(x for x in (_sap, str(ctx.get("pelapor_nama", "") or "").strip()) if x)
    jd = (str(ctx.get("jenis_dasar", "")).strip() or "LP").upper()
    no, bl, th, tg = (str(ctx.get(x, "")) for x in ("no_lp", "bulan_lp", "tahun_lp", "tanggal_lp"))
    if jd == "SPM":
        ctx["dasar_lp"] = "Surat Pengaduan Masyarakat dari %s, tanggal %s" % (" ".join(x for x in (_sap, str(ctx.get("pengadu", "") or "").strip()) if x), tg)
    elif jd == "LPM":
        ctx["dasar_lp"] = "Laporan Polisi Nomor : LPM/%s/%s/%s/SPKT/POLRES MALANG/POLDA JATIM, tanggal %s" % (no, bl, th, tg)
    else:
        ctx["dasar_lp"] = "Laporan Polisi Nomor : LP/B/%s/%s/%s/SPKT/POLRES MALANG/POLDA JATIM, tanggal %s" % (no, bl, th, tg)
    # dasar_rujukan: bagian depan kalimat rujukan tahap lidik, mengikuti jenis laporan (tanpa tanggal)
    _nama = str(ctx.get("pelapor_nama", "") or "").strip() or str(ctx.get("pengadu", "") or "").strip()
    if jd == "SPM": ctx["dasar_rujukan"] = " ".join(x for x in ("Surat Pengaduan", _sap, _nama) if x)
    elif jd == "LPM": ctx["dasar_rujukan"] = "Laporan Polisi Nomor : LPM/%s/%s/%s/SPKT/POLRES MALANG/POLDA JATIM" % (no, bl, th)
    else: ctx["dasar_rujukan"] = "Laporan Polisi Nomor : LP/B/%s/%s/%s/SPKT/POLRES MALANG/POLDA JATIM" % (no, bl, th)
    # Langkah HY (19 Nov 2026): sapaan mengikuti jenis kelamin; perempuan -> Sdri., selain itu Sdr.
    for _o in ("tersangka", "pemilik"):
        _jk = str(ctx.get(_o + "_jk", "") or "").strip().lower().rstrip(".")
        ctx[_o + "_sapaan"] = "Sdri." if _jk in ("perempuan", "wanita", "p", "pr", "w") else "Sdr."
    for k, v in list(ctx.items()):                 # aturan KAPITAL -> uppercase otomatis
        if isinstance(v, (list, dict)): continue
        if k != k.upper() and k.upper() not in ctx: ctx[k.upper()] = str(v).upper()
    return ctx

def lengkapi_untuk_dok(ctx, ph, dok, nomor_data):
    """Isi placeholder yang belum ada: no_* -> sentinel (nomor menyusul), lainnya -> ''."""
    menyusul, kosong = [], []
    peta = dok.get("nomor", {})
    for v in sorted(ph):
        if str(ctx.get(v, "")).strip(): continue
        low = v.lower()
        if low.startswith("no_"):
            key = peta.get(low) or low[3:]
            val = str(nomor_data.get(key, "") or "").strip()
            if val: ctx[v] = val.upper() if v.isupper() else val
            else: ctx[v] = SENT + (key.upper() if v.isupper() else key) + SENT; menyusul.append(key)
        else:
            ctx[v] = ""; kosong.append(v)
    return sorted(set(menyusul)), kosong

# ============================================================ 3. BOOKMARK NOMOR
def sisip_bookmark(nama, root, counter, dipakai):
    changed = False
    for r in list(root.iter(W + "r")):
        txt = run_text(r)
        if SENT not in txt: continue
        parts = SENT_RE.split(txt); parent = r.getparent(); pos = parent.index(r); baru = []
        for i, seg in enumerate(parts):
            c = copy.deepcopy(r)
            if baru:
                for x in c.findall(W + "tab") + c.findall(W + "br"): c.remove(x)
            if i % 2 == 0:
                if not seg: continue
                set_run_text(c, seg); baru.append(c)
            else:
                key = seg.lower(); dipakai[key] = dipakai.get(key, 0) + 1
                bname = seg if dipakai[key] == 1 else f"{seg}_{dipakai[key]}"
                counter[0] += 1; bid = str(counter[0])
                bs = etree.Element(W + "bookmarkStart"); bs.set(W + "id", bid); bs.set(W + "name", bname)
                be = etree.Element(W + "bookmarkEnd"); be.set(W + "id", bid)
                set_run_text(c, KOSONG); baru += [bs, c, be]
        parent.remove(r)
        for j, el in enumerate(baru): parent.insert(pos + j, el)
        changed = True
    return changed

def isi_nomor_docx(path, key, nilai, konteks=None):
    key = key.lower(); n = [0]
    def proses(nama, root):
        changed = False
        for bs in list(root.iter(W + "bookmarkStart")):
            nm = bs.get(W + "name") or ""
            if nm.lower() != key and not re.fullmatch(re.escape(key) + r"_\d+", nm.lower()): continue
            bid = bs.get(W + "id"); el = bs.getnext(); runs = []
            while el is not None and not (el.tag == W + "bookmarkEnd" and el.get(W + "id") == bid):
                if el.tag == W + "r": runs.append(el)
                el = el.getnext()
            if runs:
                set_run_text(runs[0], nilai.upper() if nm.split("_")[0].isupper() else nilai)
                for r in runs[1:]: set_run_text(r, "")
                n[0] += 1; changed = True
        if n[0] == 0 and konteks:                  # cadangan: bookmark hilang, cari 10 spasi + konteks
            rx = re.compile(konteks, re.I)
            for p in root.iter(W + "p"):
                runs = runs_of(p); full = "".join(run_text(r) for r in runs)
                if KOSONG in full and rx.search(full):
                    for r in runs:
                        if run_text(r) == KOSONG: set_run_text(r, nilai); n[0] += 1; changed = True; break
        return changed
    rewrite_docx(path, proses)
    return n[0]

# ============================================================ 4. GENERATE
def tahun_perkara(perkara):
    """Tahun folder perkara: dari tanggal.lp (LP/LPM) atau tanggal surat pengaduan (SPM, juga di tanggal.lp); kosong -> tahun ini."""
    return (parse_tgl((perkara.get("tanggal") or {}).get("lp")) or dt.date.today()).year

def _folder_pengaduan(perkara):
    """Folder SPM: Pengaduan_<pelapor>_<YYYY-MM-DD>[_vs_<terlapor>]; tanggal kosong -> tahun saja; tiap nama maks 40 karakter.
    Akhiran _2/_3 bila nama kembar ditambahkan ui.py (/baru), bukan di sini."""
    pl = perkara.get("pelapor") or {}
    d = parse_tgl((perkara.get("tanggal") or {}).get("lp"))
    pg = aman(pl.get("pengadu") or pl.get("pelapor_nama") or "TANPA_NAMA")[:40].strip("_")
    nama = "Pengaduan_%s_%s" % (pg, d.isoformat() if d else tahun_perkara(perkara))
    tl = str((perkara.get("terlapor") or {}).get("terlapor_nama") or "").strip()
    return nama + ("_vs_" + aman(tl)[:40].strip("_") if tl else "")

def nama_folder(perkara):
    """Nama folder perkara skema 17 Nov 2026: LP_<no>_<thn> | LPM_<no>_<thn> | Pengaduan_<pelapor>_<tgl>[_vs_<terlapor>].
    Dipakai ui.py (/baru) dan mesin.py agar satu rumus. Folder lama (LP_123) TIDAK dihitung di sini -> lihat folder_perkara()."""
    pl = perkara.get("pelapor") or {}
    jd = (str(pl.get("jenis_dasar", "")).strip() or "LP").upper()
    th = tahun_perkara(perkara)
    if jd == "SPM":
        return _folder_pengaduan(perkara)
    no = aman((perkara.get("nomor") or {}).get("lp") or "TANPA_NO")
    return "%s_%s_%s" % ("LPM" if jd == "LPM" else "LP", no, th)

def folder_perkara(perkara, c, path_json=None):
    """Folder induk perkara. Utamakan folder tempat perkara.json berada (perkara lama LP_123 tetap dikenali, tahun tidak dihitung ulang).
    Bila path tidak diberikan atau berada di luar perkara_dir/<tahun>/<folder> (mis. contoh_perkara.json di BASE), hitung dari nama_folder()."""
    # Langkah K132 (21 Nov 2026): izinkan folder perkara ditimpa lewat variabel lingkungan PILUN_PERKARA_DIR,
    # khusus untuk uji otomatis. Tanpa variabel ini, perilakunya sama persis seperti sebelumnya.
    import os as _os
    dasar = Path(_os.environ.get("PILUN_PERKARA_DIR") or c.get("perkara_dir", "perkara"))
    if not dasar.is_absolute(): dasar = BASE / dasar
    if path_json:
        p = Path(path_json).resolve().parent
        try:
            rel = p.relative_to(dasar.resolve())
            if len(rel.parts) == 2: return p          # tepat perkara_dir/<tahun>/<folder>
        except ValueError:
            pass
    return dasar / str(tahun_perkara(perkara)) / nama_folder(perkara)

def path_keluaran(perkara, dok, c, ctx=None, path_json=None):
    folder = folder_perkara(perkara, c, path_json) / dok["tahap"]   # 17 Nov 2026: satu rumus folder LP/LPM/SPM; folder lama (LP_123) tetap dipakai bila path_json diberikan
    folder.mkdir(parents=True, exist_ok=True)
    nama = dok['nama']; lbl = dok.get('label')  # label: key ctx (mis. saksi_nama) untuk nama file dokumen berulang
    if lbl and ctx and str(ctx.get(lbl, '')).strip(): nama = f'{nama} sdr. {aman_label(ctx[lbl])}'
    if dok.get('nama_tanggal') and ctx and ctx.get('tanggal_surat'): nama = nama + ' ' + str(ctx['tanggal_surat'])  # nama_tanggal: sisipkan tanggal surat ke nama file (mis. SP2HP)
    p = folder / f'{nama}.docx'; v = 1
    while p.exists(): v += 1; p = folder / f"{nama} v{v}.docx"
    return p

def cmd_generate(a):
    from docxtpl import DocxTemplate, Listing
    from jinja2 import Environment
    c, dokumen, t = cfg("config.json"), cfg("dokumen.json"), cfg("turunan.json")
    personel = cfg("personel.json"); perkara = muat(a.perkara)
    tanggal_surat = a.tanggal or dt.date.today().isoformat()
    tanggal_awal = tanggal_surat
    pilih = [d for d in dokumen if a.semua or d["id"] in (a.dok or "").split(",") or (a.tahap and a.tahap.lower() in d["tahap"].lower())]
    if not pilih: sys.exit("Tidak ada dokumen dipilih. Pakai --semua, --dok id1,id2 atau --tahap Sidik")
    log = []; ctx_dasar = turunan(bangun_ctx(perkara, personel, tanggal_surat, log), t)
    for l in log: print(l)
    nomor_data = perkara.setdefault("nomor", {}); tgl_data = perkara.setdefault("tanggal", {})
    env = Environment(autoescape=True); hasil = []
    for dok in pilih:
        tpl_path = TPL_DIR / dok["template"]
        if not tpl_path.exists(): print(f"[LEWAT] {dok['id']}: template tidak ada -> {tpl_path}"); continue
        tanggal_surat = tanggal_awal   # Pilihan A (17 Nov 2026): tanggal surat yang sudah tersimpan dipakai lagi
        if dok.get("tanggal_simpan") and not dok.get('berulang'):
            _tsimpan = parse_tgl(tgl_data.get(dok["tanggal_simpan"]))
            if _tsimpan:
                tanggal_surat = _tsimpan.isoformat()
                if tanggal_surat != tanggal_awal: print(f"[TANGGAL] {dok['id']}: memakai tanggal tersimpan {tanggal_surat}, bukan {tanggal_awal}")
        if dok.get("tanggal_simpan") and not dok.get('berulang') and not tgl_data.get(dok["tanggal_simpan"]): tgl_data[dok["tanggal_simpan"]] = tanggal_surat
        pk = perkara
        if dok.get('berulang'):  # dokumen berulang: nomor dan tanggal sendiri selalu baru, jangan warisi nilai tersimpan
            import copy; pk = copy.deepcopy(perkara)
            for k in (dok.get('nomor') or {}).values(): pk.get('nomor', {}).pop(k, None)
            if dok.get('tanggal_simpan'): pk.setdefault('tanggal', {})[dok['tanggal_simpan']] = tanggal_surat
        log = []; ctx = turunan(bangun_ctx(pk, personel, tanggal_surat, log), t); ph = placeholders(tpl_path)
        menyusul, kosong = lengkapi_untuk_dok(ctx, ph, dok, pk.get('nomor', {}))
        butuh = [k for k in dok.get("butuh", []) if not str(nomor_data.get(k, "")).strip()]
        ctx = {k: (Listing(v) if isinstance(v, str) and "\n" in v else v) for k, v in ctx.items()}
        out = path_keluaran(perkara, dok, c, ctx, a.perkara)
        tmp_dir = letak.DATA / 'lokal' / 'tmp'; tmp_dir.mkdir(parents=True, exist_ok=True)
        kerja = tmp_dir / out.name   # susun di disk lokal: Drive virtual tidak andal untuk tulis-lalu-baca-langsung
        tpl = DocxTemplate(str(tpl_path)); tpl.render(ctx, env); tpl.save(str(kerja))
        counter, dipakai = [5000], {}
        rewrite_docx(kerja, lambda n, r: sisip_bookmark(n, r, counter, dipakai))
        import shutil; shutil.copyfile(kerja, out); kerja.unlink()   # salin satu kali file utuh ke folder perkara
        hasil.append(out)
        if dok.get('berulang'):  # buku agenda: satu entri per file, nomor menyusul (None)
            perkara.setdefault('berulang', {}).setdefault(dok['id'], []).append({'file': out.relative_to(out.parent.parent).as_posix(), 'label': str(ctx.get(dok.get('label') or '', '')).strip(), 'tanggal': tanggal_surat, 'nomor': None})
        print(f"\n[OK] {dok['nama']}\n     -> {out}")
        if menyusul: print(f"     nomor menyusul (10 spasi + bookmark): {', '.join(menyusul)}")
        if kosong:   print(f"     field KOSONG (tidak ada di data)   : {', '.join(kosong)}")
        if butuh:    print(f"     PERINGATAN: butuh nomor yang belum ada: {', '.join(butuh)}")
    simpan(a.perkara, perkara)
    print(f"\n{len(hasil)} dokumen dibuat. Data perkara diperbarui: {a.perkara}")
    if a.buka and os.name == "nt":
        for p in hasil: os.startfile(str(p))

# ============================================================ 5. PERINTAH LAIN
def cmd_placeholder(a):
    c, dokumen, t = cfg("config.json"), cfg("dokumen.json"), cfg("turunan.json")
    perkara = muat(a.perkara); log = []
    ctx = turunan(bangun_ctx(perkara, cfg("personel.json"), dt.date.today().isoformat(), log), t)
    for l in log: print(l)
    for dok in dokumen:
        p = TPL_DIR / dok["template"]
        if not p.exists(): print(f"[LEWAT] {dok['template']}"); continue
        ph = placeholders(p); ada = [v for v in ph if str(ctx.get(v, "")).strip()]
        no = [v for v in ph if v.lower().startswith("no_") and v not in ada]
        kosong = sorted(v for v in ph if v not in ada and v not in no)
        print(f"\n{dok['id']:18s} {len(ada):2d}/{len(ph):2d} terisi | nomor menyusul: {len(no)} | kosong: {', '.join(kosong) or '-'}")

def kunci_berulang(dokumen):  # key nomor -> id dokumen berulang (mis. spgl -> panggilan)
    return {k: d['id'] for d in dokumen if d.get('berulang') for k in (d.get('nomor') or {}).values()}

def cmd_isi_nomor(a):
    dokumen = cfg('dokumen.json'); pola = cfg('baca_ulang.json')
    n = isi_nomor_docx(a.docx, a.key, a.nilai, konteks=pola.get('konteks', {}).get(a.key))
    perkara = muat(a.perkara); kb = kunci_berulang(dokumen)
    if a.key in kb:  # dokumen berulang: catat ke agenda per file; nomor.<key> lama tidak disentuh
        p = Path(a.docx).resolve(); nm = p.name; daftar = perkara.setdefault('berulang', {}).setdefault(kb[a.key], [])
        e = next((x for x in daftar if Path(x.get('file', '')).name == nm), None)
        if e is None:
            e = {'file': p.relative_to(p.parent.parent).as_posix(), 'label': '', 'tanggal': None, 'nomor': None}; daftar.append(e)
            print('[INFO ] ' + nm + ' belum ada di agenda -> entri baru ditambahkan')
        e['nomor'] = a.nilai; simpan(a.perkara, perkara)
        print(str(n) + ' posisi diisi di ' + a.docx + '; agenda ' + kb[a.key] + ' -> ' + nm + ': nomor = ' + a.nilai)
    else:
        perkara.setdefault('nomor', {})[a.key] = a.nilai; simpan(a.perkara, perkara)
        print(str(n) + ' posisi diisi di ' + a.docx + '; nomor.' + a.key + ' = ' + a.nilai + ' disimpan ke ' + a.perkara)
    if n == 0: print('Tidak ada bookmark/10 spasi ditemukan - mungkin user sudah mengetik nomor. Coba: baca-ulang')

def cmd_sebar_nomor(a):
    c = cfg("config.json"); pola = cfg("baca_ulang.json"); perkara = muat(a.perkara)
    kb = kunci_berulang(cfg('dokumen.json'))
    if a.key in kb:  # dokumen berulang: jangan sebar ke semua file, nomornya per surat
        print('[TOLAK] ' + a.key + ' adalah nomor dokumen berulang (' + kb[a.key] + '); sebar-nomor akan mengisi SEMUA file kosong. Pakai: isi-nomor ' + a.perkara + ' <file.docx> ' + a.key + ' ' + a.nilai); return
    folder = folder_perkara(perkara, c, a.perkara)   # 17 Nov 2026: folder tempat perkara.json berada (LP_123 lama / skema baru)
    kt = pola.get("konteks", {}).get(a.key); total = 0; files = 0
    for f in sorted(folder.rglob("*.docx")):
        if f.name.startswith("~$"): continue
        n = isi_nomor_docx(str(f), a.key, a.nilai, konteks=kt)
        if n: files += 1; total += n; print(f"  {n:2d} posisi  {f.relative_to(folder)}")
    perkara.setdefault("nomor", {})[a.key] = a.nilai; simpan(a.perkara, perkara)
    print(f"{total} posisi di {files} file diisi; nomor.{a.key} = {a.nilai} disimpan ke {a.perkara}")

def cmd_baca_ulang(a):
    pola = cfg("baca_ulang.json")["pola"]; dokumen = {d["id"]: d for d in cfg("dokumen.json")}
    teks = "\n".join(teks_docx(a.docx)); perkara = muat(a.perkara); nomor = perkara.setdefault("nomor", {})
    kunci = None
    if a.dok:
        dok = dokumen[a.dok]; kunci = set((dok.get("nomor") or {}).values())
        if not kunci: print(f"[INFO ] {a.dok} tidak memiliki nomor sendiri (hanya mengutip nomor dokumen lain)"); return
    ditemukan = {}
    for key, rx in pola.items():
        k = key
        if key == "surat":
            k = (dok.get("nomor") or {}).get("no_surat") if a.dok else None
            if not k: continue
        if kunci is not None and k not in kunci: continue
        m = re.search(rx, teks, re.I)
        if m and m.group(1).strip(): ditemukan[k] = m.group(1).strip()
    kb = kunci_berulang(list(dokumen.values()))
    for k, v in ditemukan.items():
        if k in kb:  # dokumen berulang: simpan ke baris agenda sesuai nama file, bukan nomor.<key>
            p = Path(a.docx).resolve(); nm = p.name; daftar = perkara.setdefault('berulang', {}).setdefault(kb[k], [])
            e = next((x for x in daftar if Path(x.get('file', '')).name == nm), None)
            if e is None:
                e = {'file': p.relative_to(p.parent.parent).as_posix(), 'label': '', 'tanggal': None, 'nomor': None}; daftar.append(e)
                print('[INFO ] ' + nm + ' belum ada di agenda -> entri baru ditambahkan')
            lama = str(e.get('nomor') or '').strip(); tag = kb[k] + ' -> ' + nm
        else:
            e = None; lama = str(nomor.get(k, '')).strip(); tag = k
        if lama == v: print('[SAMA ] ' + tag + ' = ' + v); continue
        if lama and lama != v and not a.timpa: print('[BEDA ] ' + tag + ': data=' + lama + ' dokumen=' + v + ' (pakai --timpa untuk menimpa)'); continue
        if e is not None: e['nomor'] = v
        else: nomor[k] = v
        print('[SIMPAN] ' + tag + ' = ' + v)
    simpan(a.perkara, perkara)
    if not ditemukan: print("Tidak ada nomor terbaca dari dokumen.")

# ============================================================ 6. INIT (config bawaan)
DOKUMEN_DEFAULT = [
  {"id":"sp_lidik","nama":"SP Lidik - SP Gas Lidik","template":"SP LIDIK, SP GAS LIDIK.docx","tahap":"01 Lidik",
   "nomor":{"no_sp_lidik":"sp_lidik","no_sp_gas_lidik":"sp_gas_lidik"},"tanggal_simpan":"sp_lidik"},
  {"id":"undangan","nama":"Undangan","template":"UNDANGAN.docx","tahap":"01 Lidik","nomor":{"no_surat":"undangan"},"berulang":True},
  {"id":"sp2hp","nama":"SP2HP","template":"SP2HP.docx","tahap":"01 Lidik","nomor":{"no_surat":"sp2hp"},"berulang":True},
  {"id":"sp_sidik","nama":"SP Sidik - SP Gas Sidik - SPDP","template":"SP SIDIK, SP GAS SIDIK, SPDP TERLAPOR.docx","tahap":"02 Sidik",
   "nomor":{"no_sp_sidik":"sp_sidik","no_sp_gas":"sp_gas","no_spdp":"spdp"},"tanggal_simpan":"sp_sidik"},
  {"id":"panggilan","label":"saksi_nama","nama":"Surat Panggilan Saksi","template":"SURAT PANGGILAN SAKSI.docx","tahap":"02 Sidik","nomor":{"no_spgl":"spgl"},"tanggal_simpan":"spgl","berulang":True,"butuh":["sp_sidik"]},
  {"id":"sp_sita","nama":"SP Sita","template":"SP. SITA.docx","tahap":"02 Sidik","nomor":{"no_sp_sita":"sp_sita"},"tanggal_simpan":"sp_sita","butuh":["sp_sidik"]},
  {"id":"ba_sita","nama":"BA Penyitaan","template":"BA PENYITAAN.docx","tahap":"02 Sidik","butuh":["sp_sita"]},
  {"id":"stp","nama":"STP","template":"STP.docx","tahap":"02 Sidik","nomor":{"no_stp":"stp"},"tanggal_simpan":"stp","butuh":["sp_sita"]},
  {"id":"persetujuan_sita","nama":"Permintaan Persetujuan Sita","template":"PERMINTAAN PERSETUJUAN SITA.docx","tahap":"02 Sidik","nomor":{"no_surat":"persetujuan_sita"},"butuh":["sp_sita"]},
  {"id":"tap_tsk","nama":"Penetapan Tersangka","template":"PENETAPAN TERSANGKA.docx","tahap":"03 Tersangka","nomor":{"no_tap_tsk":"tap_tsk"},"tanggal_simpan":"tap_tsk","butuh":["sp_sidik"]},
  {"id":"pemb_tap_tsk","nama":"Pemberitahuan Tap Tsk","template":"PEMBERITAHUAN TAP TSK.docx","tahap":"03 Tersangka","nomor":{"no_surat":"pemb_tap_tsk"},"butuh":["tap_tsk","spdp"]},
  {"id":"sp_kap","nama":"SP Kap","template":"SP KAP.docx","tahap":"03 Tersangka","nomor":{"no_sp_kap":"sp_kap"},"tanggal_simpan":"sp_kap","butuh":["sp_sidik"]},
  {"id":"ba_kap","nama":"BA Penangkapan","template":"BA PENANGKAPAN.docx","tahap":"03 Tersangka","butuh":["sp_kap"]},
  {"id":"pemb_kap","nama":"Pemberitahuan Kap","template":"PEMBERITAHUAN KAP.docx","tahap":"03 Tersangka","nomor":{"no_surat":"pemb_kap"},"butuh":["sp_kap"]},
  {"id":"sp_han","nama":"SP Han","template":"SP. HAN.docx","tahap":"03 Tersangka","nomor":{"no_sp_han":"sp_han"},"tanggal_simpan":"sp_han","butuh":["sp_kap"]},
  {"id":"ba_han","nama":"BA Penahanan","template":"BA PENAHANAN.docx","tahap":"03 Tersangka","butuh":["sp_han"]},
  {"id":"pemb_han","nama":"Pemberitahuan Han","template":"PEMBERITAHUAN HAN.docx","tahap":"03 Tersangka","nomor":{"no_surat":"pemb_han"},"butuh":["sp_han"]},
  {"id":"sp_henti_lidik","nama":"SP Henti Lidik","template":"SP HENTI LIDIK.docx","tahap":"01 Lidik",
   "nomor":{"no_sp_henti_lidik":"sp_henti_lidik","no_tap_henti_lidik":"tap_henti_lidik"},"tanggal_simpan":"sp_henti_lidik"},
  {"id":"tap_henti_lidik","nama":"S.Tap Henti Lidik","template":"S. TAP HENTI LIDIK.docx","tahap":"01 Lidik",
   "nomor":{"no_tap_henti_lidik":"tap_henti_lidik"},"tanggal_simpan":"tap_henti_lidik"},
  {"id":"sp_henti_sidik","nama":"SP Henti Sidik","template":"SP HENTI SIDIK.docx","tahap":"02 Sidik",
   "nomor":{"no_sp_henti_sidik":"sp_henti_sidik","no_tap_henti_sidik":"tap_henti_sidik"},"tanggal_simpan":"sp_henti_sidik"},
  {"id":"tap_henti_sidik","nama":"S.Tap Henti Sidik","template":"S. TAP HENTI SIDIK.docx","tahap":"02 Sidik",
   "nomor":{"no_tap_henti_sidik":"tap_henti_sidik"},"tanggal_simpan":"tap_henti_sidik"},
]
TURUNAN_DEFAULT = {
  "mode_ba": ["tanggal_ba"],
  "hitung": [
    {"hasil":"tanggal_akhir_sp_kap","dari":"tanggal_surat","tambah_hari":1},
    {"hasil":"tanggal_akhir_tahan","dari":"tanggal_mulai_tahan","tambah_hari":"lama_tahanan","kurang":1}
  ],
  "huruf": ["lama_tahanan"]
}
BACA_ULANG_DEFAULT = {
  "pola": {
    "lp":"LP/B/\\s*(\\d+)\\s*/", "sp_lidik":"SP\\.?\\s*Lidik/\\s*(\\d+)", "sp_gas_lidik":"SP\\.?\\s*Gas\\.?\\s*Lidik/\\s*(\\d+)", "spgl":"S\\.?\\s*Pgl/\\s*(\\d+)",
    "sp_sidik":"SP\\.?\\s*Sidik/\\s*(\\d+)", "sp_gas":"SP\\.?\\s*Gas/\\s*(\\d+)", "spdp":"SPDP/\\s*(\\d+)",
    "sp_kap":"SP\\.?\\s*Kap/\\s*(\\d+)", "sp_han":"SP\\.?\\s*Han/\\s*(\\d+)", "sp_sita":"SP\\.?\\s*Sita/\\s*(\\d+)",
    "stp":"STP/\\s*(\\d+)", "tap_tsk":"S\\.?\\s*Tap(?:\\.?\\s*Tsk)?/\\s*(\\d+)", "surat":"Nomor\\s*:\\s*B/\\s*(\\d+)"
  },
  "konteks": {"sp_kap":"SP\\.Kap/\\s{10}/", "sp_han":"SP\\.Han/\\s{10}/", "sp_sita":"SP\\.Sita/\\s{10}/", "stp":"STP/\\s{10}/", "spgl":"S\\.Pgl/\\s{10}/"}
}
PERSONEL_DEFAULT = [
  {"id":"kasat","nama":"NAMA KASAT, S.H.","pangkat":"AKP","nrp":"00000000","hp":"0812-0000-0001","jabatan":"Kasat Reskrim"},
  {"id":"kanit2","nama":"ANDRIONO, S.H.","pangkat":"IPDA","nrp":"00000000","hp":"0812-0000-0002","jabatan":"Kanit II Satreskrim"},
  {"id":"irfan","nama":"IRFAN","pangkat":"BRIGPOL","nrp":"00000000","hp":"0812-0000-0003","jabatan":"Penyidik Pembantu"},
  {"id":"anggota2","nama":"NAMA ANGGOTA DUA","pangkat":"BRIPKA","nrp":"00000000","hp":"0812-0000-0004","jabatan":"Penyidik Pembantu"},
]
CONTOH_PERKARA = {
  "perkara": {"asal_lp":"SPKT POLRES MALANG","pasal":"Pasal 378 KUHP","jenis_pidana":"penipuan",
    "uraian_pidana":"penipuan sebagaimana dimaksud dalam Pasal 378 KUHP","tempat_kejadian":"Kab. Malang",
    "alamat_kantor":"Jl. Ahmad Yani No. 1 Kepanjen, Kab. Malang","pn":"Pengadilan Negeri Kepanjen",
    "tempat_tahanan":"Rutan Polres Malang","lama_tahanan":"20","ruang_pemeriksaan":"Ruang Unit II Satreskrim",
    "tempat_sita":"Kepanjen, Kab. Malang","barang_bukti":"a. 1 (satu) unit handphone merk X;\nb. 1 (satu) lembar bukti transfer."},
  "pelapor": {"pelapor_sapaan":"Sdri.","pelapor_nama":"NAMA PELAPOR","pelapor_alamat":"Dsn. A, Ds. B, Kec. C, Kab. Malang","pelapor_hp":"0813-0000-0000"},
  "terlapor": {"terlapor_nama":"NAMA TERLAPOR","terlapor_nik":"3507000000000001","terlapor_jk":"Laki-laki","terlapor_ttl":"Malang, 1 Januari 1990",
    "terlapor_pekerjaan":"Swasta","terlapor_agama":"Islam","terlapor_kewarganegaraan":"Indonesia","terlapor_alamat":"Ds. D, Kec. E, Kab. Malang"},
  "tersangka": {"tersangka_nama":"NAMA TERLAPOR","tersangka_nik":"3507000000000001","tersangka_jk":"Laki-laki","tersangka_ttl":"Malang, 1 Januari 1990",
    "tersangka_pekerjaan":"Swasta","tersangka_agama":"Islam","tersangka_kewarganegaraan":"Indonesia","tersangka_alamat":"Ds. D, Kec. E, Kab. Malang"},
  "saksi": {"saksi_ke":"1","saksi_nama":"NAMA SAKSI","saksi_alamat":"Ds. F, Kab. Malang","saksi_pekerjaan":"Swasta","pukul_panggilan":"09.00"},
  "pemilik": {"pemilik_nama":"NAMA PEMILIK BB","pemilik_nik":"3507000000000002","pemilik_ttl":"Malang, 2 Februari 1992","pemilik_agama":"Islam",
    "pemilik_jk":"Perempuan","pemilik_kewarganegaraan":"Indonesia","pemilik_pendidikan":"SMA","pemilik_pekerjaan":"Wiraswasta",
    "pemilik_alamat":"Ds. G, Kab. Malang","pemilik_hp":"0815-0000-0000"},
  "undangan": {"pihak_nama":"NAMA PELAPOR","pihak_alamat":"Dsn. A, Ds. B, Kec. C, Kab. Malang","pihak_hp":"0813-0000-0000",
    "pukul_undangan":"10.00","tempat_undangan":"Ruang Unit II Satreskrim Polres Malang"},
  "ba": {"tanggal_ba":"2026-11-14","pukul_ba":"10.00"},
  "tim": {"kasat":"kasat","penyidik":"kanit2","pembantu1":"irfan","pembantu2":"anggota2","saksi1":"irfan","saksi2":"anggota2"},
  "nomor": {"lp":"123"},
  "tanggal": {"lp":"2026-11-02","kejadian":"2026-10-20","panggilan":"2026-11-20","undangan":"2026-11-18",
    "mulai_tahan":"2026-11-14","gelar":"2026-11-12","resume":"2026-11-13","kap":"2026-11-14","ba_sita":"2026-11-10"}
}

def cmd_init(_):
    CFG_DIR.mkdir(exist_ok=True); TPL_DIR.mkdir(exist_ok=True)
    bawaan = {
      "config.json": {"templates_sumber": r"E:\TEMPLATE MINDIK\TEMPLATE\SUDAH CEK REVIS atau TIDAK", "perkara_dir": "perkara"},
      "dokumen.json": DOKUMEN_DEFAULT, "turunan.json": TURUNAN_DEFAULT,
      "baca_ulang.json": BACA_ULANG_DEFAULT, "personel.json": PERSONEL_DEFAULT,
    }
    for nama, isi in bawaan.items():
        p = CFG_DIR / nama
        if p.exists(): print(f"[ADA ] {p}")
        else: simpan(p, isi); print(f"[BUAT] {p}")
    p = BASE / "contoh_perkara.json"
    if not p.exists(): simpan(p, CONTOH_PERKARA); print(f"[BUAT] {p}")
    print("\nLangkah berikut:\n  python mesin.py normalisasi\n  python mesin.py placeholder contoh_perkara.json\n  python mesin.py generate contoh_perkara.json --semua --buka")

# ============================================================ MAIN
def main():
    ap = argparse.ArgumentParser(description="Mesin PILUN Tahap 1"); sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("init").set_defaults(fn=cmd_init)
    sp.add_parser("normalisasi").set_defaults(fn=cmd_normalisasi)
    s = sp.add_parser("placeholder"); s.add_argument("perkara"); s.set_defaults(fn=cmd_placeholder)
    s = sp.add_parser("generate"); s.add_argument("perkara"); s.add_argument("--semua", action="store_true")
    s.add_argument("--dok"); s.add_argument("--tahap"); s.add_argument("--tanggal"); s.add_argument("--buka", action="store_true"); s.set_defaults(fn=cmd_generate)
    s = sp.add_parser("isi-nomor"); s.add_argument("perkara"); s.add_argument("docx"); s.add_argument("key"); s.add_argument("nilai"); s.set_defaults(fn=cmd_isi_nomor)
    s = sp.add_parser("sebar-nomor"); s.add_argument("perkara"); s.add_argument("key"); s.add_argument("nilai"); s.set_defaults(fn=cmd_sebar_nomor)
    s = sp.add_parser("baca-ulang"); s.add_argument("perkara"); s.add_argument("docx"); s.add_argument("--dok"); s.add_argument("--timpa", action="store_true"); s.set_defaults(fn=cmd_baca_ulang)
    a = ap.parse_args(); a.fn(a)

if __name__ == "__main__":
    main()

def cek_konflik(folder):
    # daftar file mencurigakan di folder perkara: salinan hasil tabrakan sinkronisasi Drive (mis. perkara (1).json, *conflict*)
    hasil = []
    for f in Path(folder).iterdir():
        n = f.name.lower()
        if n == 'perkara.json' or n.startswith('perkara.json.bak_') or n.startswith('.kunci') or n.startswith('~$'): continue
        if n.endswith('.json') or 'conflict' in n or 'konflik' in n or ' (1)' in n: hasil.append(f.name)
    return sorted(hasil)
