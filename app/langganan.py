# langganan.py - langganan PILUN: catatan bertanda tangan di Drive.
import base64, json, datetime, os, re
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives import serialization as S
import pengaturan

PUBLIK = "i1NSwzuqO/SGpSRrKNk1tWujzU0JW1du50sBrPjcR1E="
KUNCI_RAHASIA = Path(os.environ.get("PILUN_KUNCI") or r"E:\PILUN_KUNCI\langganan_rahasia.pem")
SELALU_AKTIF = {"pengelola", "kasat", "kbo", "kanit", "operator"}

def folder():
    return pengaturan.config_dir() / "langganan"

def _nama(sid):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(sid)) + ".json"

def _pesan(c):
    return json.dumps(["PILUN-LANGGANAN-1", str(c.get("id", "")), str(c.get("email", "")),
                       str(c.get("sampai", "")), str(c.get("dibuat", ""))],
                      separators=(",", ":")).encode("utf-8")

def nilai(c, sid, email, hari_ini=None):
    """Menilai satu catatan. Hasil: (aktif, sampai, keterangan)."""
    hari_ini = hari_ini or datetime.date.today()
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(PUBLIK)).verify(
            base64.b64decode(c["ttd"]), _pesan(c))
    except Exception:
        return False, "", "catatan langganan tidak sah"
    if c.get("id") != sid or str(c.get("email", "")).lower() != str(email).lower():
        return False, "", "catatan langganan bukan untuk akun ini"
    try:
        sampai = datetime.date.fromisoformat(c["sampai"])
    except Exception:
        return False, "", "tanggal langganan rusak"
    if hari_ini > sampai:
        return False, c["sampai"], "langganan berakhir " + c["sampai"]
    return True, c["sampai"], ""

def status(sid, email, peran):
    """Status langganan seorang pemakai. Hasil: (aktif, sampai, keterangan)."""
    if set(peran or []) & SELALU_AKTIF:
        return True, "", "aktif karena peran"
    try:
        c = json.load(open(folder() / "aktif" / _nama(sid), encoding="utf-8"))
    except FileNotFoundError:
        return False, "", "belum ada langganan"
    except Exception:
        return False, "", "catatan langganan tidak terbaca"
    return nilai(c, sid, email)

def bisa_menyetujui():
    return KUNCI_RAHASIA.exists()

def buat_catatan(sid, email, sampai):
    """Membuat catatan bertanda tangan (belum disimpan). Perlu kunci rahasia."""
    k = S.load_pem_private_key(KUNCI_RAHASIA.read_bytes(), password=None)
    c = {"id": str(sid), "email": str(email).strip().lower(), "sampai": sampai.isoformat(),
         "dibuat": datetime.datetime.now().isoformat(timespec="seconds")}
    c["ttd"] = base64.b64encode(k.sign(_pesan(c))).decode()
    return c

def _tulis(f, data):
    f.parent.mkdir(parents=True, exist_ok=True)
    t = f.with_name(f.name + ".tmp")
    t.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(t, f)

def minta(sid, email, dasar=None):
    """Menyimpan permintaan aktivasi."""
    d = dasar or folder()
    _tulis(d / "permintaan" / _nama(sid), {"id": str(sid), "email": str(email).strip().lower(),
           "waktu": datetime.datetime.now().isoformat(timespec="seconds")})

def permintaan(dasar=None):
    """Daftar permintaan aktivasi yang belum disetujui."""
    d = (dasar or folder()) / "permintaan"
    hasil = []
    try:
        berkas = sorted(d.glob("*.json"))
    except Exception:
        berkas = []
    for f in berkas:
        try:
            x = json.load(open(f, encoding="utf-8"))
            if isinstance(x, dict) and x.get("id"):
                hasil.append(x)
        except Exception:
            pass
    return hasil

def setujui(sid, email, sampai, dasar=None):
    """Menyimpan catatan bertanda tangan dan menghapus permintaannya."""
    d = dasar or folder()
    c = buat_catatan(sid, email, sampai)
    _tulis(d / "aktif" / _nama(sid), c)
    try:
        (d / "permintaan" / _nama(sid)).unlink()
    except FileNotFoundError:
        pass
    return c

def sampai_dari(lama, tanggal="", hari_ini=None):
    """Tanggal akhir langganan dari pilihan lama (1/3/6/12 bulan) atau tanggal khusus."""
    import calendar
    h = hari_ini or datetime.date.today()
    if str(lama) == "tanggal":
        try:
            d = datetime.date.fromisoformat(str(tanggal))
        except Exception:
            raise ValueError("tanggal khusus belum diisi dengan benar")
        if d < h:
            raise ValueError("tanggal khusus sudah lewat")
        return d
    if str(lama) not in ("1", "3", "6", "12"):
        raise ValueError("lama langganan tidak dikenal")
    y, m = divmod(h.month - 1 + int(lama), 12)
    y += h.year
    m += 1
    return datetime.date(y, m, min(h.day, calendar.monthrange(y, m)[1]))

if __name__ == "__main__":
    H = datetime.date.today()
    satu = datetime.timedelta(days=1)
    print("Folder langganan (belum dibuat):", folder())
    print("Kunci rahasia ada di laptop ini:", bisa_menyetujui())
    c = buat_catatan("uji-1", "Uji@Contoh.com", H + satu)
    e = "uji@contoh.com"
    uji = [
        ("catatan sah, masih berlaku", nilai(c, "uji-1", e)[0], True),
        ("masih berlaku pada hari terakhir", nilai(c, "uji-1", e, H + satu)[0], True),
        ("ditolak setelah lewat tanggal", nilai(c, "uji-1", e, H + 2 * satu)[0], False),
        ("ditolak kalau tanggal diubah", nilai(dict(c, sampai="2099-12-31"), "uji-1", e)[0], False),
        ("ditolak kalau dipakai akun lain", nilai(c, "uji-2", "lain@contoh.com")[0], False),
        ("kanit dan operator aktif tanpa catatan", status("uji-tidak-ada", e, ["kanit"])[0] and status("uji-tidak-ada", e, ["operator"])[0], True),
        ("pembantu tidak aktif tanpa catatan", status("uji-tidak-ada", e, ["pembantu"])[0], False),
    ]
    for n, h, harap in uji:
        print("LOLOS" if h == harap else "GAGAL", "-", n)
    print("HASIL:", "SEMUA LOLOS" if all(h == harap for _, h, harap in uji) else "ADA YANG GAGAL")
