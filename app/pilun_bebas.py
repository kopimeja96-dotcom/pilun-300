# pilun_bebas.py - Langkah K188 (22 Nov 2026): fitur BUAT DOKUMEN BEBAS.
# Dokumen dibuat tanpa laporan. Data disimpan di <induk perkara_dir>\dokumen_bebas\<tahun>\<pembuat>_<tanggal>_<jam>\isian.json
# dan TIDAK masuk indeks perkara, sehingga tidak muncul di LAPORAN dan DASHBOARD.
# Dimuat ui.py lewat init_app(app, ambil); ambil(nama) mengembalikan nama global milik ui.py.
import copy, itertools, json, os, re, secrets, subprocess, sys, time
from pathlib import Path
from urllib.parse import urlencode
from flask import abort, redirect, render_template, request

NAMA_ISIAN = "isian.json"
ID_RE = re.compile(r"^(\d{4})/([A-Za-z0-9_\-]{1,80})$")
MAKS_PER_LANGKAH = 8
JENIS = (("LP", "LP"), ("LPM", "LPM"), ("SPM", "Pengaduan (SPM)"))
_ambil = None
_HASIL = {}


def G(nama):
    return _ambil(nama)


def _peran(x):
    p = (x or {}).get("peran") or []
    if isinstance(p, str):
        p = [p]
    return {str(v).strip().lower() for v in p}


def _unit(x):
    return str((x or {}).get("unit") or "").strip()


def _pid(x):
    return str((x or {}).get("id") or "").strip()


def akar_bebas():
    """Folder induk dokumen bebas. PILUN_BEBAS_DIR hanya untuk uji otomatis."""
    env = os.environ.get("PILUN_BEBAS_DIR")
    if env:
        return Path(env)
    cfg = G("CFG")
    if cfg.get("bebas_dir"):
        return Path(cfg["bebas_dir"])
    d = Path(cfg.get("perkara_dir", "perkara"))
    if not d.is_absolute():
        d = G("AKAR") / d
    return d.parent / "dokumen_bebas"


def _folder(bid):
    m = ID_RE.match(str(bid or ""))
    if not m:
        return None
    f = akar_bebas() / m.group(1) / m.group(2)
    return f if (f / NAMA_ISIAN).is_file() else None


def _muat(bid):
    f = _folder(bid)
    if f is None:
        abort(404)
    try:
        P = json.loads((f / NAMA_ISIAN).read_text(encoding="utf-8"))
    except Exception:
        P = None
    if not isinstance(P, dict) or not isinstance(P.get("bebas"), dict):
        abort(404)
    return f, P


def _boleh(s, P):
    """Boleh membuka: pembuat, pengelola, serta Kanit/operator unit pembuat."""
    B = P.get("bebas") or {}
    if not s.get("ok"):
        return False
    if s.get("id") == B.get("bebas_pembuat"):
        return True
    peran = _peran(s)
    if "pengelola" in peran:
        return True
    unit = str(B.get("bebas_unit") or "").strip()
    return bool(unit) and str(s.get("unit") or "").strip() == unit and bool({"kanit", "operator"} & peran)


def _berkas(f):
    return sorted(str(x.relative_to(f)).replace("\\", "/") for x in f.rglob("*.docx") if not x.name.startswith("~$"))


def _aktif():
    return [x for x in G("_personel_aktif")() if isinstance(x, dict) and _pid(x)]


def _kasat():
    return next((_pid(x) for x in _aktif() if "kasat" in _peran(x)), "")


def _kanit(unit):
    return next((_pid(x) for x in _aktif() if unit and _unit(x) == unit and "kanit" in _peran(x)), "")


def _calon(unit=""):
    """Calon penyidik pembantu: [(unit, [(id, sebutan), ...]), ...]."""
    bukan, peta = G("_bukan_penyidik"), G("_peta_sebutan")()
    per = [x for x in _aktif() if _unit(x) and (not unit or _unit(x) == unit)
           and not bukan(x) and not ({"kanit", "kasat", "kbo"} & _peran(x))]
    per.sort(key=lambda x: (_unit(x), _pid(x)))
    return [(u, [(_pid(x), peta.get(_pid(x)) or _pid(x)) for x in g]) for u, g in itertools.groupby(per, key=_unit)]


