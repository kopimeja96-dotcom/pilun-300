# pembaruan.py - Update langsung dari dalam aplikasi (v0.5.0-uji).
# Alur: cari rilis lebih baru -> unduh Setup dari aset rilis resmi -> verifikasi
# SHA256 (WAJIB) -> jalankan PEMBANTU terpisah -> pembantu menunggu aplikasi
# berhenti (port 5000 bebas), menjalankan Setup, membuka lagi pintasan
# "PILUN 300". Semua dependensi bisa disuntik (tes tanpa jaringan); gagal di
# titik mana pun TIDAK menghentikan aplikasi.
import hashlib
import os
import subprocess
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

import cek_versi

PREFIKS_ASET = "https://github.com/%s/releases/download/" % cek_versi.REPO
_UA = {"User-Agent": "PILUN300-pembaruan"}


def cari_aset(rilis):
    """Satu dict rilis GitHub -> info aset Setup rilis itu, atau None.
    Nama aset: Setup_PILUN300-<tag>.exe (+ .sha256); URL wajib dari repo resmi."""
    tag = str((rilis or {}).get("tag_name") or "")
    nama = "Setup_PILUN300-%s.exe" % tag
    url = {}
    for a in (rilis or {}).get("assets") or []:
        n = str(a.get("name") or "")
        u = str(a.get("browser_download_url") or "")
        if n in (nama, nama + ".sha256") and u.startswith(PREFIKS_ASET):
            url[n] = u
    if nama not in url or (nama + ".sha256") not in url:
        return None
    return {"tag": tag, "versi": tag.lstrip("v"), "nama_exe": nama,
            "url_exe": url[nama], "url_sha": url[nama + ".sha256"],
            "url_halaman": str(rilis.get("html_url") or cek_versi.URL_RILIS)}


def rilis_pembaruan(ambil=None):
    """Rilis lebih baru dari VERSI berjalan dengan aset Setup lengkap
    (terbaru dulu, draf dilewati); None bila tidak ada / jaringan gagal."""
    try:
        daftar = (ambil or cek_versi._ambil_baku)(cek_versi.URL_API)
    except Exception:
        return None
    for r in daftar or []:
        if not isinstance(r, dict) or r.get("draft"):
            continue
        if cek_versi.lebih_baru(cek_versi.VERSI, str(r.get("tag_name") or "")):
            info = cari_aset(r)
            if info:
                return info
    return None


def hash_diharapkan(teks):
    """Isi berkas .sha256 ('<hex>  <nama>') -> hex kecil; tak sah -> None."""
    for token in str(teks or "").split():
        t = token.strip().lower()
        if len(t) == 64 and all(c in "0123456789abcdef" for c in t):
            return t
    return None


def sha256_berkas(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blok in iter(lambda: f.read(1 << 20), b""):
            h.update(blok)
    return h.hexdigest()


def cocok(path, teks_sha):
    d = hash_diharapkan(teks_sha)
    return bool(d) and sha256_berkas(path) == d


def _ambil_teks_baku(url):
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read().decode("utf-8", "replace")


def _unduh_baku(url, tujuan, lapor=None):
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        total = int(r.headers.get("Content-Length") or 0)
        terima = 0
        with open(tujuan, "wb") as f:
            while True:
                blok = r.read(1 << 18)
                if not blok:
                    break
                f.write(blok)
                terima += len(blok)
                if lapor:
                    lapor(terima, total)
    return terima


# Pembantu: proses Python terpisah (interpreter yang sama dengan aplikasi),
# ditulis ke folder temp dan berjalan lepas (detached) dari aplikasi.
SKRIP_PEMBANTU = '''\
# pembantu_pembaruan.py - ditulis pembaruan.py; menunggu aplikasi berhenti,
# menjalankan Setup pembaruan, lalu membuka lagi pintasan PILUN 300.
import os
import socket
import subprocess
import time

SETUP = @@SETUP@@
LOG = @@LOG@@


def catat(pesan):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(pesan + "\\n")
    except Exception:
        pass


def port_bebas():
    s = socket.socket()
    try:
        return s.connect_ex(("127.0.0.1", 5000)) != 0
    finally:
        s.close()


def main():
    catat("pembantu mulai; menunggu port 5000 bebas")
    for _ in range(240):
        if port_bebas():
            break
        time.sleep(0.5)
    time.sleep(1)
    catat("menjalankan pemasang: " + SETUP)
    try:
        subprocess.run([SETUP], check=False)
    except Exception as e:
        catat("pemasang gagal dijalankan: %r" % (e,))
        return
    catat("pemasang selesai; membuka pintasan PILUN 300")
    calon = [os.path.join(os.path.expanduser("~"), "Desktop", "PILUN 300.lnk"),
             os.path.join(os.environ.get("APPDATA", ""), "Microsoft",
                          "Windows", "Start Menu", "Programs", "PILUN 300.lnk")]
    for lnk in calon:
        if os.path.exists(lnk):
            try:
                os.startfile(lnk)
            except Exception as e:
                catat("gagal membuka pintasan: %r" % (e,))
            return
    catat("pintasan PILUN 300 tidak ditemukan")


main()
'''


def _luncurkan_baku(path_scrip):
    kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
              "close_fds": True}
    if os.name == "nt":
        kwargs["creationflags"] = (subprocess.DETACHED_PROCESS |
                                   subprocess.CREATE_NEW_PROCESS_GROUP)
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen([sys.executable, str(path_scrip)], **kwargs).pid


