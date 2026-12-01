# pilun_sinkron.py - Langkah K235 (24 Nov 2026): halaman Sinkron Spreadsheet (hanya pengelola).
# Menulis perkara LPM/Pengaduan milik PILUN ke tab unit di Google Sheets. Tahap ini hanya UNIT II.
# Perintah:  python pilun_sinkron.py uji         -> uji di folder sementara dengan lembar palsu; tidak menyentuh Drive/Google
#            python pilun_sinkron.py pasang      -> menyambung ui.py dan pilun_lama.py (dengan cadangan di cadangan\k235_*)
#            python pilun_sinkron.py kembalikan  -> membatalkan penulisan sinkron terakhir di spreadsheet
# Yang ditulis saat tombol ditekan: spreadsheet sasaran (sama dengan pilun_lama_tulis.py),
# G:\My Drive\PILUN\data_lama\sinkron_pilun.json, dan E:\PILUN\lokal\sinkron_sheets.jsonl.
import datetime, hashlib, json, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path
from urllib.parse import urlencode, urlparse

try:
    from flask import abort, redirect, render_template_string, request
except Exception:
    abort = redirect = render_template_string = request = None

import pilun_lama as L
import pilun_lama_tulis as T

AKAR = Path(r"E:\PILUN")
ALAMAT = "/developer/sinkron/"
TANDA = "Langkah K235"
NAMA_STATE = "sinkron_pilun.json"
CATATAN = AKAR / "lokal" / "sinkron_sheets.jsonl"
AKTIF = ("Unit 1", "Unit 2", "Unit 3", "Unit 4", "Unit 5")   # Langkah K253: UNIT SIBUS disisipkan di atas blok penyidik (lihat _k253_rencana)
JENIS = ("LPM", "SPM")
KOLOM = ("LPM", "KASUS", "PELAPOR", "TERLAPOR", "PENYIDIK", "KET")
KET_STATUS = {"henti_lidik": "HL", "rj": "RJ"}
G = None
_KUNCI = threading.Lock()


# ---------- pembantu ----------

def _kini():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _rapi(v):
    return " ".join(str(v or "").split())


def _sel(r, c):
    return r[c] if c < len(r) else ""


def _tab(unit):
    return next((t for t, u in L.UNIT.items() if u == unit), "")


def _tgl(teks):
    """-> 'dd/mm/yyyy' atau '' bila tidak dikenali."""
    teks = str(teks or "").strip()
    d = None
    if teks and G is not None:
        try:
            d = G("_tgl_bagian")(teks)
        except Exception:
            d = None
    if d is None:
        m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", teks)
        if m:
            d = tuple(int(x) for x in m.groups())
        else:
            m = re.match(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})$", teks)
            if m:
                d = (int(m.group(3)), int(m.group(2)), int(m.group(1)))
    if not d:
        return ""
    try:
        datetime.date(int(d[0]), int(d[1]), int(d[2]))
    except Exception:
        return ""
    return "%02d/%02d/%04d" % (int(d[2]), int(d[1]), int(d[0]))


def _nama(pid):
    try:
        return str(G("_sebut")(pid, G("_peta_sebutan")()) or pid)
    except Exception:
        return str(pid)


def _ambil(P, a, b):
    x = P.get(a)
    return str((x.get(b) if isinstance(x, dict) else "") or "").strip()


def _jenis(P):
    return _ambil(P, "pelapor", "jenis_dasar").upper()


# Langkah K238 (24 Nov 2026): tulisan kolom LPM mengikuti pola tiap tab; UNIT IV berisi KET "disposisi penyidik" selama perkara berjalan.
K238_BLN = "Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember".split()
K238_ROM = "I II III IV V VI VII VIII IX X XI XII".split()
K238_KET = {"Unit 4": "disposisi penyidik"}


# Langkah K265 (25 Nov 2026): hanya perkara bertanda kelola.tulis_sheet (toggle saat input) yang ikut sinkron;
# di unit berikut perkara tanpa penyidik pembantu menunggu (UNIT III tetap ditulis dengan PENYIDIK kosong).
K265_TUNGGU = ("Unit 1", "Unit 2", "Unit 4")


def _k265_nyala(P):
    k = P.get("kelola")
    return isinstance(k, dict) and k.get("tulis_sheet") is True


def _k238_lpm(unit, lpm, kepala, pelapor, tl, td):
    d, m, y = (int(x) for x in tl.split("/"))
    pj = "{} {} {}".format(d, K238_BLN[m - 1], y)
    no = "LPM/{}/{}/{}".format(kepala, K238_ROM[m - 1], y)
    if unit == "Unit 1":
        return (no + "/SPKT/POLRES MALANG/" + pj.upper()) if lpm else "PENGADUAN " + pelapor.upper()
    if unit == "Unit 3":
        if lpm:
            return "LPM/{}/SATRESKRIM/{}/{}/SPKT/POLRES MALANG/POLDA JAWA TIMUR, tanggal {}".format(kepala, K238_ROM[m - 1], y, pj)
        return "Pengaduan dari Sdr. {}, tanggal {}".format(pelapor.upper(), pj)
    if unit == "Unit 4":
        return (no + "/SPKT/POLRES MALANG" if lpm else "Surat Pengaduan " + pelapor) + "\nTanggal : " + pj
    return kepala + "\n" + tl + "\nDiterima tanggal " + td


def isi(P, unit):
    """Isi kolom untuk satu perkara. -> (nilai per kolom, '') atau (None, alasan)."""
    tl = _tgl(_ambil(P, "tanggal", "lp"))
    if not tl:
        return None, "tanggal laporan kosong atau tidak dikenali"
    k = P.get("kelola")
    riw = (k.get("riwayat") if isinstance(k, dict) else None) or []
    w = next((str(r.get("waktu")) for r in riw if isinstance(r, dict) and r.get("waktu")), "")
    td = _tgl(w[:10])
    if not td:
        return None, "tanggal input ke PILUN tidak tercatat di riwayat"
    if _jenis(P) == "LPM":
        kepala = _rapi(_ambil(P, "nomor", "lp"))
        if not kepala:
            return None, "nomor LPM kosong"
    else:
        kepala = "Surat Pengaduan"
    pelapor = _rapi(_ambil(P, "pelapor", "pelapor_nama") or _ambil(P, "pelapor", "pengadu"))
    if not pelapor:
        return None, "nama pelapor kosong"
    pid = _ambil(P, "tim", "pembantu1")
    if not pid and unit in K265_TUNGGU:   # Langkah K265
        return None, "menunggu: penyidik pembantu belum ditunjuk"
    return {"LPM": _k238_lpm(unit, _jenis(P) == "LPM", kepala, pelapor, tl, td),
            "KASUS": _rapi(_ambil(P, "perkara", "jenis_pidana")),
            "PELAPOR": pelapor,
            "TERLAPOR": _rapi(_ambil(P, "terlapor", "terlapor_nama")),
            "PENYIDIK": _rapi(_nama(pid)) if pid else "",
            "KET": KET_STATUS.get(_ambil(P, "kelola", "status"), K238_KET.get(unit, ""))}, ""


def _kolom(nilai):
    rows = [[L.norm(c) for c in r] for r in nilai]
    j = next((i for i, r in enumerate(rows[:20]) if "LPM" in r), None)
    if j is None:
        raise T.Tolak("baris judul tidak ditemukan di tab")
    kol = {}
    for n in KOLOM:
        if rows[j].count(n) != 1:
            raise T.Tolak("kolom %s tidak ditemukan tepat satu kali di baris judul" % n)
        kol[n] = rows[j].index(n)
    return rows, j, kol


