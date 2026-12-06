# cek_versi.py - Pengecekan versi baru PILUN 300 di GitHub Releases (v0.3.0-uji).
# Sekali cek direncanakan pemanggil (ui.py saat permintaan pertama). Modul ini sendiri
# murni: tanpa jaringan kecuali pengambil baku; tes menyuntik pengambil palsu.
# Gagal cek (offline dsb.) TIDAK pernah meledak — hasil selalu "tidak ada baru".
import json
import re
import urllib.request

VERSI = "0.5.0-uji"   # konstanta versi aplikasi berjalan — satu tempat, di sini.
REPO = "kopimeja96-dotcom/pilun-300"
URL_RILIS = "https://github.com/%s/releases" % REPO
URL_API = "https://api.github.com/repos/%s/releases?per_page=5" % REPO


def uraikan(v):
    """'v0.3.0-uji' -> ((0, 3, 0), 'uji'); tak dikenal -> None."""
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)(?:-(.+))?$", str(v or "").strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))), (m.group(4) or "")


def lebih_baru(lokal, jauh):
    """True bila versi jauh (tag rilis) lebih baru dari versi lokal yang berjalan."""
    a, b = uraikan(lokal), uraikan(jauh)
    if a is None or b is None:
        return False
    if a[0] != b[0]:
        return b[0] > a[0]
    # angka sama: rilis penuh (tanpa akhiran) lebih baru dari rilis -uji
    return bool(a[1]) and not b[1]


def _ambil_baku(url):
    req = urllib.request.Request(url, headers={"User-Agent": "PILUN300-cek-versi",
                                                "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def periksa(ambil=None):
    """-> {ada_baru, versi_baru, url}. Sumber: daftar rilis GitHub (terbaru dulu,
    draf dilewati; rilis -uji ikut dihitung karena /releases/latest mengecualikan pra-rilis)."""
    try:
        daftar = (ambil or _ambil_baku)(URL_API)
        for r in daftar or []:
            if not isinstance(r, dict) or r.get("draft"):
                continue
            tag = str(r.get("tag_name") or "")
            if lebih_baru(VERSI, tag):
                return {"ada_baru": True, "versi_baru": tag.lstrip("v"),
                        "url": str(r.get("html_url") or URL_RILIS)}
            return {"ada_baru": False, "versi_baru": None, "url": URL_RILIS}
    except Exception:
        pass
    return {"ada_baru": False, "versi_baru": None, "url": URL_RILIS}
