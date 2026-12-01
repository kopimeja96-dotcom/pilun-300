# pilun_kanit.py - Langkah K191 (22 Nov 2026): DASHBOARD KANIT.
# Hanya membaca baris daftar dari ui._rows_daftar. Tidak mengubah perkara, indeks, maupun Drive.
import datetime, time
from urllib.parse import urlencode
from flask import abort, redirect, render_template, request

G = None
SELESAI = ("tahap2", "henti_lidik", "sp3", "rj")
PERAN_UNIT = {"kanit", "operator"}
PERAN_ATAS = {"kasat", "kbo", "pengelola"}
WARNA = ["#1a5fb4", "#e66100", "#26a269", "#a51d2d", "#613583", "#5e5c64"]
BULAN = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split()


def _peran(x):
    p = x.get("peran") or []
    if isinstance(p, str):
        p = [p]
    return {str(v).strip().lower() for v in p}


def _akses(s):
    """-> (boleh membuka, boleh memilih unit)."""
    if not s.get("ok"):
        return False, False
    p = _peran(s)
    if p & PERAN_ATAS:
        return True, True
    if p & PERAN_UNIT and str(s.get("unit") or "").strip():
        return True, False
    return False, False


def saring_daftar(rows, a):
    """Dipanggil ui.daftar: menyaring Daftar Laporan bila alamatnya datang dari DASHBOARD KANIT."""
    if not a.get("kanit"):
        return rows
    unit, pj, st = (a.get(k, "").strip() for k in ("unit", "pj", "status"))
    if unit:
        rows = [r for r in rows if str(r["unit"] or "").strip() == unit]
    if pj:
        rows = [r for r in rows if r["pj"] == pj]
    if st:
        rows = [r for r in rows if r["status"] == st]
    if a.get("berjalan"):
        rows = [r for r in rows if r["status"] not in SELESAI]
    return rows


def _bulan(teks):
    try:
        y, m = (int(v) for v in str(teks).split("-")[:2])
        return (y, m) if 2000 <= y <= 2100 and 1 <= m <= 12 else None
    except Exception:
        return None


