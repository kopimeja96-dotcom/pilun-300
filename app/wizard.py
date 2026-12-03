"""wizard.py - konfigurasi pertama jalan PILUN Aplikasi 300 (CLI sederhana).

Identitas pengguna TIDAK dari config/saya.json dan TIDAK lagi dari Google:
sejak v0.4.0-uji login memakai username + PIN yang dicocokkan ke
personel.json di folder config Drive (lihat ui.py + pilun_pin.py). Wizard
mengerjakan:
  1. menemukan folder data PILUN di Drive for Desktop (cari_drive),
  2. menulis config/lokal.json (3 kunci, format lama persis, atomik) lalu
     MEMVALIDASI ULANG JSON yang ditulisnya (pengaturan._muat tidak menangani
     JSON rusak, jadi wizard tidak boleh menulis JSON rusak),
  3. memeriksa berkas wajib + ketiga subfolder Drive terbaca,
  4. membuat direktori runtime lokal (lokal/tmp),
  5. menawarkan penetapan PIN pengelola PERTAMA bila belum ada satu pun
     PIN di personel.json (lewat atur_pin_awal; input PIN tersembunyi),
  6. menawarkan pemilihan berkas kredensial SECARA PRIVAT:
     google_sheets_kunci.json (kunci akun layanan) disalin ke config
     aplikasi + divalidasi bentuknya TANPA mencatat isinya; berkas ini
     OPSIONAL — dilewati berarti fitur sinkron SELRA/Sheets tidak aktif
     (diberitahu jelas). google_oauth.json TIDAK lagi dipakai aplikasi.
Berkas kredensial TIDAK PERNAH masuk repo/rilis.

Jalankan:  python wizard.py            (dari folder aplikasi)
Kode keluar: 0 = beres, 2 = folder PILUN tidak ditemukan/dibatalkan,
             3 = Google Drive for Desktop tidak terpasang,
             6 = lokal.json yang ditulis tidak sah (tidak boleh terjadi).
"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cari_drive  # noqa: E402


# --- Pemeriksaan Google Drive for Desktop (PILUN 300 v0.2) ---
# Logika HARUS sama dengan Test-DriveTerpasang di Install-PILUN300.ps1.
import glob
import os

KODE_KELUAR_DRIVE_TIDAK_ADA = 3  # dikenali Install-PILUN300.ps1

PESAN_DRIVE_TIDAK_ADA = (
    "Google Drive for Desktop tidak terpasang di laptop ini. "
    "PILUN 300 membutuhkannya. Jalankan ulang Setup_PILUN300.exe dalam keadaan "
    "tersambung internet untuk memasangnya."
)


def drive_terpasang() -> bool:
    if sys.platform != "win32":
        return True  # di luar cakupan (mis. VM bangun Linux): jangan blokir

    import winreg

    # 1) Berkas: <ProgramFiles>\Google\Drive File Stream\<versi>\GoogleDriveFS.exe
    for pf in {os.environ.get("ProgramW6432"), os.environ.get("ProgramFiles")} - {None, ""}:
        pola = os.path.join(pf, "Google", "Drive File Stream", "*", "GoogleDriveFS.exe")
        if glob.glob(pola):
            return True

    # 2) Registri Uninstall: HKLM 64-bit, HKLM 32-bit, HKCU
    jalur = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    akar = [
        (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
        (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
        (winreg.HKEY_CURRENT_USER, 0),
    ]
    for hive, view in akar:
        try:
            k = winreg.OpenKey(hive, jalur, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with k:
            for i in range(winreg.QueryInfoKey(k)[0]):
                try:
                    with winreg.OpenKey(k, winreg.EnumKey(k, i)) as s:
                        dn = str(winreg.QueryValueEx(s, "DisplayName")[0])
                        pb = str(winreg.QueryValueEx(s, "Publisher")[0])
                except OSError:
                    continue
                if dn.startswith("Google Drive") and "Google" in pb:
                    return True
    return False


def pastikan_drive(tampilkan=print) -> bool:
    """Panggil SEBELUM langkah login Drive. False = wizard harus berhenti dengan rapi."""
    if drive_terpasang():
        return True
    tampilkan(PESAN_DRIVE_TIDAK_ADA)
    return False


def _validasi_kunci_sheets(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return (isinstance(data, dict) and data.get("type") == "service_account"
            and bool(data.get("private_key_id")) and bool(data.get("client_email")))


def salin_kunci_sheets(dasar, sumber):
    """Salin google_sheets_kunci.json (service account) ke config aplikasi,
    sesudah validasi bentuk. ValueError bila salah."""
    sumber = Path(sumber)
    try:
        sah = _validasi_kunci_sheets(sumber)
    except Exception as e:
        raise ValueError(f"berkas kunci Sheets tidak terbaca sebagai JSON: {e}") from e
    if not sah:
        raise ValueError("berkas bukan kunci service account yang sah "
                         "(perlu type=service_account + private_key_id + client_email)")
    tujuan = Path(dasar) / "config" / "google_sheets_kunci.json"
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(sumber, tujuan)
    return tujuan


def _tawar_pin_awal(config_drive, input_fn, pin_fn, out):
    """Tawarkan PIN pengelola pertama bila belum ada satu pun PIN.
    Logika keputusan di atur_pin_awal; di sini hanya prompt konsol."""
    import getpass

    import atur_pin_awal
    f = Path(config_drive) / "personel.json"
    if not f.is_file():
        return
    try:
        daftar = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return
    if not isinstance(daftar, list) or not atur_pin_awal.perlu_bootstrap(daftar):
        return
    calon = atur_pin_awal.calon_pengelola(daftar)
    if not calon:
        out("CATATAN: belum ada akun yang punya PIN dan personel.json tidak "
            "memuat akun pengelola — tetapkan PIN pertama lewat "
            "atur_pin_awal.py sesudah ada akun pengelola.")
        return
    jawab = input_fn("Belum ada PIN sama sekali. Tetapkan PIN pengelola "
                     "pertama sekarang? (y/n): ").strip().lower()
    if jawab not in ("y", "ya"):
        out("PIN pertama dilewati — jalankan atur_pin_awal.py kapan pun "
            "untuk menetapkannya.")
        return
    if len(calon) == 1:
        pid = calon[0].get("id")
    else:
        for x in calon:
            out(f"  - {x.get('id')} ({x.get('nama', '')})")
        pid = input_fn("ID pengelola yang diberi PIN pertama: ").strip()
    ambil = pin_fn or getpass.getpass
    pin1 = ambil("PIN baru (4-8 digit, tidak tampil): ")
    pin2 = ambil("Ulangi PIN: ")
    if str(pin1).strip() != str(pin2).strip():
        out("PIN tidak sama — penetapan dibatalkan. Jalankan "
            "atur_pin_awal.py untuk mencoba lagi.")
        return
    try:
        atur_pin_awal.tetapkan_pin_pertama(daftar, pid, str(pin1).strip())
    except ValueError as e:
        out(f"PIN DITOLAK: {e}")
        return
    bak = atur_pin_awal.simpan(f, daftar)
    out(f"PIN pertama untuk {pid} tersimpan di personel.json (cadangan: {bak}).")


def _pilih_kunci_sheets(dasar, input_fn, out):
    jawab = input_fn("Path google_sheets_kunci.json (OPSIONAL, kosong = lewati): ").strip()
    if jawab:
        try:
            salin_kunci_sheets(dasar, jawab)
            out("google_sheets_kunci.json tersalin (isi tidak dicatat).")
        except ValueError as e:
            out(f"Kunci Sheets DITOLAK: {e}")
    else:
        out("Kunci Sheets dilewati — fitur sinkron SELRA/Sheets TIDAK AKTIF. "
            "Fitur lain tetap jalan.")


def jalankan(dasar, kandidat=None, interaktif=True, input_fn=input, pin_fn=None, out=print):
    """dasar = folder aplikasi (yang berisi config/)."""
    dasar = Path(dasar)
    cfg = dasar / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    (dasar / "lokal" / "tmp").mkdir(parents=True, exist_ok=True)

    folder = cari_drive.cari_folder_pilun(lokal_path=cfg / "lokal.json",
                                          kandidat=kandidat)
    if folder is None:
        out("Folder data PILUN tidak ditemukan otomatis di Drive for Desktop.")
        jawab = input_fn("Ketik path folder PILUN (kosong = batal): ").strip()
        if not jawab:
            out("Dibatalkan. Pasang Drive for Desktop, login, tunggu sinkron, "
                "lalu jalankan wizard lagi.")
            return 2
        calon = Path(jawab)
        if not cari_drive.validasi_folder_pilun(calon):
            out(f"Folder {calon} tidak berisi struktur PILUN yang sah "
                "(perlu subfolder perkara/, config/, templates/ dan "
                "config/dokumen.json + config/kerangka_perkara.json).")
            return 2
        folder = calon

    data = cari_drive.tulis_lokal_json(cfg / "lokal.json", folder)
    # Validasi ulang JSON yang baru ditulis — wizard tidak boleh menulis JSON rusak.
    try:
        cek = json.loads((cfg / "lokal.json").read_text(encoding="utf-8"))
        assert set(cek.keys()) == set(cari_drive.KUNCI)
    except Exception:
        out("GALAT: lokal.json yang ditulis tidak sah. Tidak ada yang dilanjutkan.")
        return 6
    out(f"Folder PILUN: {folder}")
    for kunci in cari_drive.KUNCI:
        out(f"  {kunci} = {data[kunci]}")

    config_drive = Path(data["config_dir"])
    for wajib in cari_drive.BERKAS_CONFIG_WAJIB:
        if not (config_drive / wajib).is_file():
            out(f"PERINGATAN: {wajib} tidak ada di {config_drive} — "
                "aplikasi tidak akan bisa mulai tanpa berkas ini.")
    if not (config_drive / "personel.json").is_file():
        out("PERINGATAN: personel.json tidak ada di folder config Drive — "
            "tidak akan ada pengguna yang bisa masuk sampai berkas ini ada.")

    if interaktif:
        _tawar_pin_awal(config_drive, input_fn, pin_fn, out)
        _pilih_kunci_sheets(dasar, input_fn, out)
    out("Konfigurasi selesai. Jalankan launcher.py untuk membuka PILUN.")
    return 0


def main():
    if not pastikan_drive():
        sys.exit(KODE_KELUAR_DRIVE_TIDAK_ADA)
    return jalankan(Path(__file__).resolve().parent)


if __name__ == "__main__":
    raise SystemExit(main())
