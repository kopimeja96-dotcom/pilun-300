"""launcher.py - peluncur PILUN Aplikasi 300 (pengganti PILUN.bat untuk paket).

Urutan kerja (sesuai desain letak.py/pengaturan.py dan putaran Astra 2):
  1. Cegah instance ganda: port 5000 sudah menjawab HTTP -> buka browser saja.
  2. Konflik port oleh proses BUKAN HTTP -> pesan jelas, proses lain TIDAK dibunuh.
  3. Pra-cek konfigurasi SEBELUM ui.py dijalankan (ui.py memuat dokumen.json +
     kerangka_perkara.json saat impor, jadi konfigurasi harus sah dulu):
     temukan folder Drive PILUN -> turunkan 3 path -> tulis lokal.json atomik
     -> periksa berkas wajib di lokasi efektif -> periksa google_oauth.json.
  4. Jalankan ui.py sebagai subprocess Python privat (BUKAN import app —
     blok __main__ ui.py membangun indeks dulu), log ke launcher.log,
     tunggu HTTP siap (timeout longgar 120 dtk), lalu buka browser.

Kode keluar: 0 ok | 3 port dipakai proses lain | 4 HTTP tidak siap |
             5 folder Drive tidak ketemu | 6 berkas wajib kurang |
             7 google_oauth.json belum ada.
"""
import http.client
import os
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cari_drive  # noqa: E402

HOST = "127.0.0.1"
PORT = 5000
URL = f"http://{HOST}:{PORT}/"
URL_SIAP = f"http://{HOST}:{PORT}/login"  # kesiapan = /login merespons (belum login itu normal)
DASAR = Path(__file__).resolve().parent
TIMEOUT_HTTP = 120


def baris_lewat(log_path, maks=20):
    """Baris '[LEWAT]' dari log pembangunan indeks — ditampilkan sebagai
    peringatan oleh launcher (indeks dibangun ui.py, bukan launcher)."""
    try:
        baris = Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return []
    return [b for b in baris if "[LEWAT]" in b][-maks:]


def port_terpakai(port, host=HOST):
    s = socket.socket()
    try:
        return s.connect_ex((host, port)) == 0
    finally:
        s.close()


def _http_menjawab(url, timeout=2):
    try:
        from urllib.parse import urlparse
        u = urlparse(url)
        conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=timeout)
        conn.request("GET", u.path or "/")
        resp = conn.getresponse()
        resp.read()
        conn.close()
        return resp.status > 0
    except Exception:
        return False


def tunggu_http(url, timeout=TIMEOUT_HTTP, jeda=0.5):
    """True bila URL menjawab HTTP sebelum timeout habis."""
    akhir = time.time() + timeout
    while time.time() < akhir:
        if _http_menjawab(url):
            return True
        time.sleep(jeda)
    return _http_menjawab(url)


def pra_cek(dasar, kandidat=None, environ=None):
    """Validasi konfigurasi sebelum ui.py dijalankan.
    Mengembalikan (kode, pesan, folder_pilun_atau_None)."""
    dasar = Path(dasar)
    cfg = dasar / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    folder = cari_drive.cari_folder_pilun(lokal_path=cfg / "lokal.json",
                                          kandidat=kandidat, environ=environ)
    if folder is None:
        return 5, ("Folder data PILUN tidak ditemukan di Drive for Desktop. "
                   "Pastikan Drive for Desktop terpasang, sudah login, dan "
                   "folder PILUN selesai sinkron — atau jalankan wizard.py "
                   "untuk menunjuk folder secara manual."), None
    data = cari_drive.tulis_lokal_json(cfg / "lokal.json", folder)
    config_drive = Path(data["config_dir"])
    for wajib in cari_drive.BERKAS_CONFIG_WAJIB:
        if not (config_drive / wajib).is_file():
            return 6, (f"Berkas wajib {wajib} tidak ada di {config_drive}. "
                       "Aplikasi tidak bisa mulai; periksa isi folder config "
                       "di Drive."), folder
    if not (cfg / "google_oauth.json").is_file():
        return 7, ("config/google_oauth.json belum ada di folder aplikasi, "
                   "jadi login Google belum bisa jalan. Salin berkas "
                   "google_oauth.json dari developer ke folder config "
                   "aplikasi (lihat README, langkah provisioning), lalu "
                   "jalankan lagi."), folder
    return 0, f"Konfigurasi sah. Folder PILUN: {folder}", folder


def python_paket():
    return os.environ.get("PILUN_PYTHON") or sys.executable


def main(argv=None, out=print):
    if port_terpakai(PORT):
        if _http_menjawab(URL):
            out(f"PILUN sudah berjalan di {URL} — membuka browser.")
            webbrowser.open(URL)
            return 0
        out(f"Port {PORT} dipakai proses lain yang bukan PILUN. "
            "Tutup proses itu dulu, lalu jalankan lagi. "
            "Launcher tidak menutup proses lain.")
        return 3
    kode, pesan, _folder = pra_cek(DASAR)
    out(pesan)
    if kode != 0:
        return kode
    log_path = DASAR / "launcher.log"
    with open(log_path, "ab") as log:
        proc = subprocess.Popen(
            [python_paket(), "ui.py"], cwd=str(DASAR),
            stdout=log, stderr=subprocess.STDOUT,
        )
    out(f"PILUN dimulai (pid {proc.pid}), log: {log_path}")
    if tunggu_http(URL_SIAP, timeout=TIMEOUT_HTTP):
        for baris in baris_lewat(log_path):
            out(f"PERINGATAN indeks: {baris}")
        out(f"Siap: {URL} — membuka browser.")
        webbrowser.open(URL)
        return 0
    out("PILUN tidak menjawab dalam 120 detik. Lihat launcher.log.")
    return 4


if __name__ == "__main__":
    raise SystemExit(main())