def _rentang(a):
    """-> (daftar (tahun, bulan), pilihan cepat 3/6/12 atau 0 bila rentang diisi sendiri)."""
    t = datetime.date.today()
    kini = t.year * 12 + t.month - 1
    d, s = _bulan(a.get("dari", "")), _bulan(a.get("sampai", ""))
    bln, i, z = 0, 0, -1
    if d:
        i = d[0] * 12 + d[1] - 1
        z = (s[0] * 12 + s[1] - 1) if s else kini
    if not d or z < i:
        try:
            bln = int(a.get("bln", 12))
        except Exception:
            bln = 12
        bln = bln if bln in (3, 6, 12) else 12
        i, z = kini - bln + 1, kini
    z = min(z, i + 59)
    return [(k // 12, k % 12 + 1) for k in range(i, z + 1)], bln


def _tren(rows, bulan):
    idx = {b: i for i, b in enumerate(bulan)}
    n, hit, tanpa = len(bulan), {}, 0
    for r in rows:
        b = _bulan(r.get("tgl_iso") or "")
        if not b:
            tanpa += 1
            continue
        if b in idx:
            nama = str(r.get("pidana") or "").strip() or "(belum diisi)"
            hit.setdefault(nama, [0] * n)[idx[b]] += 1
    urut = sorted(hit, key=lambda k: (-sum(hit[k]), k.lower()))
    seri = [(k, hit[k]) for k in urut[:5]]
    if len(urut) > 5:
        seri.append(("lainnya", [sum(hit[k][i] for k in urut[5:]) for i in range(n)]))
    kiri, atas, bawah = 34, 14, 176
    langkah = (720 - kiri - 10) / n
    lb = min(42, langkah * 0.7)
    total = [sum(v[i] for _, v in seri) for i in range(n)]
    maks = max(total + [1])
    skala = (bawah - atas) / maks
    tiap = (n + 11) // 12
    kotak, label, angka = [], [], []
    for i, (y, m) in enumerate(bulan):
        x, dasar = kiri + langkah * i + (langkah - lb) / 2, bawah
        for j, (nama, v) in enumerate(seri):
            if v[i]:
                h = v[i] * skala
                dasar -= h
                kotak.append({"x": round(x, 1), "y": round(dasar, 1), "w": round(lb, 1), "h": round(h, 1), "warna": WARNA[j],
                              "judul": "%s, %s %d: %d laporan" % (nama, BULAN[m - 1], y, v[i])})
        if total[i]:
            angka.append((round(x + lb / 2, 1), round(dasar - 3, 1), total[i]))
        if i % tiap == 0:
            label.append((round(x + lb / 2, 1), "%s %02d" % (BULAN[m - 1], y % 100)))
    return {"kotak": kotak, "label": label, "angka": angka, "jumlah": sum(total), "tanpa": tanpa,
            "garis": [(round(bawah - g * skala, 1), g) for g in sorted({0, (maks + 1) // 2, maks})],
            "legenda": [(nama, WARNA[j], sum(v)) for j, (nama, v) in enumerate(seri)]}


def _per_penyidik(rows, unit, selesai):
    """Jumlah perkara per penyidik pembantu penanggung jawab di unit. Yang 0 perkara tetap tampil."""
    peta, sebut = G("_peta_sebutan")(), G("_sebut")
    hit = {}
    for x in G("_personel_aktif")():
        if x.get("id") and str(x.get("unit") or "").strip() == unit and "pembantu" in _peran(x):
            hit[x["id"]] = 0
    for r in rows:
        if r["pj"] and (selesai or r["status"] not in SELESAI):
            hit[r["pj"]] = hit.get(r["pj"], 0) + 1
    maks = max(list(hit.values()) + [1])
    hasil = []
    for pid, n in hit.items():
        nama = str(sebut(pid, peta) or pid)
        q = {"kanit": 1, "unit": unit, "pj": pid}
        if not any(r.get("arsip") for r in rows):      # K196: tanpa arsip, daftar juga tanpa arsip
            q["arsip"] = "0"
        if not selesai:
            q["berjalan"] = 1
        q["pesan"] = "Dari DASHBOARD KANIT: perkara %syang ditangani %s" % ("" if selesai else "berjalan ", nama)
        hasil.append({"id": pid, "nama": nama, "n": n, "persen": round(n * 100.0 / maks, 1), "href": "/?" + urlencode(q)})
    hasil.sort(key=lambda b: (-b["n"], b["nama"].lower()))
    return hasil


def halaman():
    s = G("_saya")()
    if not s.get("ok"):
        return redirect("/login")
    boleh, pilih = _akses(s)
    if not boleh:
        abort(403)
    a = request.args
    semua = G("_rows_daftar")(None)
    try:      # Langkah K196: arsip data lama dihitung hanya bila tombolnya dinyalakan
        import pilun_arsip as _pa
        arsip = _pa.nyala()
    except Exception:
        arsip = True
    if not arsip:
        semua = [r for r in semua if not r.get("arsip")]
    units = sorted({str(x.get("unit") or "").strip() for x in G("_personel_aktif")()} | {str(r["unit"] or "").strip() for r in semua})
    units = [u for u in units if u]
    unit = str(s.get("unit") or "").strip()
    if pilih:
        unit = a.get("unit", "").strip()
        if unit not in units:
            unit = units[0] if units else ""
    rows = [r for r in semua if str(r["unit"] or "").strip() == unit] if unit else []
    selesai = bool(a.get("selesai"))
    bulan, bln = _rentang(a)
    hit = {}
    for r in rows:
        hit[r["status"]] = hit.get(r["status"], 0) + 1

    def ke_daftar(ket, **k):
        return "/?" + urlencode(dict({"kanit": 1, "unit": unit} if arsip else {"kanit": 1, "unit": unit, "arsip": "0"}, pesan="Dari DASHBOARD KANIT: %s %s" % (ket, unit), **k))

    kartu = [("Perkara unit", len(rows), ke_daftar("semua perkara"), False)]
    for st, lbl in (("masuk", "Belum disposisi"), ("lidik", "Tahap Lidik"), ("sidik", "Tahap Sidik"), ("tersangka", "Tahap Tersangka")):
        kartu.append((lbl, hit.get(st, 0), ke_daftar(lbl.lower() + ",", status=st), st == "masuk" and hit.get(st, 0) > 0))
    diri = {k: v for k, v in (("unit", unit if pilih else ""), ("selesai", "1" if selesai else "")) if v}
    pra = [(n, "/dashboard-kanit?" + urlencode(dict(diri, bln=n)), bln == n) for n in (3, 6, 12)]
    ym = lambda b: "%04d-%02d" % b
    try:      # Langkah K206: kartu SELRA untuk unit ini
        import pilun_selra as _selra_k206
        selra_k206 = _selra_k206.kartu(rows, {"kanit": 1, "unit": unit} if arsip else {"kanit": 1, "unit": unit, "arsip": "0"}, "DASHBOARD KANIT " + unit)
    except Exception:
        selra_k206 = None
    return render_template("dashboard_kanit.html", selra=selra_k206, unit=unit, units=units, pilih=pilih, total=len(rows), kartu=kartu,
                           batang=_per_penyidik(rows, unit, selesai), selesai=selesai, tren=_tren(rows, bulan), pra=pra,
                           bln=bln or 12, dari="" if bln else ym(bulan[0]), sampai="" if bln else ym(bulan[-1]),
                           rentang="%s %d - %s %d" % (BULAN[bulan[0][1] - 1], bulan[0][0], BULAN[bulan[-1][1] - 1], bulan[-1][0]),
                           waktu=time.strftime("%d %B %Y %H:%M"))


def _menu():
    try:
        return {"kanit_menu": _akses(G("_saya")())[0]}
    except Exception:
        return {"kanit_menu": False}


def init_app(app, ambil):
    global G
    G = ambil
    app.add_url_rule("/dashboard-kanit", "dashboard_kanit", halaman)
    app.context_processor(_menu)
