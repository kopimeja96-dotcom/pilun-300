# indeks.py - indeks lokal SQLite untuk PILUN
# Hanya ringkasan untuk tampilan/pencarian. Sumber kebenaran tetap file perkara.json.
# Indeks boleh dihapus kapan saja dan dibangun ulang.
import json, os, sqlite3, sys, time
from pathlib import Path

import letak; AKAR = Path(__file__).resolve().parent
DB = letak.DATA / "lokal" / "indeks.db"          # lokal per PC, BUKAN di Drive
import pengaturan

SKEMA = """
CREATE TABLE IF NOT EXISTS perkara(
  path TEXT PRIMARY KEY, no_lp TEXT, tahun TEXT, pasal TEXT, jenis_pidana TEXT,
  pelapor TEXT, terlapor TEXT, unit TEXT, penyidik_utama TEXT, status TEXT, diubah TEXT, label TEXT, tgl_lp TEXT, jenis TEXT);
CREATE TABLE IF NOT EXISTS anggota(path TEXT, personel TEXT, PRIMARY KEY(path, personel));
"""

def _g(d, *kunci, default=""):
    """Ambil nilai pertama yang terisi dari beberapa kemungkinan nama kunci."""
    for k in kunci:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d[k]
    return default

def label(P):
    """Sebutan perkara untuk daftar & judul: 'LP 125', 'LPM 12', 'Pengaduan <nama> vs <terlapor>'."""
    pl = P.get("pelapor") or {}
    j = str(pl.get("jenis_dasar") or "LP").strip().upper()
    if j == "SPM":
        tl = str(_g(P.get("terlapor") or {}, "terlapor_nama", "nama")).strip()
        return "Pengaduan " + str(_g(pl, "pengadu", "pelapor_nama", default="?")) + (" vs " + tl if tl else "")
    return "%s %s" % (j, _g(P.get("nomor") or {}, "lp", "no_lp", default="?"))

def _siapkan(con):
    """Buat tabel bila belum ada; indeks lama (tanpa kolom label) ditambah kolomnya."""
    con.executescript(SKEMA)
    for _k in [k for k in ("label", "tgl_lp", "jenis") if k not in [r[1] for r in con.execute("PRAGMA table_info(perkara)")]]:
        con.execute("ALTER TABLE perkara ADD COLUMN %s TEXT" % _k)
    con.commit()

def ringkas(path):
    """Baca satu perkara.json -> (baris ringkasan, daftar anggota)."""
    P = json.load(open(path, encoding="utf-8"))
    pk, nom, tgl, kl = P.get("perkara", {}), P.get("nomor", {}), P.get("tanggal", {}), P.get("kelola", {})
    tgl_lp = str(_g(tgl, "lp"))
    baris = {
        "path": str(Path(path).resolve()),
        "no_lp": str(_g(nom, "lp", "no_lp")),
        "tahun": tgl_lp[:4] if tgl_lp[:4].isdigit() else "",
        "pasal": _g(pk, "pasal"),
        "jenis_pidana": _g(pk, "jenis_pidana"),
        "pelapor": _g(P.get("pelapor", {}), "pelapor_nama", "nama"),
        "terlapor": _g(P.get("terlapor", {}), "terlapor_nama", "nama"),
        "unit": _g(kl, "unit"),
        "penyidik_utama": _g(kl, "penyidik_utama"),
        "status": _g(kl, "status"),
        "label": label(P),
        "tgl_lp": tgl_lp,
        "jenis": str((P.get("pelapor") or {}).get("jenis_dasar") or "LP").strip().upper(),
        "diubah": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(path))),
    }
    return baris, list(kl.get("anggota", []))

def kumpul(sumber):
    """Folder -> semua perkara.json di dalamnya; file .json -> dipakai langsung."""
    for s in sumber:
        p = Path(s)
        if p.is_dir():
            yield from sorted(p.rglob("perkara.json"))
        elif p.suffix.lower() == ".json" and p.exists():
            yield p

def bangun_indeks(sumber):
    """Kosongkan dan isi ulang indeks. Mengembalikan jumlah perkara terindeks."""
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    _siapkan(con)
    con.execute("DELETE FROM perkara"); con.execute("DELETE FROM anggota")
    n = 0
    for f in kumpul(sumber):
        try:
            r, ang = ringkas(f)
        except Exception as e:
            print("[LEWAT]", f, "->", e); continue
        con.execute("INSERT INTO perkara(path,no_lp,tahun,pasal,jenis_pidana,pelapor,terlapor,unit,penyidik_utama,status,diubah,label,tgl_lp,jenis) "
                    "VALUES(:path,:no_lp,:tahun,:pasal,:jenis_pidana,:pelapor,:terlapor,:unit,:penyidik_utama,:status,:diubah,:label,:tgl_lp,:jenis)", r)
        con.executemany("INSERT OR IGNORE INTO anggota VALUES(?,?)", [(r["path"], a) for a in ang])
        n += 1
    con.commit(); con.close()
    return n

def daftar(personel=None):
    """Semua perkara, atau hanya perkara yang melibatkan satu ID personel."""
    con = sqlite3.connect(DB)
    _siapkan(con)
    kolom = "p.no_lp, p.status, p.unit, p.penyidik_utama, p.pelapor, p.path, p.label, p.terlapor, p.tgl_lp, p.jenis, p.diubah"
    if personel:
        rows = con.execute(f"SELECT {kolom} FROM perkara p JOIN anggota a ON a.path=p.path "
                           "WHERE a.personel=? ORDER BY p.diubah DESC", (personel,)).fetchall()
    else:
        rows = con.execute(f"SELECT {kolom} FROM perkara p ORDER BY p.diubah DESC").fetchall()
    con.close()
    return rows

def peta_pidana():
    """K173: path -> jenis_pidana, untuk kolom Tindak Pidana di Daftar Laporan."""
    con = sqlite3.connect(DB)
    _siapkan(con)
    rows = con.execute("SELECT path, jenis_pidana FROM perkara").fetchall()
    con.close()
    return {r[0]: str(r[1] or "") for r in rows}

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] not in ("bangun", "daftar"):
        print("pakai: python indeks.py bangun <folder | file.json ...>")
        print("       python indeks.py daftar [id_personel]")
        sys.exit(1)
    if a[0] == "bangun":
        sumber = a[1:] or [pengaturan.perkara_dir()]
        print(f"{bangun_indeks(sumber)} perkara diindeks -> {DB}")
    else:
        rows = daftar(a[1] if len(a) > 1 else None)
        print(f"{len(rows)} perkara")
        for r in rows:
            print(" | ".join(str(x) for x in r))