def _tim_untuk(s):
    """Aturan tim. mode 'sendiri': pembuat = penyidik pembantu. mode 'pilih': pembuat memilih penyidik pembantu."""
    unit = str(s.get("unit") or "").strip()
    org = next((x for x in _aktif() if _pid(x) == s.get("id")), {})
    peran = _peran(org) | _peran(s)
    if unit and not G("_bukan_penyidik")(org) and not ({"kanit", "kasat", "kbo"} & peran):
        return {"mode": "sendiri", "unit": unit, "calon": []}
    return {"mode": "pilih", "unit": unit, "calon": _calon(unit)}


def _penyidik_untuk(s, unit):
    if unit and "kanit" in _peran(s) and str(s.get("unit") or "").strip() == unit:
        return s["id"]
    return _kanit(unit)


def _susun_tim(s, pembantu):
    t = _tim_untuk(s)
    if t["mode"] == "sendiri":
        unit, pembantu = t["unit"], s["id"]
    else:
        sah = {i: u for u, g in t["calon"] for i, _ in g}
        pembantu = str(pembantu or "").strip()
        if pembantu and pembantu not in sah:
            return None, "penyidik pembantu yang dipilih tidak ada di daftar"
        if not pembantu and sah:
            return None, "penyidik pembantu belum dipilih"
        unit = sah.get(pembantu) or t["unit"]
    return {"unit": unit, "kasat": _kasat(), "penyidik": _penyidik_untuk(s, unit), "pembantu1": pembantu}, ""


def _baru(s, tim):
    P = copy.deepcopy(G("KERANGKA"))
    for k in ("perkara", "pelapor", "terlapor", "tim", "nomor", "tanggal", "kelola"):
        if not isinstance(P.get(k), dict):
            P[k] = {}
    P["pelapor"].setdefault("jenis_dasar", "LP")
    P["pelapor"].setdefault("pengadu", "")
    P["tim"].update(kasat=tim["kasat"], penyidik=tim["penyidik"], pembantu1=tim["pembantu1"])
    P["kelola"].update(unit=tim["unit"], penyidik_utama=tim["pembantu1"], status="bebas")
    P["bebas"] = {"bebas_id": "", "bebas_pembuat": s["id"], "bebas_unit": str(s.get("unit") or "").strip(),
                  "bebas_dibuat": time.strftime("%Y-%m-%d %H:%M"), "bebas_ket": ""}
    return P


def _ids(daftar):
    mau = {str(x).strip() for x in daftar}
    return [d["id"] for d in G("DOKUMEN") if d.get("id") in mau]


def _isian_gabung(P, ids):
    """Gabungan isian semua dokumen terpilih: [(bagian, [isian, ...]), ...] tanpa kembar."""
    isian_dok, urut, peta = G("_isian_dok"), [], {}
    for d in G("DOKUMEN"):
        if d.get("id") not in ids:
            continue
        for sec, brs in isian_dok(P, d):
            if sec not in peta:
                peta[sec] = []
                urut.append(sec)
            ada = {x["nama"] for x in peta[sec]}
            peta[sec] += [x for x in brs if x["nama"] not in ada]
    return [(sec, peta[sec]) for sec in urut]


def _langkah(bagian):
    """Pecah isian jadi beberapa pop-up bila banyak."""
    hasil, kini, n = [], [], 0
    for sec, brs in bagian:
        if kini and n + len(brs) > MAKS_PER_LANGKAH:
            hasil.append(kini)
            kini, n = [], 0
        kini.append((sec, brs))
        n += len(brs)
    if kini:
        hasil.append(kini)
    return [{"judul": "Data: " + ", ".join(sec.replace("_", " ") for sec, _ in g), "bagian": g} for g in hasil]


def _teks_tim(P, pilih, unit):
    peta, t = G("_peta_sebutan")(), (P.get("tim") or {})
    def nm(k, kosong):
        v = str(t.get(k) or "").strip()
        return (peta.get(v) or v) if v else kosong
    return " | ".join((
        "Kasat: " + nm("kasat", "(tidak ditemukan)"),
        "Penyidik: " + nm("penyidik", "Kanit dari unit penyidik pembantu yang dipilih" if (pilih and not unit) else "(Kanit tidak ditemukan)"),
        "Penyidik pembantu: " + nm("pembantu1", "dipilih di atas" if pilih else "(kosong)")))


def _kembali(bid="", **kw):
    q = {k: v for k, v in dict(kw, b=bid).items() if v}
    return redirect("/bebas" + ("?" + urlencode(q) if q else ""), code=303)