class Pembaruan:
    """Mesin status: diam -> mengunduh -> memverifikasi -> selesai | gagal."""

    def __init__(self, ambil=None, ambil_teks=None, unduh=None, luncurkan=None,
                 keluar=None, folder=None):
        self.ambil = ambil
        self.ambil_teks = ambil_teks or _ambil_teks_baku
        self.unduh = unduh or _unduh_baku
        self.luncurkan = luncurkan or _luncurkan_baku
        self.keluar = keluar
        self.folder = (Path(folder) if folder else
                       Path(tempfile.gettempdir()) / "PILUN300-update")
        self._kunci = threading.Lock()
        self.status = {"keadaan": "diam", "persen": 0, "diterima": 0,
                       "total": 0, "versi": None, "pesan": "",
                       "url_halaman": cek_versi.URL_RILIS}

    def potret(self):
        with self._kunci:
            return dict(self.status)

    def _atur(self, **kw):
        with self._kunci:
            self.status.update(kw)

    def mulai(self):
        """Mulai alur di thread latar; False bila satu alur sedang berjalan."""
        with self._kunci:
            if self.status["keadaan"] in ("mengunduh", "memverifikasi"):
                return False
            self.status.update(keadaan="mengunduh", persen=0, diterima=0,
                               total=0, pesan="Mencari rilis terbaru…")
        threading.Thread(target=self._kerja, daemon=True).start()
        return True

    def _kerja(self):
        try:
            info = rilis_pembaruan(self.ambil)
            if not info:
                self._atur(keadaan="gagal", pesan="Aset pembaruan tidak ditemukan "
                           "di rilis terbaru. Gunakan unduh manual dari halaman rilis.")
                return
            self._atur(versi=info["versi"], url_halaman=info["url_halaman"])
            self.folder.mkdir(parents=True, exist_ok=True)
            tujuan = self.folder / info["nama_exe"]
            teks_sha = self.ambil_teks(info["url_sha"])

            def lapor(d, t):
                self._atur(diterima=d, total=t,
                           persen=(round(d * 100.0 / t, 1) if t else 0))
            self.unduh(info["url_exe"], tujuan, lapor)
            self._atur(keadaan="memverifikasi",
                       pesan="Memverifikasi berkas unduhan…")
            if not cocok(tujuan, teks_sha):
                tujuan.unlink(missing_ok=True)
                self._atur(keadaan="gagal", pesan="Verifikasi SHA256 gagal — berkas "
                           "unduhan dihapus. Aplikasi tetap berjalan; silakan coba lagi.")
                return
            scrip = self.tulis_pembantu(tujuan)
            self.luncurkan(scrip)
            self._atur(keadaan="selesai", persen=100, pesan=(
                "Pembaruan dimulai. Aplikasi akan ditutup, pemasang "
                "berjalan, dan aplikasi dibuka lagi sesudah selesai."))
            if self.keluar:
                self.keluar()
        except Exception as e:  # kegagalan apa pun: aplikasi tetap hidup
            self._atur(keadaan="gagal", pesan=(
                "Pembaruan gagal (%s). Aplikasi tetap berjalan; "
                "silakan coba lagi." % (e,)))

    def tulis_pembantu(self, path_setup):
        isi = (SKRIP_PEMBANTU
               .replace("@@SETUP@@", repr(str(path_setup)))
               .replace("@@LOG@@", repr(str(self.folder / "pembantu.log"))))
        p = self.folder / "pembantu_pembaruan.py"
        p.write_text(isi, encoding="utf-8")
        return p
