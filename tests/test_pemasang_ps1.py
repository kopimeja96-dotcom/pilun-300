"""Tes regresi pemasang PowerShell (Install-PILUN300.ps1).

Latar: uji Windows v0.3.0-uji (2 Des 2026) — pemasangan GAGAL TOTAL di
tahap [3/3] karena PowerShell menolak seluruh skrip saat parse:

    Tulis "robocopy $dari -> $ke: kode $rc"
    Variable reference is not valid. ':' was not followed by a valid
    variable name character. (InvalidVariableReferenceWithDrive)

"$ke:" di dalam string kutip-ganda dibaca sebagai referensi variabel
berkualifikasi drive, padahal maksudnya titik dua biasa sesudah $ke.

Tes ini memastikan kelas galat itu tidak kembali:
- Bila pwsh/PowerShell tersedia, pakai parser ASLI PowerShell
  ([System.Management.Automation.Language.Parser]::ParseFile) —
  nol galat parse = lulus.
- Bila tidak tersedia (VM Linux), pindai teks: setiap kemunculan
  $<nama>: harus berkualifikasi cakupan yang sah (env:, script:,
  global:, local:, private:, variable:). Pola lain = tidak sah.
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

PS1 = Path(__file__).resolve().parent.parent / "installer" / "Install-PILUN300.ps1"

KUALIFIKASI_SAH = {"env", "script", "global", "local", "private", "variable"}
POLA_VAR_KOLON = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*):")


def pindai_teks(teks):
    """Kembalikan daftar (baris, nama) referensi $nama: yang tidak sah."""
    temuan = []
    for cocok in POLA_VAR_KOLON.finditer(teks):
        if cocok.group(1).lower() not in KUALIFIKASI_SAH:
            baris = teks[: cocok.start()].count("\n") + 1
            temuan.append((baris, cocok.group(1)))
    return temuan


def galat_parser_asli():
    """Jalankan parser PowerShell asli bila binary-nya ada.

    Kembalikan None bila tidak ada pwsh/powershell, selain itu daftar
    galat parse (kosong = skrip sah)."""
    exe = shutil.which("pwsh") or shutil.which("powershell")
    if not exe:
        return None
    perintah = (
        "$t=$null;$e=$null;"
        "[System.Management.Automation.Language.Parser]::ParseFile("
        f"'{PS1}', [ref]$t, [ref]$e) | Out-Null;"
        "$e | ForEach-Object { $_.Message }"
    )
    hasil = subprocess.run(
        [exe, "-NoProfile", "-NonInteractive", "-Command", perintah],
        capture_output=True, text=True, timeout=120,
    )
    return [b for b in hasil.stdout.splitlines() if b.strip()]


class TestPemasangPs1(unittest.TestCase):
    def test_berkas_ada(self):
        self.assertTrue(PS1.is_file(), f"tidak ditemukan: {PS1}")

    def test_tidak_ada_referensi_variabel_kolon_tidak_sah(self):
        teks = PS1.read_text(encoding="utf-8-sig")
        temuan = pindai_teks(teks)
        self.assertEqual(
            temuan, [],
            "referensi $nama: tidak sah (kelas InvalidVariableReferenceWithDrive): "
            + ", ".join(f"baris {b} (${n}:)" for b, n in temuan),
        )

    def test_parser_powershell_asli_bila_tersedia(self):
        galat = galat_parser_asli()
        if galat is None:
            self.skipTest("pwsh/powershell tidak tersedia di mesin ini")
        self.assertEqual(galat, [])


if __name__ == "__main__":
    unittest.main()
