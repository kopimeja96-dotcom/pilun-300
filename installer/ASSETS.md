# Aset Bangun Pihak Ketiga

Aset berikut tidak disimpan di repo. Unduh sebelum membangun installer, lalu cocokkan SHA-256-nya. Hash di bawah diukur pada berkas yang dipakai untuk rilis v0.1.0-uji (diukur 2026-12-02).

| Berkas | Versi | Ukuran (byte) | SHA-256 | Sumber resmi |
|---|---|---|---|---|
| python-3.14.0-embed-amd64.zip | Python 3.14.0 embeddable (Windows x64) | 11.994.671 | 8d4d3590c10449d78aa4375f534e6d5f3027d67fdc362dd1a882279db6f90fdf | https://www.python.org/ftp/python/3.14.0/python-3.14.0-embed-amd64.zip |
| GoogleDriveSetup.exe | Google Drive for desktop 134.0.1.0 | 280.797.848 | 2e723b70b0f6693fb4c9b5e63dc1f484e4874f5a8cbdd2c28c5c392517f95f8e | https://dl.google.com/drive-file-stream/GoogleDriveSetup.exe |
| go1.27.4.linux-amd64.tar.gz | Go 1.27.4 (toolchain untuk sfx/) | 70.680.823 | 7226736c2339719cda28fbf3a54d71aa63bcefe376e98cef00034268dab24840 | https://go.dev/dl/go1.27.4.linux-amd64.tar.gz |

Catatan:
- Python embed dan Go memakai URL berversi, jadi unduhan ulang seharusnya menghasilkan hash yang sama. Go juga mencantumkan SHA-256 resmi di https://go.dev/dl/.
- GoogleDriveSetup.exe memakai URL tanpa versi, dan Google selalu menyajikan rilis terbaru. Unduhan ulang hampir pasti menghasilkan hash lain. Salinan persis 134.0.1.0 tersedia di dalam installer aset rilis GitHub v0.1.0-uji.
- Verifikasi: sha256sum -c dengan baris "<hash>  <nama-berkas>".
