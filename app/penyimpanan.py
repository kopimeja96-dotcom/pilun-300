"""Kontrak baca byte PILUN dan adapter untuk folder lokal laptop."""
from pathlib import Path, PureWindowsPath
from typing import Protocol, Union

import pengaturan


class Pembaca(Protocol):
    """Pembaca satu area. Nama berkas relatif memakai pemisah '/'."""

    def baca(self, relatif: str) -> bytes:
        """Baca byte terbaru; berkas yang tidak ada memicu FileNotFoundError."""
        ...


class PembacaLokal:
    """Pembaca tanpa cache. Pembuatan adapter tidak membuat direktori."""

    def __init__(self, akar: Union[str, Path]):
        self._akar = Path(akar).resolve()

    @classmethod
    def dari_pengaturan(cls, area: str) -> "PembacaLokal":
        """Pakai resolusi konfigurasi laptop yang sudah ada di pengaturan."""
        direktori = {
            "perkara": pengaturan.perkara_dir,
            "config": pengaturan.config_dir,
            "templates": pengaturan.templates_dir,
        }
        if area not in direktori:
            raise ValueError("Area penyimpanan tidak dikenal: " + str(area))
        return cls(direktori[area]())

    def baca(self, relatif: str) -> bytes:
        """Baca langsung dari disk tanpa mengubah berkas atau folder."""
        bagian = relatif.split("/")
        if (
            "\\" in relatif
            or "\x00" in relatif
            or any(b in ("", ".", "..") or PureWindowsPath(b).drive for b in bagian)
        ):
            raise ValueError("Nama berkas harus relatif terhadap area penyimpanan")

        # Periksa tujuan sesudah resolusi agar tautan ke luar akar ikut ditolak.
        tujuan = self._akar.joinpath(*bagian).resolve()
        try:
            tujuan.relative_to(self._akar)
        except ValueError:
            raise ValueError("Tujuan berkas berada di luar area penyimpanan") from None

        return tujuan.read_bytes()