def rencana(unit, perkara, nilai, state):
    """Menghitung apa yang akan ditulis ke satu tab. Tidak menulis apa pun. perkara = [(kunci, unit, isi perkara)]."""
    if unit == K253_UNIT:
        return _k253_rencana(perkara, nilai, state)
    rows, j, kol = _kolom(nilai)
    cL, cP = kol["LPM"], kol["PELAPOR"]
    data = [i for i in range(j + 1, len(rows)) if _sel(rows[i], cL)]
    if not data:
        raise T.Tolak("tab belum berisi baris data")
    if any(_sel(rows[i], c) for i in range(data[-1] + 1, len(rows)) for c in kol.values()):   # Langkah K238: baris bernomor kosong di bawah data dibiarkan; baris baru ditaruh di bawahnya
        raise T.Tolak("ada isi di bawah baris data terakhir (baris %d); baris baru tidak bisa ditaruh dengan aman" % (data[-1] + 1))
    berikut = len(rows)
    r = {"unit": unit, "tab": _tab(unit), "kol": kol, "tambah": [], "ubah": [], "bentrok": [], "lewat": [], "sama": 0}

    def cari(lpm, pelapor):
        return [i for i in data if rows[i][cL] == lpm and _sel(rows[i], cP) == pelapor]

    dipakai = set()
    for key, u, P in sorted(perkara, key=lambda x: x[0]):
        if _jenis(P) not in JENIS:
            continue
        st = state["baris"].get(key)
        if u != unit:
            if st and st.get("unit") == unit:
                r["bentrok"].append({"key": key, "alasan": "unit perkara di PILUN berubah menjadi %s" % (u or "kosong")})
            continue
        v, alasan = isi(P, unit)
        if v is None:
            r["lewat"].append({"key": key, "alasan": alasan})
            continue
        if st is None:
            kunci = (L.norm(v["LPM"]), L.norm(v["PELAPOR"]))
            ada = cari(*kunci)
            if ada:
                r["bentrok"].append({"key": key, "alasan": "sudah ada di spreadsheet baris %d dan bukan tulisan PILUN" % (ada[0] + 1)})
            elif kunci in dipakai:
                r["lewat"].append({"key": key, "alasan": "tulisan LPM dan pelapornya sama dengan perkara lain"})
            else:
                dipakai.add(kunci)
                r["tambah"].append({"key": key, "baris": berikut + 1, "nilai": v})
                berikut += 1
            continue
        if st.get("unit") != unit:
            r["bentrok"].append({"key": key, "alasan": "dulu ditulis ke %s" % st.get("unit")})
            continue
        ada = cari(st.get("lpm"), st.get("pelapor"))
        if len(ada) != 1:
            r["bentrok"].append({"key": key, "alasan": "baris tulisan PILUN ditemukan %d kali di tab (seharusnya 1)" % len(ada)})
            continue
        i = ada[0]
        lama = st.get("nilai") or {}
        beda = [k for k in KOLOM if _sel(rows[i], kol[k]) != L.norm(lama.get(k))]
        if beda:
            r["bentrok"].append({"key": key, "alasan": "baris %d: kolom %s sudah diubah di spreadsheet" % (i + 1, ", ".join(beda))})
        elif all(v[k] == (lama.get(k) or "") for k in KOLOM):
            r["sama"] += 1
        else:
            r["ubah"].append({"key": key, "baris": i + 1, "nilai": v, "lama": {k: lama.get(k) or "" for k in KOLOM}})
    r["sidik"] = hashlib.sha1(json.dumps([r["tab"], r["tambah"], r["ubah"]], sort_keys=True,
                                         ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
    return r


# Langkah K253 (25 Nov 2026): UNIT SIBUS. Tab tersusun per blok penyidik dengan perkara terbaru di baris teratas blok,
# jadi baris baru DISISIPKAN di atas blok penyidiknya. Baris SIBUS yang sudah ditulis tidak diperbarui (hanya dilaporkan).
K253_UNIT = "Unit 5"


# Langkah K271 (25 Nov 2026): KET baris UNIT SIBUS diperbarui (HL/RJ) saat status perkara selesai. Hanya KET; isi lain
# yang berubah tetap dilaporkan. Warna: None = tidak diwarnai; isi ("merah", "ff0000") atau ("kuning", "ffff00") bila sudah diputuskan.
K271_WARNA = ("kuning", "ffff00")   # Langkah K273 (25 Nov 2026): diputuskan kuning seperti UNIT II


def _k271_tulis_ket(lb, sheet_id, tab, kol, x, state, oleh):
    i, v, key = x["baris"] - 1, x["nilai"], x["key"]
    cK, cP = kol["KET"], kol["PELAPOR"]
    lama = x["lama"]["KET"]
    sebelum = lb.baris(tab, i + 1, max(cK, cP) + 1)
    if (L.norm(str(sebelum[cP][0] or "")) != L.norm(v["PELAPOR"])
            or L.norm(str(sebelum[cK][0] or "")) != L.norm(lama)):
        raise T.Tolak("tab %s berubah saat penulisan (baris %d); periksa ulang ringkasannya" % (tab, i + 1))
    w = K271_WARNA
    st = state["baris"].get(key) or {}
    sel = [[cK, lama, v["KET"]]]
    op = time.strftime("%Y%m%d-%H%M%S-") + hashlib.sha1(key.encode("utf-8")).hexdigest()[:8] + "-%d" % len(_baca_catatan())
    _catat({"op": op, "tahap": "akan", "waktu": _kini(), "oleh": oleh, "spreadsheet": lb.sid, "tab": tab,
            "baris": i + 1, "jenis": "ket_sibus", "key": key, "unit": K253_UNIT, "sel": sel,
            "lpm": st.get("lpm"), "pelapor": st.get("pelapor"),
            "warna_lama": [c[1] for c in sebelum[:cK + 1]] if w else None, "state_lama": state["baris"].get(key)})
    lb.kirim(_req(sheet_id, i, [(cK, v["KET"])], [T._rgb(w[1])] * (cK + 1) if w else None))
    _catat({"op": op, "tahap": "tertulis", "waktu": _kini()})
    state["baris"][key] = dict(st, nilai=v, ditulis=_kini())
    L._tulis(L.SIMPAN / NAMA_STATE, state)
    _catat({"op": op, "tahap": "selesai", "waktu": _kini()})


def _k271_kembalikan(lb, sheet_id, c):
    """Mengembalikan KET (dan warna) baris SIBUS; baris dicari dari isinya karena baris bisa bergeser oleh sisipan."""
    rows, j, kol = _kolom(lb.nilai(c["tab"]))
    cL, cP = kol["LPM"], kol["PELAPOR"]
    ada = [i for i in range(j + 1, len(rows))
           if _sel(rows[i], cL) and _sel(rows[i], cL) == c.get("lpm") and _sel(rows[i], cP) == c.get("pelapor")]
    if len(ada) != 1:
        raise T.Tolak("baris ditemukan %d kali di tab %s (seharusnya 1); kembalikan dengan tangan" % (len(ada), c["tab"]))
    i = ada[0]
    if any(_sel(rows[i], col) != L.norm(baru) for col, _, baru in c["sel"]):
        raise T.Tolak("isi tab %s baris %d sudah berubah sejak ditulis; kembalikan dengan tangan" % (c["tab"], i + 1))
    lb.kirim(_req(sheet_id, i, [(col, lama) for col, lama, _ in c["sel"]], c.get("warna_lama")))
    state = _muat_state()
    if c.get("state_lama") is None:
        state["baris"].pop(c["key"], None)
    else:
        state["baris"][c["key"]] = c["state_lama"]
    L._tulis(L.SIMPAN / NAMA_STATE, state)
    L._CACHE["kunci"] = None
    _catat({"op": c["op"], "tahap": "dikembalikan", "waktu": _kini()})
    return "Dikembalikan: tab %s baris %d (KET)." % (c["tab"], i + 1)


def _k253_personel():
    try:
        return [x for x in G("_personel")() if isinstance(x, dict)]
    except Exception:
        return []


def _k253_kata(teks):
    return re.findall(r"[A-Z']+", str(teks or "").upper())


def _k253_panggilan(teks):
    """Tulisan blok 'AIPDA RENGGANO' -> ('RENGGANO',)."""
    k = _k253_kata(teks)
    while k and k[0] in L.PANGKAT:
        k.pop(0)
    return tuple(k)


def _k253_blok(pid, orang, blok):
    """blok = [(tulisan norm, baris teratas, tulisan asli)]. -> (baris teratas, tulisan asli, '') atau (None, None, alasan)."""
    saya = next((x for x in orang if str(x.get("id", "")) == pid), None)
    if saya is None:
        return None, None, "penyidik %s tidak ada di daftar personel" % pid
    sebut = _rapi("%s %s" % (saya.get("pangkat") or "", saya.get("nama") or ""))
    kata = set(_k253_kata(saya.get("nama")))
    cocok = [(b, _k253_panggilan(b[0])) for b in blok]
    cocok = [(b, n) for b, n in cocok if n and set(n) <= kata]
    nama = {n for b, n in cocok}
    if not cocok:
        return None, None, "penyidik %s belum punya blok di tab" % sebut
    if len(nama) > 1:
        return None, None, "penyidik %s cocok dengan lebih dari satu nama blok (%s)" % (
            sebut, ", ".join(sorted(" ".join(n) for n in nama)))
    n = next(iter(nama))
    lain = [x for x in orang if str(x.get("id", "")) != pid and str(x.get("unit") or "") == K253_UNIT
            and set(n) <= set(_k253_kata(x.get("nama")))]
    if lain:
        return None, None, "nama blok %s cocok dengan lebih dari satu personel" % " ".join(n)
    b = min((b for b, _ in cocok), key=lambda b: b[1])
    return b[1], b[2], ""


def _k253_isi(P):
    """-> (nilai per kolom, '', keterangan) atau (None, alasan, None)."""
    tl = _tgl(_ambil(P, "tanggal", "lp"))
    if not tl:
        return None, "tanggal laporan kosong atau tidak dikenali", None
    k = P.get("kelola")
    riw = [x for x in ((k.get("riwayat") if isinstance(k, dict) else None) or []) if isinstance(x, dict)]
    td = _tgl(next((str(x.get("waktu")) for x in riw if x.get("waktu")), "")[:10])
    if not td:
        return None, "tanggal input ke PILUN tidak tercatat di riwayat", None
    lpm = _jenis(P) == "LPM"
    no = _rapi(_ambil(P, "nomor", "lp"))
    if lpm and not no:
        return None, "nomor LPM kosong", None
    pelapor = _rapi(_ambil(P, "pelapor", "pelapor_nama") or _ambil(P, "pelapor", "pengadu"))
    if not pelapor:
        return None, "nama pelapor kosong", None
    pid = _ambil(P, "tim", "pembantu1")
    if not pid:
        return None, "penyidik pembantu belum ditunjuk", None
    ts = ""
    for x in riw:
        m = re.match(r"tunjuk penanggung jawab berkas (.*?) -> ([^;]*)", str(x.get("aksi", "")))
        if m and m.group(2).strip() == pid:
            ts = _tgl(str(x.get("waktu", ""))[:10]) or ts
    if not ts:
        return None, "tanggal penunjukan penyidik pembantu tidak tercatat di riwayat", None
    hr, bl, th = (int(x) for x in tl.split("/"))
    kepala = "LPM/{}/{}/{}/SPKT.SATRESKRIM/RES MLG.".format(no, K238_ROM[bl - 1], th) if lpm else "SURAT PENGADUAN"
    angka = re.search(r"0*(\d+)", no) if lpm else None
    v = {"LPM": "%s\ntanggal %s\n(Diterima %s)\n(Disposisi %s)" % (kepala, tl, td, ts),
         "KASUS": _rapi(_ambil(P, "perkara", "jenis_pidana")),
         "PELAPOR": pelapor,
         "TERLAPOR": _rapi(_ambil(P, "terlapor", "terlapor_nama")),
         "PENYIDIK": "", "KET": KET_STATUS.get(str(_ambil(P, "kelola", "status") or "").strip().lower(), ""), "TINDAK": "LIDIK"}   # Langkah K271
    return v, "", {"urut": (th, bl, hr), "no": angka.group(1) if angka else "", "tahun": str(th), "pid": pid}


def _k253_kembar(rows, data, cL, cP, v, ket):
    """Baris tab (indeks) yang pelapornya sama dan nomor LPM-nya sama (pengaduan: tahun sama), apa pun bentuk tulisannya."""
    pel = L.norm(v["PELAPOR"])
    for i in data:
        if _sel(rows[i], cP) != pel:
            continue
        b = rows[i][cL]
        if ket["no"]:
            m = re.match(r"(?:LPM)?\W*0*(\d+)", b)
            if m and m.group(1) == ket["no"]:
                return i
        elif "PENGADUAN" in b and ket["tahun"] in b:
            return i
    return None


def _k253_rencana(perkara, nilai, state):
    """Rencana sisip untuk tab UNIT SIBUS. Tidak menulis apa pun."""
    unit = K253_UNIT
    rows, j, kol = _kolom(nilai)
    cL, cP, cY = kol["LPM"], kol["PELAPOR"], kol["PENYIDIK"]
    ct = [c for c, t in enumerate(rows[j]) if t.startswith("TINDAK")]
    if len(ct) != 1:
        raise T.Tolak("kolom TINDAK LAJUT tidak ditemukan tepat satu kali di baris judul")
    data = [i for i in range(j + 1, len(rows)) if _sel(rows[i], cL)]
    if not data:
        raise T.Tolak("tab belum berisi baris data")
    blok = []
    for i in data:
        t = _sel(rows[i], cY)
        if not blok or blok[-1][0] != t:
            blok.append((t, i, _rapi(_sel(nilai[i], cY))))
    r = {"unit": unit, "tab": _tab(unit), "kol": kol, "kol_tindak": ct[0], "tambah": [], "ubah": [],
         "bentrok": [], "lewat": [], "sama": 0}
    orang = _k253_personel()
    calon, dipakai = [], set()
    for key, u, P in sorted(perkara, key=lambda x: x[0]):
        if _jenis(P) not in JENIS:
            continue
        st = state["baris"].get(key)
        if u != unit:
            if st and st.get("unit") == unit:
                r["bentrok"].append({"key": key, "alasan": "unit perkara di PILUN berubah menjadi %s" % (u or "kosong")})
            continue
        v, alasan, ket = _k253_isi(P)
        if v is None:
            r["lewat"].append({"key": key, "alasan": alasan})
            continue
        atas, tulisan, alasan = _k253_blok(ket["pid"], orang, blok)
        if atas is not None:
            v["PENYIDIK"] = tulisan
        if st is not None:
            if st.get("unit") != unit:
                r["bentrok"].append({"key": key, "alasan": "dulu ditulis ke %s" % st.get("unit")})
                continue
            ada = [i for i in data if rows[i][cL] == st.get("lpm") and _sel(rows[i], cP) == st.get("pelapor")]
            lama = st.get("nilai") or {}
            if len(ada) != 1:
                r["bentrok"].append({"key": key, "alasan": "baris tulisan PILUN ditemukan %d kali di tab (seharusnya 1)" % len(ada)})
            elif atas is not None and all(v[k] == (lama.get(k) or "") for k in v):
                r["sama"] += 1
            elif atas is not None and v["KET"] and all(v[k] == (lama.get(k) or "") for k in v if k != "KET"):   # Langkah K271: hanya KET yang berubah
                if _sel(rows[ada[0]], kol["KET"]) != L.norm(lama.get("KET") or ""):
                    r["bentrok"].append({"key": key, "alasan": "baris %d: kolom KET sudah diubah di spreadsheet; periksa dengan tangan" % (ada[0] + 1)})
                else:
                    r["ubah"].append({"key": key, "baris": ada[0] + 1, "nilai": v, "lama": {"KET": lama.get("KET") or ""}})
            else:
                r["lewat"].append({"key": key, "alasan": "isi perkara berubah sejak ditulis (baris %d); baris UNIT SIBUS tidak diperbarui otomatis, ubah di spreadsheet" % (ada[0] + 1)})
            continue
        if atas is None:
            r["lewat"].append({"key": key, "alasan": alasan})
            continue
        kembar = _k253_kembar(rows, data, cL, cP, v, ket)
        kunci = (L.norm(v["LPM"]), L.norm(v["PELAPOR"]))
        if kembar is not None:
            r["bentrok"].append({"key": key, "alasan": "sudah ada di spreadsheet baris %d (nomor dan pelapor sama)" % (kembar + 1)})
        elif kunci in dipakai:
            r["lewat"].append({"key": key, "alasan": "tulisan LPM dan pelapornya sama dengan perkara lain"})
        else:
            dipakai.add(kunci)
            calon.append((atas, ket["urut"], key, v))
    # Urutan tulis: blok paling bawah dulu (agar sisipan tidak menggeser sasaran berikutnya); dalam satu blok yang lama dulu,
    # sehingga perkara terbaru berakhir di baris teratas. "baris" = letak akhir setelah semua sisipan.
    calon.sort(key=lambda x: (-x[0], x[1], x[2]))
    for n, (atas, _, key, v) in enumerate(calon):
        r["tambah"].append({"key": key, "baris": atas + (len(calon) - 1 - n) + 1, "sisip": atas, "nilai": v})
    r["sidik"] = hashlib.sha1(json.dumps([r["tab"], r["tambah"], r["ubah"]], sort_keys=True,
                                         ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
    return r


def _k253_baris(sheet_id, i):
    return {"range": {"sheetId": sheet_id, "dimension": "ROWS", "startIndex": i, "endIndex": i + 1}}


def _k253_terapkan(sidik, oleh, lembar=None, perkara=None):
    unit, tab = K253_UNIT, _tab(K253_UNIT)
    with _KUNCI:
        lb = lembar or T.BUAT_LEMBAR()
        sheet_id = T._sasaran(lb, tab)
        state = _muat_state()
        if perkara is None:
            perkara = _perkara()[0]
        r = _k253_rencana(perkara, lb.nilai(tab), state)
        if r["sidik"] != sidik:
            raise T.Tolak("isi spreadsheet atau perkara berubah sejak ringkasan dibuat; periksa ulang ringkasannya")
        if not r["tambah"] and not r["ubah"]:   # Langkah K271
            raise T.Tolak("tidak ada yang perlu ditulis")
        kol, cY = r["kol"], r["kol"]["PENYIDIK"]
        for x in r["ubah"]:   # Langkah K271: KET lebih dulu, sebelum sisipan menggeser baris
            _k271_tulis_ket(lb, sheet_id, tab, kol, x, state, oleh)
        for x in r["tambah"]:
            i, v = x["sisip"], x["nilai"]
            if L.norm(lb.baris(tab, i + 1, cY + 1)[cY][0]) != L.norm(v["PENYIDIK"]):
                raise T.Tolak("tab %s berubah saat penulisan (baris %d bukan lagi blok %s); periksa ulang ringkasannya"
                              % (tab, i + 1, v["PENYIDIK"]))
            sel = [[kol[k], "", v[k]] for k in KOLOM if v[k]] + [[r["kol_tindak"], "", v["TINDAK"]]]
            op = time.strftime("%Y%m%d-%H%M%S-") + hashlib.sha1(x["key"].encode("utf-8")).hexdigest()[:8] + "-%d" % len(_baca_catatan())
            _catat({"op": op, "tahap": "akan", "waktu": _kini(), "oleh": oleh, "spreadsheet": lb.sid, "tab": tab,
                    "baris": i + 1, "jenis": "sisip", "key": x["key"], "unit": unit, "sel": sel,
                    "warna_lama": None, "state_lama": None})
            lb.kirim([{"insertDimension": dict(_k253_baris(sheet_id, i), inheritFromBefore=False)}]
                     + _req(sheet_id, i, [(c, b) for c, _, b in sel]))
            _catat({"op": op, "tahap": "tertulis", "waktu": _kini()})
            state["baris"][x["key"]] = {"unit": unit, "tab": tab, "lpm": L.norm(v["LPM"]), "pelapor": L.norm(v["PELAPOR"]),
                                        "nilai": v, "ditulis": _kini()}
            L._tulis(L.SIMPAN / NAMA_STATE, state)
            _catat({"op": op, "tahap": "selesai", "waktu": _kini()})
        L._CACHE["kunci"] = None
    return "Berhasil: tab %s, %d baris disisipkan dan %d KET diperbarui." % (tab, len(r["tambah"]), len(r["ubah"]))   # Langkah K271


def _k253_kembalikan(lb, sheet_id, c):
    """Menghapus baris sisipan; hanya bila ditemukan tepat satu kali dan tidak ada sel lain yang terisi."""
    nilai = lb.nilai(c["tab"])
    kolom = {col for col, _, _ in c["sel"]}
    ada = [i for i, row in enumerate(nilai) if all(L.norm(_sel(row, col)) == L.norm(baru) for col, _, baru in c["sel"])]
    if len(ada) != 1:
        raise T.Tolak("baris sisipan ditemukan %d kali di tab %s (seharusnya 1); hapus dengan tangan" % (len(ada), c["tab"]))
    i = ada[0]
    if {k for k, x in enumerate(nilai[i]) if L.norm(x)} != kolom:
        raise T.Tolak("tab %s baris %d sudah diisi sel lain sejak ditulis; hapus dengan tangan" % (c["tab"], i + 1))
    lb.kirim([{"deleteDimension": _k253_baris(sheet_id, i)}])
    state = _muat_state()
    if c.get("state_lama") is None:
        state["baris"].pop(c["key"], None)
    else:
        state["baris"][c["key"]] = c["state_lama"]
    L._tulis(L.SIMPAN / NAMA_STATE, state)
    L._CACHE["kunci"] = None
    _catat({"op": c["op"], "tahap": "dikembalikan", "waktu": _kini()})
    return "Dikembalikan: tab %s baris %d (baris sisipan dihapus)." % (c["tab"], i + 1)


def _k253_uji(catat, tolak, tmp):
    global G

    class Lb(_Palsu):
        def kirim(self, req):
            sisa = []
            for q in req:
                if "insertDimension" in q:
                    self.rows.insert(q["insertDimension"]["range"]["startIndex"], [])
                elif "deleteDimension" in q:
                    del self.rows[q["deleteDimension"]["range"]["startIndex"]]
                else:
                    sisa.append(q)
            if sisa:
                _Palsu.kirim(self, sisa)
            else:
                self.kiriman += 1

    TAB, U = "UNIT SIBUS", K253_UNIT
    ROWS = [["UNIT VI"], [],
            ["NO", "LPM", "KASUS", "PELAPOR", "TERLAPOR", "TINDAK LAJUT", "", "", "", "", "HAMBATAN", "PENYIDIK", "KET"],
            ["", "", "", "", "", "LIDIK", "SIDIK", "HAP I", "HAP II", "RJ"],
            ["", "SURAT PENGADUAN\ntanggal 06/10/2026\n(Diterima 19/10/2026)\n(Disposisi 19/10/2026)", "Pemalsuan surat",
             "SAMSUDIN", "X", "LIDIK", "", "", "", "", "", "AIPDA RENGGANO"],
            ["1", "LPM/910/SATRESKRIM/XII/2024/SPKT/POLRES MALANG", "Penipuan", "NADIA", "X", "LIDIK", "", "", "", "", "",
             "BRIPKA RENGGANO"],
            ["", "976\ntanggal 12/11/2026\n(Diterima 19/11/2026)\n(Disposisi 19/11/2026)", "Penggelapan", "ALDO PUTRA", "X",
             "LIDIK", "", "", "", "", "", "BRIPKA YUDHA", "", "e01d"],
            ["", "LPM/5/I/2025/SPKT", "ITE", "SITI", "X", "LIDIK", "", "", "", "", "", "BRIGADIR REXCY"]]
    ORG = [{"id": "R1", "pangkat": "BRIPKA", "nama": "RENGGANO HARDIAN P.", "unit": U},
           {"id": "Y1", "pangkat": "BRIPKA", "nama": "YUDHA HENDRA PERMANA, S.H.", "unit": U},
           {"id": "X1", "pangkat": "BRIGPOL", "nama": "REXCY RIEGASVIANDERA, S.H.", "unit": U},
           {"id": "T1", "pangkat": "BRIPTU", "nama": "TITO RACHMAD", "unit": U}]

    def p(jenis, no, tgl, pelapor, pid, tunjuk="2026-11-25 10:00"):
        P = _p(jenis, no, tgl, pelapor, pembantu=pid, unit=U)
        if pid and tunjuk:
            P["kelola"]["riwayat"].append({"waktu": tunjuk, "aksi": "tunjuk penanggung jawab berkas (belum ada) -> %s; penyidik K5" % pid})
        return P

    g_lama = G
    try:
        G = lambda n: {"_personel": lambda: ORG}[n]
        L.SIMPAN = tmp / "k253_a"
        lb = Lb(TAB, ROWS)
        k1 = "2026/LPM_987_2026"
        pk = [(k1, U, p("LPM", "987", "2026-11-20", "Budi Contoh", "R1"))]
        teks = "LPM/987/XI/2026/SPKT.SATRESKRIM/RES MLG.\ntanggal 20/11/2026\n(Diterima 24/11/2026)\n(Disposisi 25/11/2026)"
        r = rencana(U, pk, lb.nilai(TAB), _muat_state())
        x = r["tambah"][0] if len(r["tambah"]) == 1 else {"nilai": {}}
        catat("SIBUS: pola tulisan empat baris; sasaran = baris teratas blok terbaru penyidik (pangkat di PILUN boleh berbeda)",
              x.get("sisip") == 4 and x.get("baris") == 5 and x["nilai"].get("LPM") == teks
              and x["nilai"].get("PENYIDIK") == "AIPDA RENGGANO" and x["nilai"].get("TINDAK") == "LIDIK")
        terapkan(U, r["sidik"], "uji", lb, pk)
        ct = _baca_catatan()[-3:]
        catat("SIBUS: baris disisipkan, baris lama bergeser turun, NO dan KET kosong, simpanan dan catatan terisi",
              len(lb.rows) == 9 and lb.rows[4][1] == teks and lb.rows[4][3] == "Budi Contoh" and lb.rows[4][5] == "LIDIK"
              and lb.rows[4][11] == "AIPDA RENGGANO" and _sel(lb.rows[4], 0) == "" and _sel(lb.rows[4], 12) == ""
              and lb.rows[5][3] == "SAMSUDIN" and k1 in _muat_state()["baris"]
              and [c.get("tahap") for c in ct] == ["akan", "tertulis", "selesai"] and ct[0].get("jenis") == "sisip")
        r = rencana(U, pk, lb.nilai(TAB), _muat_state())
        catat("SIBUS: sinkron ulang tanpa perubahan tidak menulis apa pun",
              r["sama"] == 1 and not r["tambah"] and tolak(lambda: terapkan(U, r["sidik"], "uji", lb, pk)))
        kembalikan(lb)
        catat("SIBUS: kembalikan menghapus baris sisipan dan simpanannya",
              len(lb.rows) == 8 and lb.rows[4][3] == "SAMSUDIN" and k1 not in _muat_state()["baris"])
        L.SIMPAN = tmp / "k253_b"
        lb = Lb(TAB, ROWS)
        banyak = [("2026/LPM_100_2026", U, p("LPM", "100", "2026-11-10", "Ani Contoh", "Y1")),
                  ("2026/LPM_101_2026", U, p("LPM", "101", "2026-11-12", "Beni Contoh", "Y1")),
                  ("2026/Pengaduan_Cici", U, p("SPM", "", "2026-11-15", "Cici Contoh", "X1")),
                  ("2026/LPM_102_2026", U, p("LPM", "102", "2026-11-15", "Dedi Contoh", "")),
                  ("2026/LPM_103_2026", U, p("LPM", "103", "2026-11-15", "Edi Contoh", "T1")),
                  ("2026/LPM_976_2026", U, p("LPM", "976", "2026-11-12", "Aldo Putra", "Y1")),
                  ("2026/LPM_104_2026", U, p("LPM", "104", "2026-11-15", "Feri Contoh", "R1", tunjuk="")),
                  ("2026/Pengaduan_Samsudin", U, p("SPM", "", "2026-10-06", "Samsudin", "R1"))]
        r = rencana(U, banyak, lb.nilai(TAB), _muat_state())
        ok = len(r["tambah"]) == 3 and [x["baris"] for x in r["tambah"]] == [10, 8, 7] and len(r["lewat"]) == 3 and len(r["bentrok"]) == 2
        if ok:
            terapkan(U, r["sidik"], "uji", lb, banyak)
        catat("SIBUS: beberapa sisipan sekaligus (terbaru di atas, kolom N ikut bergeser); tanpa penyidik, tanpa blok, tanpa tanggal tunjuk dilewati; kembaran tulisan lain ditolak",
              ok and len(lb.rows) == 11 and lb.rows[6][3] == "Beni Contoh" and lb.rows[7][3] == "Ani Contoh"
              and lb.rows[8][3] == "ALDO PUTRA" and lb.rows[8][13] == "e01d" and lb.rows[9][11] == "BRIGADIR REXCY"
              and lb.rows[9][1] == "SURAT PENGADUAN\ntanggal 15/11/2026\n(Diterima 24/11/2026)\n(Disposisi 25/11/2026)"
              and lb.rows[10][3] == "SITI")
        if ok:
            lb.rows[6].append("catatan tangan")
        catat("SIBUS: baris sisipan yang sudah diisi sel lain tidak dihapus oleh kembalikan",
              ok and tolak(lambda: kembalikan(lb)) and len(lb.rows) == 11)
    finally:
        G = g_lama


# ---------- simpanan dan catatan ----------

def _muat_state():
    f = L.SIMPAN / NAMA_STATE
    if not f.exists():
        return {"versi": 1, "baris": {}}
    d = json.loads(f.read_text(encoding="utf-8"))
    if not isinstance(d, dict) or not isinstance(d.get("baris"), dict):
        raise T.Tolak("berkas %s tidak seperti perkiraan dan tidak diubah" % NAMA_STATE)
    return d


def _catat(d):
    CATATAN.parent.mkdir(parents=True, exist_ok=True)
    with open(CATATAN, "a", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")


def _baca_catatan():
    if not CATATAN.exists():
        return []
    return [json.loads(x) for x in CATATAN.read_text(encoding="utf-8").splitlines() if x.strip()]


def _perkara():
    """-> ([(kunci, unit, isi perkara)] untuk LPM/Pengaduan, jumlah berkas yang tidak terbaca)."""
    akar = Path(G("CFG")["perkara_dir"])
    out, rusak = [], 0
    for f in sorted(akar.rglob("perkara.json")):
        try:
            P = json.loads(f.read_text(encoding="utf-8-sig"))
        except Exception:
            rusak += 1
            continue
        if not isinstance(P, dict):
            rusak += 1
            continue
        if _jenis(P) in JENIS and _k265_nyala(P):   # Langkah K265: toggle mati tidak ikut Sinkron
            out.append((f.parent.relative_to(akar).as_posix(), _ambil(P, "kelola", "unit"), P))
    return out, rusak


# ---------- menulis ----------

def _grid(lb, tab):
    if hasattr(lb, "grid"):
        return lb.grid(tab)
    m = lb.s.get(spreadsheetId=lb.sid, fields="sheets.properties(title,gridProperties.rowCount)").execute()
    return next(x["properties"]["gridProperties"]["rowCount"] for x in m["sheets"] if x["properties"]["title"] == tab)


def _req(sheet_id, i, sel, latar=None):
    """sel = [(kolom, teks)]. latar = daftar warna untuk kolom A dan seterusnya, atau None."""
    def rg(a, z):
        return {"sheetId": sheet_id, "startRowIndex": i, "endRowIndex": i + 1, "startColumnIndex": a, "endColumnIndex": z}

    req = [{"updateCells": {"range": rg(c, c + 1), "fields": "userEnteredValue",
                            "rows": [{"values": [({"userEnteredValue": {"stringValue": t}} if t else {})]}]}}
           for c, t in sel]
    if latar is not None:
        v = [({"userEnteredFormat": {"backgroundColor": w, "backgroundColorStyle": {"rgbColor": w}}} if w else {})
             for w in latar]
        req.append({"updateCells": {"range": rg(0, len(latar)), "rows": [{"values": v}], "fields": T.F_WARNA}})
    return req


def terapkan(unit, sidik, oleh, lembar=None, perkara=None):
    """Menulis rencana satu unit ke spreadsheet. Batal bila rencana berubah sejak ringkasan (sidik berbeda)."""
    if unit not in AKTIF:
        raise T.Tolak("unit ini belum diaktifkan untuk sinkron")
    if unit == K253_UNIT:
        return _k253_terapkan(sidik, oleh, lembar, perkara)
    tab = _tab(unit)
    with _KUNCI:
        lb = lembar or T.BUAT_LEMBAR()
        sheet_id = T._sasaran(lb, tab)
        state = _muat_state()
        if perkara is None:
            perkara = _perkara()[0]
        r = rencana(unit, perkara, lb.nilai(tab), state)
        if r["sidik"] != sidik:
            raise T.Tolak("isi spreadsheet atau perkara berubah sejak ringkasan dibuat; periksa ulang ringkasannya")
        kerja = [("tambah", x) for x in r["tambah"]] + [("ubah", x) for x in r["ubah"]]
        if not kerja:
            raise T.Tolak("tidak ada yang perlu ditulis")
        if r["tambah"] and max(x["baris"] for x in r["tambah"]) > _grid(lb, tab):
            raise T.Tolak("lembar tidak punya cukup baris kosong; tambahkan baris di spreadsheet dulu")
        kol, w = r["kol"], T.WARNA.get(unit)
        cK = kol["KET"]
        for jenis, x in kerja:
            i, v = x["baris"] - 1, x["nilai"]
            lama = x.get("lama") or {k: "" for k in KOLOM}
            sel = [[kol[k], lama[k], v[k]] for k in KOLOM if lama[k] != v[k]]
            beri = bool(w) and bool(v["KET"]) and lama["KET"] != v["KET"]
            warna_lama = [c[1] for c in lb.baris(tab, i + 1, cK + 1)] if beri else None
            op = time.strftime("%Y%m%d-%H%M%S-") + hashlib.sha1(x["key"].encode("utf-8")).hexdigest()[:8] + "-%d" % len(_baca_catatan())
            _catat({"op": op, "tahap": "akan", "waktu": _kini(), "oleh": oleh, "spreadsheet": lb.sid, "tab": tab,
                    "baris": i + 1, "jenis": jenis, "key": x["key"], "unit": unit, "sel": sel,
                    "warna_lama": warna_lama, "state_lama": state["baris"].get(x["key"])})
            lb.kirim(_req(sheet_id, i, [(c, b) for c, _, b in sel], [T._rgb(w[1])] * (cK + 1) if beri else None))
            _catat({"op": op, "tahap": "tertulis", "waktu": _kini()})
            state["baris"][x["key"]] = {"unit": unit, "tab": tab, "lpm": L.norm(v["LPM"]), "pelapor": L.norm(v["PELAPOR"]),
                                        "nilai": v, "ditulis": _kini()}
            L._tulis(L.SIMPAN / NAMA_STATE, state)
            _catat({"op": op, "tahap": "selesai", "waktu": _kini()})
        L._CACHE["kunci"] = None
    return "Berhasil: tab %s, %d baris ditambah dan %d baris diperbarui." % (tab, len(r["tambah"]), len(r["ubah"]))


def kembalikan(lembar=None):
    """Membatalkan penulisan sinkron terakhir yang belum dikembalikan."""
    ops = _baca_catatan()
    balik = {c.get("op") for c in ops if c.get("tahap") == "dikembalikan"}
    tertulis = {c.get("op") for c in ops if c.get("tahap") in ("tertulis", "selesai")}
    c = next((x for x in reversed(ops)
              if x.get("tahap") == "akan" and x.get("op") in tertulis and x.get("op") not in balik), None)
    if c is None:
        raise T.Tolak("tidak ada penulisan sinkron yang bisa dikembalikan")
    with _KUNCI:
        lb = lembar or T.BUAT_LEMBAR()
        if lb.sid != c["spreadsheet"]:
            raise T.Tolak("spreadsheet sasaran sekarang berbeda dari saat penulisan")
        sheet_id = T._sasaran(lb, c["tab"])
        if c.get("jenis") == "sisip":
            return _k253_kembalikan(lb, sheet_id, c)
        if c.get("jenis") == "ket_sibus":   # Langkah K271
            return _k271_kembalikan(lb, sheet_id, c)
        nilai, i = lb.nilai(c["tab"]), c["baris"] - 1
        row = nilai[i] if i < len(nilai) else []
        if any(L.norm(_sel(row, col)) != L.norm(baru) for col, _, baru in c["sel"]):
            raise T.Tolak("isi tab %s baris %s sudah berubah sejak ditulis; kembalikan dengan tangan" % (c["tab"], c["baris"]))
        lb.kirim(_req(sheet_id, i, [(col, lama) for col, lama, _ in c["sel"]], c.get("warna_lama")))
        state = _muat_state()
        if c.get("state_lama") is None:
            state["baris"].pop(c["key"], None)
        else:
            state["baris"][c["key"]] = c["state_lama"]
        L._tulis(L.SIMPAN / NAMA_STATE, state)
        L._CACHE["kunci"] = None
        _catat({"op": c["op"], "tahap": "dikembalikan", "waktu": _kini()})
    return "Dikembalikan: tab %s baris %s (%s)." % (c["tab"], c["baris"], c["jenis"])


# ---------- halaman ----------

HALAMAN = """{% extends "kerangka.html" %}
{% block judul %}PILUN &mdash; Sinkron Spreadsheet{% endblock %}
{% block isi %}
{# Langkah K235: halaman Sinkron Spreadsheet. Gayanya ada di sini (.k235-*); static/pilun.css tidak disentuh. #}
<style>
.k235{max-width:1100px;font-size:14px;color:#1b2433}
.k235 h1{font-size:20px;margin:0;color:#12305c}
.k235-sub{color:#5b6678;margin:4px 0 16px;font-size:13px}
.k235-kartu{background:#fff;border:1px solid #dfe4ec;border-top:3px solid #c9a227;border-radius:10px;padding:16px 18px;margin-bottom:16px;overflow-x:auto}
.k235-kartu h2{font-size:15px;margin:0 0 10px;color:#12305c}
.k235 table{width:100%;border-collapse:collapse}
.k235 th{text-align:left;font-size:12px;text-transform:uppercase;color:#5b6678;padding:7px 9px;border-bottom:2px solid #dfe4ec}
.k235 td{padding:8px 9px;border-bottom:1px solid #dfe4ec;vertical-align:top}
.k235-sel{white-space:pre-line;font-family:Consolas,monospace;font-size:13px;background:#f7f9fc;border:1px solid #dfe4ec;border-radius:6px;padding:5px 8px}
.k235-lc{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;font-weight:600;background:#eef1f6;color:#5b6678}
.k235-asli{background:#fdf3d3;color:#7a5b00;border:1px solid #c9a227}
.k235-ok{background:#e3f3e8;color:#1d6b3a}
.k235-kc{color:#5b6678;font-size:13px;margin-top:10px;line-height:1.5}
.k235-pesan{background:#e3f3e8;border-left:4px solid #1d6b3a;padding:9px 12px;margin-bottom:12px;border-radius:4px}
.k235-salah{background:#fde8e6;border-left:4px solid #b3261e;padding:9px 12px;margin-bottom:12px;border-radius:4px}
.k235-utama{font:inherit;margin-top:12px;padding:9px 18px;border-radius:7px;cursor:pointer;background:#12305c;color:#fff;border:1px solid #12305c;box-shadow:inset 0 -3px 0 #c9a227;transition:background .15s}
.k235-utama:hover{background:#1c4a8a}
.k235-utama:focus-visible{outline:3px solid #c9a227;outline-offset:2px}
@media (prefers-reduced-motion:reduce){.k235-utama{transition:none}}
</style>
<div class="k235">
<h1>Sinkron Spreadsheet</h1>
<div class="k235-sub">Menulis perkara LPM dan Pengaduan dari PILUN ke spreadsheet unit &middot; hanya untuk pengelola</div>
{% if pesan %}<div class="k235-pesan">{{ pesan }}</div>{% endif %}
{% if salah %}<div class="k235-salah">{{ salah }}</div>{% endif %}
<div class="k235-kartu">
  <h2>Sasaran</h2>
  {% if d.salah %}<div class="k235-salah">{{ d.salah }}</div>{% else %}
  <div>Spreadsheet: <b>{{ d.judul }}</b> <span class="k235-lc {{ 'k235-asli' if d.asli else '' }}">{{ 'SPREADSHEET ASLI' if d.asli else 'salinan uji' }}</span> &middot; dibaca {{ d.waktu }} &middot; <a href="{{ alamat }}">Periksa ulang</a></div>
  {% endif %}
  <div class="k235-kc">Membuka halaman ini tidak menulis apa pun. Penulisan hanya terjadi saat tombol Tulis ditekan.{% if d.rusak %} Ada {{ d.rusak }} berkas perkara yang tidak terbaca dan dilewati.{% endif %}</div>
</div>
{% if not d.salah %}
<div class="k235-kartu">
  <h2>Ringkasan per unit</h2>
  <table>
    <thead><tr><th>Tab</th><th>Ditambah</th><th>Diperbarui</th><th>Bentrok (dilewati)</th><th>Tidak bisa ditulis</th><th>Sudah sama</th><th>Keadaan</th></tr></thead>
    <tbody>
    {% for u in d.unit %}
      {% if not u.aktif %}<tr><td>{{ u.tab }}</td><td>-</td><td>-</td><td>-</td><td>-</td><td>-</td><td><span class="k235-lc">belum diaktifkan</span></td></tr>
      {% elif u.galat %}<tr><td><b>{{ u.tab }}</b></td><td>-</td><td>-</td><td>-</td><td>-</td><td>-</td><td>{{ u.galat }}</td></tr>
      {% else %}<tr><td><b>{{ u.tab }}</b></td><td>{{ u.tambah|length }}</td><td>{{ u.ubah|length }}</td><td>{{ u.bentrok|length }}</td><td>{{ u.lewat|length }}</td><td>{{ u.sama }}</td><td><span class="k235-lc {{ 'k235-ok' if u.daftar else '' }}">{{ 'siap ditulis' if u.daftar else 'tidak ada yang perlu ditulis' }}</span></td></tr>
      {% endif %}
    {% endfor %}
    </tbody>
  </table>
</div>
{% for u in d.unit %}{% if u.aktif and not u.galat and (u.daftar or u.bentrok or u.lewat) %}
<div class="k235-kartu">
  <h2>{{ u.tab }}</h2>
  {% if u.daftar %}
  <table>
    <thead><tr><th>Baris</th><th>Tindakan</th><th>LPM</th><th>Kasus</th><th>Pelapor</th><th>Terlapor</th><th>Penyidik</th><th>KET</th></tr></thead>
    <tbody>
    {% for x in u.daftar %}<tr><td><b>{{ x.baris }}</b></td><td>{{ x.jenis }}</td><td><div class="k235-sel">{{ x.nilai.LPM }}</div></td><td>{{ x.nilai.KASUS or '-' }}</td><td>{{ x.nilai.PELAPOR }}</td><td>{{ x.nilai.TERLAPOR or '-' }}</td><td>{{ x.nilai.PENYIDIK or '-' }}</td><td>{{ x.nilai.KET or '-' }}</td></tr>
    {% endfor %}
    </tbody>
  </table>
  <div class="k235-kc">Tanda - berarti sel dikosongkan. {% if u.unit == 'Unit 5' %}Baris baru disisipkan di atas blok penyidiknya; baris di bawahnya bergeser turun. TINDAK LAJUT diisi LIDIK; NO dan HAMBATAN kosong; KET kosong kecuali perkara sudah selesai (HL/RJ). Baris perbarui hanya mengubah KET.{% else %}Kolom NO, TINDAK LAJUT, dan HAMBATAN tidak diisi.{% endif %} Tab dibaca ulang tepat sebelum menulis; bila berubah, penulisan dibatalkan.</div>
  <form method="post" action="{{ alamat }}tulis">
    <input type="hidden" name="unit" value="{{ u.unit }}"><input type="hidden" name="sidik" value="{{ u.sidik }}">
    <button type="submit" class="k235-utama">Tulis {{ u.daftar|length }} baris ke {{ u.tab }}</button>
  </form>
  {% endif %}
  {% if u.bentrok %}<div class="k235-kc"><b>Bentrok, tidak ditulis:</b>{% for x in u.bentrok %}<br>{{ x.key }}: {{ x.alasan }}{% endfor %}</div>{% endif %}
  {% if u.lewat %}<div class="k235-kc"><b>Tidak bisa ditulis:</b>{% for x in u.lewat %}<br>{{ x.key }}: {{ x.alasan }}{% endfor %}</div>{% endif %}
</div>
{% endif %}{% endfor %}
{% endif %}
</div>
{% endblock %}"""


def _gerbang():
    """None bila pemakai adalah pengelola; selain itu jawaban penolakan."""
    s = G("_saya")()
    if not s.get("ok"):
        return redirect("/login")
    p = s.get("peran") or []
    if isinstance(p, str):
        p = [p]
    if "pengelola" not in {str(v).strip().lower() for v in p}:
        return redirect("/?" + urlencode({"salah": "Ditolak: halaman Sinkron Spreadsheet hanya untuk pengelola."}))
    if request.method == "POST":
        o = request.headers.get("Origin")
        if o and urlparse(o).netloc != request.host:
            abort(403)
    return None


def _ke(**k):
    k = {a: b for a, b in k.items() if b}
    return redirect(ALAMAT + ("?" + urlencode(k) if k else ""))


def _hias(r):
    r = dict(r, aktif=True, galat="")
    r["daftar"] = [dict(x, jenis="tambah") for x in r["tambah"]] + [dict(x, jenis="perbarui") for x in r["ubah"]]
    return r


def _data():
    d = {"judul": "", "asli": False, "salah": "", "unit": [], "rusak": 0, "waktu": time.strftime("%d-%m-%Y %H.%M")}
    try:
        lb = T.BUAT_LEMBAR()
        d["asli"] = bool(getattr(lb, "asli", False))
        d["judul"] = lb.info()[0]
        state = _muat_state()
        perkara, d["rusak"] = _perkara()
    except T.Tolak as e:
        d["salah"] = "Tidak bisa dibaca: %s." % e
        return d
    except Exception as e:
        print("PILUN_SINKRON galat:", type(e).__name__, e)
        d["salah"] = "Spreadsheet atau data PILUN tidak bisa dibaca (%s). Rinciannya ada di jendela PILUN." % type(e).__name__
        return d
    for tab, unit in L.UNIT.items():
        if unit not in AKTIF:
            d["unit"].append({"tab": tab, "unit": unit, "aktif": False})
            continue
        try:
            T._sasaran(lb, tab)
            d["unit"].append(_hias(rencana(unit, perkara, lb.nilai(tab), state)))
        except T.Tolak as e:
            d["unit"].append({"tab": tab, "unit": unit, "aktif": True, "galat": "Tidak bisa disusun: %s." % e})
        except Exception as e:
            print("PILUN_SINKRON galat:", type(e).__name__, e)
            d["unit"].append({"tab": tab, "unit": unit, "aktif": True, "galat": "Tidak bisa disusun (%s)." % type(e).__name__})
    return d


def _contoh():
    """Data fiktif untuk memeriksa bahwa halaman tersusun (dipakai pemasang)."""
    v = {"LPM": "987\n20/11/2026\nDiterima tanggal 24/11/2026", "KASUS": "Penipuan", "PELAPOR": "Budi Contoh",
         "TERLAPOR": "Andi Contoh", "PENYIDIK": "", "KET": ""}
    r = {"unit": "Unit 2", "tab": "UNIT II", "kol": {}, "tambah": [{"key": "contoh", "baris": 768, "nilai": v}],
         "ubah": [], "bentrok": [], "lewat": [], "sama": 0, "sidik": "contoh"}
    return {"judul": "CONTOH", "asli": False, "salah": "", "rusak": 0, "waktu": "-",
            "unit": [_hias(r), {"tab": "UNIT I", "unit": "Unit 1", "aktif": False}]}


def _tampil(d, pesan, salah):
    return render_template_string(HALAMAN, d=d, pesan=pesan, salah=salah, alamat=ALAMAT)


def halaman():
    g = _gerbang()
    if g is not None:
        return g
    return _tampil(_data(), request.args.get("pesan", ""), request.args.get("salah", ""))


def tulis():
    g = _gerbang()
    if g is not None:
        return g
    s = G("_saya")()
    try:
        return _ke(pesan=terapkan(request.form.get("unit", ""), request.form.get("sidik", ""), str(s.get("id") or "")))
    except T.Tolak as e:
        return _ke(salah="Tidak ditulis: %s." % e)
    except Exception as e:
        print("PILUN_SINKRON galat:", type(e).__name__, e)
        return _ke(salah="Gagal (%s); sebagian baris mungkin sudah tertulis. Periksa ulang ringkasan dan catatan lokal\\sinkron_sheets.jsonl."
                   % type(e).__name__)


def init_app(app, ambil):
    global G
    G = ambil
    app.add_url_rule(ALAMAT, "sinkron_sheet", halaman)
    app.add_url_rule(ALAMAT + "tulis", "sinkron_sheet_tulis", tulis, methods=["POST"])


# ---------- pemasang ----------

A_UI = '    print("PILUN_LAMA_TULIS gagal dimuat:", _pilun_lama_tulis_err)\n'
B_UI = (A_UI + '\n# Langkah K235 (24 Nov 2026): halaman Sinkron Spreadsheet untuk pengelola (pilun_sinkron.py). Hapus blok ini untuk mematikannya.\n'
        'try:\n'
        '    import pilun_sinkron as _pilun_sinkron\n'
        '    _pilun_sinkron.init_app(app, lambda _n: globals()[_n])\n'
        '    app.config["PILUN_SINKRON"] = True\n'
        'except Exception as _pilun_sinkron_err:\n'
        '    print("PILUN_SINKRON gagal dimuat:", _pilun_sinkron_err)\n')
A_L1 = '    rows, peta = [], {}\n    if ada:\n'
B_L1 = ('    rows, peta = [], {}\n'
        '    _milik = _k235_milik()   # Langkah K235: baris yang ditulis PILUN ke spreadsheet tidak tampil lagi sebagai arsip\n'
        '    if ada:\n')
A_L2 = '            for b in d.get("baris") or []:\n                t = b.get("penyidik_teks") or ""\n'
B_L2 = ('            for b in d.get("baris") or []:\n'
        '                if (unit, b.get("lpm") or "", b.get("pelapor") or "") in _milik:\n'
        '                    continue\n'
        '                t = b.get("penyidik_teks") or ""\n')
A_L3 = 'def baris_daftar(personel=None):\n'
B_L3 = ('def _k235_milik():\n'
        '    """Langkah K235: {(unit, lpm, pelapor)} baris spreadsheet yang ditulis PILUN (pilun_sinkron.py)."""\n'
        '    try:\n'
        '        d = json.loads((SIMPAN / "sinkron_pilun.json").read_text(encoding="utf-8"))\n'
        '        return {(x.get("unit"), x.get("lpm"), x.get("pelapor")) for x in d["baris"].values()}\n'
        '    except Exception:\n'
        '        return set()\n\n\n' + A_L3)


def _ganti(teks, pasangan):
    """-> (teks baru, None) | (teks, 'sudah') | (None, alasan). Tidak menulis apa pun."""
    if TANDA in teks:
        return teks, "sudah"
    for a, _ in pasangan:
        if teks.count(a) != 1:
            return None, "jangkar %r ditemukan %d kali (seharusnya 1)" % (a.strip()[:50], teks.count(a))
    for a, b in pasangan:
        teks = teks.replace(a, b)
    return teks, None


CEK = ('import ui, pilun_lama\n'
       'm = ui._pilun_sinkron\n'
       'assert ui.app.config.get("PILUN_SINKRON")\n'
       'assert isinstance(pilun_lama._k235_milik(), set)\n'
       'with ui.app.test_request_context(m.ALAMAT):\n'
       '    h = m._tampil(m._contoh(), "", "")\n'
       'assert "Sinkron Spreadsheet" in h and (m.ALAMAT + "tulis") in h and "768" in h\n'
       'print("CEK_K235_LOLOS")\n')


def pasang():
    if not uji():
        print("BATAL: uji bawaan tidak lolos. Tidak ada berkas yang diubah.")
        return False
    sasaran = ((AKAR / "ui.py", [(A_UI, B_UI)]), (AKAR / "pilun_lama.py", [(A_L1, B_L1), (A_L2, B_L2), (A_L3, B_L3)]))
    tulis_, masalah = [], []
    for f, pas in sasaran:
        try:
            mentah = f.read_bytes().decode("utf-8")
        except Exception as e:
            masalah.append("%s: tidak terbaca (%s)" % (f.name, e))
            continue
        crlf = "\r\n" in mentah
        baru, ket = _ganti(mentah.replace("\r\n", "\n"), pas)
        if baru is None:
            masalah.append("%s: %s" % (f.name, ket))
        elif ket == "sudah":
            print("%s: sudah terpasang, dilewati." % f.name)
        else:
            try:
                compile(baru.lstrip("\ufeff"), f.name, "exec")
            except Exception as e:
                masalah.append("%s: hasil sambungan tidak sah (%s)" % (f.name, e))
                continue
            tulis_.append((f, (baru.replace("\n", "\r\n") if crlf else baru).encode("utf-8")))
    if masalah:
        print("BATAL, tidak ada berkas yang diubah:")
        for m in masalah:
            print("  -", m)
        return False
    cad = None
    if tulis_:
        cad = AKAR / "cadangan" / ("k235_" + time.strftime("%Y%m%d_%H%M%S"))
        cad.mkdir(parents=True, exist_ok=False)
        for f, _ in tulis_:
            shutil.copy2(f, cad / f.name)
        for f, isi_baru in tulis_:
            f.write_bytes(isi_baru)
        print("Cadangan:", cad)
    h = subprocess.run([sys.executable, "-c", CEK], cwd=str(AKAR), capture_output=True, text=True, timeout=300)
    if h.returncode != 0 or "CEK_K235_LOLOS" not in (h.stdout or ""):
        for f, _ in tulis_:
            shutil.copy2(cad / f.name, f)
        print("Pemeriksaan sesudah pasang TIDAK lolos; berkas dikembalikan seperti semula.")
        print((h.stderr or h.stdout or "")[-1500:])
        return False
    print("Terpasang dan lolos pemeriksaan: %s." % (", ".join(f.name for f, _ in tulis_) or "tidak ada berkas yang perlu diubah"))
    print("Jalankan ulang PILUN, lalu buka", ALAMAT)
    return True


# ---------- uji ----------

class _Palsu:
    """Lembar palsu di memori untuk uji; meniru Lembar di pilun_lama_tulis.py."""
    asli = False
    sid = "uji"

    def __init__(self, tab, rows, n=60):
        self.tab, self.rows, self.n, self.warna, self.kiriman = tab, [list(r) for r in rows], n, {}, 0

    def info(self):
        return "SALINAN UJI palsu", {self.tab: 7}

    def grid(self, tab):
        return self.n

    def nilai(self, tab):
        out = []
        for r in self.rows:
            r = list(r)
            while r and not str(r[-1]).strip():
                r.pop()
            out.append(r)
        while out and not out[-1]:
            out.pop()
        return out

    def baris(self, tab, r, n):
        row = self.rows[r - 1] if r - 1 < len(self.rows) else []
        return [(_sel(row, c), self.warna.get((r - 1, c))) for c in range(n)]

    def kirim(self, req):
        self.kiriman += 1
        for q in req:
            u = q["updateCells"]
            g = u["range"]
            i = g["startRowIndex"]
            while len(self.rows) <= i:
                self.rows.append([])
            row = self.rows[i]
            for k, v in enumerate(u["rows"][0]["values"]):
                c = g["startColumnIndex"] + k
                while len(row) <= c:
                    row.append("")
                if u["fields"] == "userEnteredValue":
                    row[c] = (v.get("userEnteredValue") or {}).get("stringValue", "")
                else:
                    self.warna[(i, c)] = (v.get("userEnteredFormat") or {}).get("backgroundColor")


def _p(jenis, no, tgl, pelapor, status="masuk", pembantu="", waktu="2026-11-24 09:00", unit="Unit 2"):
    return {"pelapor": {"jenis_dasar": jenis, "pelapor_nama": pelapor}, "nomor": {"lp": no}, "tanggal": {"lp": tgl},
            "terlapor": {"terlapor_nama": "Andi Contoh"}, "perkara": {"jenis_pidana": "Penipuan"},
            "tim": {"pembantu1": pembantu}, "kelola": {"unit": unit, "status": status, "riwayat": [{"waktu": waktu}]}}


def uji():
    global CATATAN, K265_TUNGGU
    k272_tunggu, K265_TUNGGU = K265_TUNGGU, ()   # Langkah K265: uji lama memakai perkara tanpa penyidik; K272: dipulihkan di akhir uji
    ROWS = [["DATA CONTOH"], [],
            ["NO", "LPM", "KASUS", "PELAPOR", "TERLAPOR", "TINDAK LAJUT", "", "", "", "HAMBATAN", "PENYIDIK", "KET"],
            ["", "", "", "", "", "LIDIK", "SIDIK", "HAP I", "HAP II"],
            ["1", "900\n01/11/2026\nDiterima tanggal 02/11/2026", "PENIPUAN", "SITI CONTOH", "-", "", "", "", "", "", "BRIPKA CONTOH", ""]]
    TAB, U = "UNIT II", "Unit 2"
    hasil = []

    def catat(nama, ok):
        hasil.append(ok)
        print("  %s  %s" % ("lolos" if ok else "GAGAL", nama))

    def tolak(fn):
        try:
            fn()
        except T.Tolak:
            return True
        return False

    simpan_lama, cat_lama, tmp = L.SIMPAN, CATATAN, Path(tempfile.mkdtemp(prefix="k235_uji_"))
    try:
        L.SIMPAN, CATATAN = tmp / "data_lama", tmp / "catatan.jsonl"
        lb = _Palsu(TAB, ROWS)
        k1 = "2026/LPM_987_2026"
        p1 = [(k1, U, _p("LPM", "987", "2026-11-20", "Budi Contoh"))]
        teks = "987\n20/11/2026\nDiterima tanggal 24/11/2026"
        r = rencana(U, p1, lb.nilai(TAB), _muat_state())
        catat("perkara LPM baru direncanakan di baris kosong pertama dengan tulisan pola UNIT II",
              len(r["tambah"]) == 1 and r["tambah"][0]["baris"] == 6 and r["tambah"][0]["nilai"]["LPM"] == teks and not r["ubah"])
        catat("sidik yang tidak cocok ditolak dan tidak ada yang dikirim",
              tolak(lambda: terapkan(U, "salah", "uji", lb, p1)) and lb.kiriman == 0)
        terapkan(U, r["sidik"], "uji", lb, p1)
        st = _muat_state()
        catat("baris tertulis, kolom NO dan TINDAK LAJUT tidak disentuh, simpanan dan catatan terisi",
              lb.rows[5][1] == teks and lb.rows[5][3] == "Budi Contoh" and _sel(lb.rows[5], 0) == "" and _sel(lb.rows[5], 5) == ""
              and st["baris"][k1]["lpm"] == L.norm(teks) and [c["tahap"] for c in _baca_catatan()] == ["akan", "tertulis", "selesai"])
        r = rencana(U, p1, lb.nilai(TAB), _muat_state())
        catat("sinkron ulang tanpa perubahan tidak menulis apa pun",
              r["sama"] == 1 and not r["tambah"] and not r["ubah"] and tolak(lambda: terapkan(U, r["sidik"], "uji", lb, p1)))
        p1b = [(k1, U, _p("LPM", "987", "2026-11-20", "Budi Contoh", status="henti_lidik", pembantu="P01"))]
        r = rencana(U, p1b, lb.nilai(TAB), _muat_state())
        terapkan(U, r["sidik"], "uji", lb, p1b)
        catat("perkara yang berubah memperbarui barisnya: KET HL, penyidik terisi, baris diwarnai kuning",
              len(r["ubah"]) == 1 and lb.rows[5][11] == "HL" and lb.rows[5][10] == "P01"
              and lb.warna.get((5, 0)) == T._rgb("ffff00") and len(lb.rows) == 6)
        kembalikan(lb)
        catat("kembalikan membatalkan penulisan terakhir (isi, warna, dan simpanan)",
              lb.rows[5][11] == "" and lb.rows[5][10] == "" and lb.warna.get((5, 0)) is None
              and _muat_state()["baris"][k1]["nilai"]["KET"] == "")
        lb.rows[5][4] = "DIUBAH TANGAN"
        r = rencana(U, p1b, lb.nilai(TAB), _muat_state())
        catat("sel yang diubah dengan tangan di spreadsheet menjadi bentrok dan tidak ditimpa",
              len(r["bentrok"]) == 1 and not r["ubah"] and not r["tambah"])
        lb.rows[5][4] = "Andi Contoh"
        banyak = p1 + [("2026/Pengaduan_Citra", U, _p("SPM", "", "2026-11-21", "Citra Contoh")),
                       ("2026/LP_5_2026", U, _p("LP", "5", "2026-11-21", "Dodi Contoh")),
                       ("2026/LPM_900_2026", U, _p("LPM", "900", "2026-11-01", "Siti Contoh", waktu="2026-11-02 08:00")),
                       ("2026/LPM_901_2026", U, _p("LPM", "901", "bukan tanggal", "Eka Contoh")),
                       ("2026/LPM_902_2026", "Unit 3", _p("LPM", "902", "2026-11-21", "Fani Contoh", unit="Unit 3"))]
        r = rencana(U, banyak, lb.nilai(TAB), _muat_state())
        catat("pengaduan ditulis 'Surat Pengaduan'; LP dan unit lain diabaikan; baris kembar dan tanggal salah tidak ditulis",
              len(r["tambah"]) == 1 and r["tambah"][0]["baris"] == 7
              and r["tambah"][0]["nilai"]["LPM"] == "Surat Pengaduan\n21/11/2026\nDiterima tanggal 24/11/2026"
              and len(r["bentrok"]) == 1 and len(r["lewat"]) == 1 and r["sama"] == 1)
        lb2 = _Palsu(TAB, ROWS + [["", "", "catatan di bawah data"]])
        catat("tab yang punya isi di bawah data terakhir ditolak",
              tolak(lambda: rencana(U, p1, lb2.nilai(TAB), {"versi": 1, "baris": {}})))
        lb3 = _Palsu(TAB, ROWS, n=5)
        L.SIMPAN = tmp / "data_lama_2"
        r3 = rencana(U, p1, lb3.nilai(TAB), _muat_state())
        catat("lembar tanpa baris kosong ditolak; unit yang belum diaktifkan ditolak",
              tolak(lambda: terapkan(U, r3["sidik"], "uji", lb3, p1)) and lb3.kiriman == 0
              and tolak(lambda: terapkan("Unit 9", "x", "uji", lb3, p1)))
        # Langkah K239 (25 Nov 2026): uji pola tulisan per tab, KET UNIT IV, dan baris bernomor kosong (K238).
        k239 = lambda u, j, st="masuk": isi(_p(j, "987" if j == "LPM" else "", "2026-11-20", "Budi Contoh", status=st, unit=u), u)[0]
        catat("pola UNIT I: LPM dan pengaduan",
              k239("Unit 1", "LPM")["LPM"] == "LPM/987/XI/2026/SPKT/POLRES MALANG/20 NOVEMBER 2026"
              and k239("Unit 1", "SPM")["LPM"] == "PENGADUAN BUDI CONTOH")
        catat("pola UNIT III: LPM dan pengaduan",
              k239("Unit 3", "LPM")["LPM"] == "LPM/987/SATRESKRIM/XI/2026/SPKT/POLRES MALANG/POLDA JAWA TIMUR, tanggal 20 November 2026"
              and k239("Unit 3", "SPM")["LPM"] == "Pengaduan dari Sdr. BUDI CONTOH, tanggal 20 November 2026")
        catat("pola UNIT IV: LPM dan pengaduan",
              k239("Unit 4", "LPM")["LPM"] == "LPM/987/XI/2026/SPKT/POLRES MALANG\nTanggal : 20 November 2026"
              and k239("Unit 4", "SPM")["LPM"] == "Surat Pengaduan Budi Contoh\nTanggal : 20 November 2026")
        catat("KET UNIT IV: disposisi penyidik selama berjalan, HL saat henti lidik; unit lain kosong",
              k239("Unit 4", "LPM")["KET"] == "disposisi penyidik" and k239("Unit 4", "LPM", "henti_lidik")["KET"] == "HL"
              and k239("Unit 1", "LPM")["KET"] == "" and k239("Unit 3", "LPM")["KET"] == "")
        lb4 = _Palsu(TAB, ROWS + [["2"], ["3"]])
        L.SIMPAN = tmp / "data_lama_3"
        r4 = rencana(U, p1, lb4.nilai(TAB), _muat_state())
        terapkan(U, r4["sidik"], "uji", lb4, p1)
        catat("baris bernomor kosong di ujung dibiarkan; baris baru ditulis di bawahnya dengan NO kosong",
              r4["tambah"][0]["baris"] == 8 and lb4.rows[5] == ["2"] and lb4.rows[6] == ["3"]
              and lb4.rows[7][1] == teks and _sel(lb4.rows[7], 0) == "")
        _k253_uji(catat, tolak, tmp)
    except Exception as e:
        catat("uji berhenti karena galat: %s: %s" % (type(e).__name__, e), False)
    finally:
        L.SIMPAN, CATATAN = simpan_lama, cat_lama
        K265_TUNGGU = k272_tunggu   # Langkah K272
        shutil.rmtree(tmp, ignore_errors=True)
    print("Uji: %d dari %d lolos." % (sum(hasil), len(hasil)))
    return all(hasil)


if __name__ == "__main__":
    perintah = sys.argv[1] if len(sys.argv) > 1 else ""
    if perintah == "uji":
        sys.exit(0 if uji() else 1)
    elif perintah == "pasang":
        sys.exit(0 if pasang() else 1)
    elif perintah == "kembalikan":
        try:
            print(kembalikan())
        except T.Tolak as e:
            print("Tidak dikembalikan:", e)
            sys.exit(1)
    else:
        print("Pakai: python pilun_sinkron.py uji | pasang | kembalikan")