def _daftar(s, peta):
    akar, hasil = akar_bebas(), []
    if not akar.is_dir():
        return hasil
    for j in akar.glob("*/*/" + NAMA_ISIAN):
        try:
            P = json.loads(j.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(P, dict) or not isinstance(P.get("bebas"), dict) or not _boleh(s, P):
            continue
        B, f = P["bebas"], j.parent
        pb = str(B.get("bebas_pembuat") or "")
        hasil.append({"id": f.parent.name + "/" + f.name, "ket": B.get("bebas_ket", ""), "pembuat": peta.get(pb) or pb,
                      "dibuat": str(B.get("bebas_dibuat") or ""), "n": len(_berkas(f))})
    hasil.sort(key=lambda x: (x["dibuat"], x["id"]), reverse=True)
    return hasil[:200]


def halaman():
    s = G("_saya")()
    bid = request.args.get("b", "")
    peta = G("_peta_sebutan")()
    kini, sudah = None, {"nomor": [], "dok": []}
    if bid:
        f, P = _muat(bid)
        if not _boleh(s, P):
            abort(403)
        B, berkas, dari = P["bebas"], _berkas(f), G("_dok_dari_file")
        sudah = {"nomor": sorted(k for k, v in (P.get("nomor") or {}).items() if str(v or "").strip()),
                 "dok": sorted({d["id"] for d in (dari(r) for r in berkas) if d})}
        pb = str(B.get("bebas_pembuat") or "")
        kini = {"id": bid, "ket": B.get("bebas_ket", ""), "dibuat": B.get("bebas_dibuat", ""), "pembuat": peta.get(pb) or pb,
                "tim": _teks_tim(P, False, ""), "folder": str(f), "berkas": berkas, "hapus": _boleh_hapus(s, P)}
    dok = [{"id": d["id"], "nama": d.get("nama", d["id"]), "tahap": d.get("tahap", ""),
            "butuh": list(d.get("butuh") or []), "nomor": list((d.get("nomor") or {}).values())} for d in G("DOKUMEN")]
    return render_template("bebas.html", saya=s, saya_nama=peta.get(s["id"]) or s["id"], dok=dok, sudah=sudah, kini=kini,
                           daftar=[] if kini else _daftar(s, peta), hasil=_HASIL.pop(request.args.get("hasil", ""), None),
                           pesan=request.args.get("pesan", ""), salah=request.args.get("salah", ""), akar=str(akar_bebas()))


def isian():
    if request.headers.get("X-Pilun") != "1":
        abort(403)
    s = G("_saya")()
    ids = _ids(request.args.get("dok", "").split(","))
    if not ids:
        abort(400)
    bid = request.args.get("b", "")
    pilih, calon, unit, buang = False, [], "", set()
    if bid:
        f, P = _muat(bid)
        if not _boleh(s, P):
            abort(403)
    else:
        t = _tim_untuk(s)
        pilih, calon, unit = t["mode"] == "pilih", t["calon"], t["unit"]
        P = _baru(s, {"unit": unit, "kasat": _kasat(), "penyidik": _penyidik_untuk(s, unit) if unit else "",
                      "pembantu1": "" if pilih else s["id"]})
        if pilih:
            buang.add("tim__pembantu1")
            if not unit:
                buang.add("tim__penyidik")
    bagian = [(sec, [x for x in brs if x["nama"] not in buang]) for sec, brs in _isian_gabung(P, set(ids))]
    bagian = [(sec, brs) for sec, brs in bagian if brs]
    pl = P.get("pelapor") if isinstance(P.get("pelapor"), dict) else {}
    return render_template("bebas_isian.html", ket=(P.get("bebas") or {}).get("bebas_ket", ""), jenis=JENIS,
                           jd=(str(pl.get("jenis_dasar") or "").strip() or "LP").upper(), pengadu=pl.get("pengadu", "") or "",
                           no_lp=(P.get("nomor") or {}).get("lp", "") or "", tgl_lp=(P.get("tanggal") or {}).get("lp", "") or "",
                           tim_pilih=pilih, calon=calon, tim_teks=_teks_tim(P, pilih, unit), langkah=_langkah(bagian))


def _generate(j, ids):
    akar = akar_bebas()
    try:
        rel = j.resolve().parent.relative_to(akar.resolve())
    except ValueError:
        return 1, "Ditolak: berkas isian berada di luar folder dokumen bebas."
    if len(rel.parts) != 2:
        return 1, "Ditolak: susunan folder dokumen bebas tidak sesuai."
    # PILUN_PERKARA_DIR mengarahkan mesin.py agar menulis ke folder dokumen bebas ini, bukan ke folder perkara.
    env = dict(os.environ, PILUN_PERKARA_DIR=str(akar), PYTHONIOENCODING="utf-8")
    cmd = [sys.executable, str(G("AKAR") / "mesin.py"), "generate", str(j), "--dok", ",".join(ids)]
    try:
        r = subprocess.run(cmd, cwd=str(G("AKAR")), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=300, env=env)
    except subprocess.TimeoutExpired:
        return 1, "Pembuatan dokumen melewati batas waktu 5 menit."
    return r.returncode, ((r.stdout or "") + (("\n[stderr]\n" + r.stderr) if (r.stderr or "").strip() else "")).strip()



def buat():
    s = G("_saya")()
    fm = request.form
    bid = fm.get("b", "").strip()
    ids = _ids(fm.getlist("dok"))

    def tolak(pesan):
        return _kembali(bid, salah="Ditolak: %s. Tidak ada yang disimpan dan dokumen tidak dibuat." % pesan)

    def bersih(v, maks=None):
        t = "\n".join(b.rstrip() for b in str(v or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")).strip()
        return t[:maks] if maks else t

    if not ids:
        return tolak("tidak ada dokumen yang dicentang")
    tgl_sah = G("_tgl_sah")
    if bid:
        f, P = _muat(bid)
        if not _boleh(s, P):
            abort(403)
    else:
        tim, salah = _susun_tim(s, fm.get("pembantu1"))
        if salah:
            return tolak(salah)
        f, P = None, _baru(s, tim)
    for k in ("pelapor", "nomor", "tanggal", "tim"):
        if not isinstance(P.get(k), dict):
            P[k] = {}
    if "ket" in fm:
        P["bebas"]["bebas_ket"] = bersih(fm["ket"], 120).replace("\n", " ")
    if "jenis_dasar" in fm:
        jd = fm["jenis_dasar"].strip().upper()
        P["pelapor"]["jenis_dasar"] = jd if jd in {v for v, _ in JENIS} else "LP"
    if "pengadu" in fm:
        P["pelapor"]["pengadu"] = bersih(fm["pengadu"], 120)
    if "no_lp" in fm:
        P["nomor"]["lp"] = bersih(fm["no_lp"], 60).replace("\n", " ")
    if "tgl_lp" in fm:
        t = fm["tgl_lp"].strip()
        if t and not tgl_sah(t):
            return tolak("tanggal laporan tidak dikenali sebagai tanggal")
        P["tanggal"]["lp"] = t
    personel_sah = {i for _, g in G("_pilihan_personel")() for i, _ in g}
    for sec, brs in _isian_gabung(P, set(ids)):
        if not isinstance(P.get(sec), dict):
            continue
        for x in brs:
            if x["nama"] not in fm:
                continue
            lama, baru = P[sec].get(x["k"]), bersih(fm[x["nama"]])
            if lama is None and baru == "":
                continue
            if isinstance(lama, int) and not isinstance(lama, bool) and baru.lstrip("-").isdigit():
                baru = int(baru)
            if sec == "tanggal" and x["k"] != "kejadian" and baru and not tgl_sah(baru):
                return tolak("%s tidak dikenali sebagai tanggal" % x["label"])
            if sec == "tim" and baru and baru not in personel_sah:
                return tolak("%s bukan personel yang terdaftar" % x["label"])
            P[sec][x["k"]] = baru
    # Dokumen dasar: nomor boleh dilewati; bila nomor diisi, tanggal dokumennya wajib.
    pemilik = G("_pemilik_nomor")
    butuh = sorted({k for d in G("DOKUMEN") if d.get("id") in ids for k in (d.get("butuh") or [])})
    for k in butuh:
        sp = pemilik(k)
        if sp and sp["id"] in ids:
            continue   # dokumen dasarnya ikut dibuat sekarang
        nilai = bersih(fm.get("nomor__" + k, ""), 60).replace("\n", " ")
        tgl = fm.get("tgldasar__" + (sp["id"] if sp else "nomor:" + k), "").strip()
        kunci_tgl = (sp or {}).get("tanggal_simpan") or k
        if tgl and not tgl_sah(tgl):
            return tolak("tanggal dokumen dasar %s tidak dikenali sebagai tanggal" % k)
        if nilai:
            if not tgl and not str(P["tanggal"].get(kunci_tgl) or "").strip():
                return tolak("nomor %s diisi tanpa tanggal dokumennya" % k)
            P["nomor"][k] = nilai
        if tgl:
            P["tanggal"][kunci_tgl] = tgl
    if f is None:
        tahun = time.strftime("%Y")
        dasar = re.sub(r"[^A-Za-z0-9_\-]+", "_", str(s["id"])).strip("_")[:40] or "X"
        nama = dasar + "_" + time.strftime("%Y%m%d_%H%M%S")
        f, n = akar_bebas() / tahun / nama, 1
        while f.exists():
            n += 1
            f = akar_bebas() / tahun / ("%s_%d" % (nama, n))
        try:
            f.mkdir(parents=True)
        except Exception as e:
            return tolak("folder dokumen bebas tidak bisa dibuat (%s)" % type(e).__name__)
        bid = tahun + "/" + f.name
        P["bebas"]["bebas_id"] = bid
    G("_catat")(P, s["id"], "dokumen bebas: buat " + ", ".join(ids))
    j = f / NAMA_ISIAN
    try:
        G("_simpan_aman")(j, P)
    except Exception as e:
        return tolak("isian tidak bisa disimpan (%s)" % type(e).__name__)
    rc, keluaran = _generate(j, ids)
    if len(_HASIL) > 50:
        _HASIL.clear()
    token = secrets.token_hex(8)
    _HASIL[token] = {"judul": "Buat dokumen bebas: " + ", ".join(ids), "rc": rc, "keluaran": keluaran}
    return _kembali(bid, hasil=token)


def buka():
    """Buka satu dokumen (rel) atau foldernya (rel kosong) di komputer ini."""
    s = G("_saya")()
    bid = request.form.get("b", "")
    f, P = _muat(bid)
    if not _boleh(s, P):
        abort(403)
    rel = request.form.get("rel", "").strip()
    akar = f.resolve()
    t = akar
    if rel:
        t = (f / rel).resolve()
        if not (t.is_file() and t.suffix.lower() == ".docx" and akar in t.parents):
            abort(400)
    if not hasattr(os, "startfile"):
        return _kembali(bid, salah="Membuka berkas hanya tersedia di Windows.")
    try:
        os.startfile(str(t))
    except Exception as e:
        return _kembali(bid, salah="Tidak bisa dibuka (%s)." % type(e).__name__)
    return _kembali(bid, pesan="Dibuka: " + (rel or "folder dokumen bebas"))


# Langkah K189 (22 Nov 2026): hapus dokumen bebas. Hanya pembuat dan pengelola.
def _boleh_hapus(s, P):
    """Boleh menghapus: pembuat dan pengelola saja."""
    B = P.get("bebas") or {}
    return bool(s.get("ok")) and (s.get("id") == B.get("bebas_pembuat") or "pengelola" in _peran(s))


def akar_terhapus():
    a = akar_bebas()
    return a.parent / (a.name + "_terhapus")


def hapus():
    """Hapus satu dokumen bebas: foldernya dipindahkan ke folder dokumen_bebas_terhapus, tidak dimusnahkan."""
    s = G("_saya")()
    bid = request.form.get("b", "")
    f, P = _muat(bid)
    if not _boleh_hapus(s, P):
        abort(403)
    induk = akar_terhapus() / f.parent.name
    nama = f.name + "_dihapus_" + time.strftime("%Y%m%d_%H%M%S")
    tujuan, n = induk / nama, 1
    while tujuan.exists():
        n += 1
        tujuan = induk / ("%s_%d" % (nama, n))
    try:
        induk.mkdir(parents=True, exist_ok=True)
        f.rename(tujuan)
    except Exception as e:
        return _kembali(bid, salah="Tidak bisa dihapus (%s). Tutup dulu dokumennya bila sedang terbuka di Word, lalu coba lagi." % type(e).__name__)
    try:
        G("_catat")(P, s["id"], "dokumen bebas: dihapus")
        G("_simpan_aman")(tujuan / NAMA_ISIAN, P)
    except Exception:
        pass
    return _kembali("", pesan="Dokumen bebas dihapus. Foldernya dipindahkan ke: %s" % tujuan)


def init_app(app, ambil):
    global _ambil
    _ambil = ambil
    app.add_url_rule("/bebas", "bebas_halaman", halaman)
    app.add_url_rule("/bebas/isian", "bebas_isian", isian)
    app.add_url_rule("/bebas/buat", "bebas_buat", buat, methods=["POST"])
    app.add_url_rule("/bebas/buka", "bebas_buka", buka, methods=["POST"])
    app.add_url_rule("/bebas/hapus", "bebas_hapus", hapus, methods=["POST"])
