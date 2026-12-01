#!/usr/bin/env bash
# bangun-rilis.sh - urutan bangun paket rilis PILUN300 persis seperti
# v0.1.0-uji dibuat (di VM Linux; hasil akhir tetap paket Windows).
# Langkah Inno Setup (Setup_PILUN300.exe) hanya bisa di mesin Windows.
set -euo pipefail
cd "$(dirname "$0")/.."
AKAR=$PWD   # ~/workspace/pilun-300

# 1. Komponen resmi
mkdir -p build-assets
curl -sSL -o build-assets/python-3.14.0-embed-amd64.zip \
  https://www.python.org/ftp/python/3.14.0/python-3.14.0-embed-amd64.zip
curl -sSL -o build-assets/GoogleDriveSetup.exe \
  https://dl.google.com/drive-file-stream/GoogleDriveSetup.exe

# 2. Wheel Windows cp314 dari requirements terkunci
"$AKAR/venv-uji/bin/pip" download -r repo/app/requirements.txt -d build/wheels \
  --platform win_amd64 --python-version 3.14 --implementation cp --only-binary=:all:

# 3. Susun staging dist/PILUN300 (app + python privat + komponen + skrip pasang)
rm -rf dist && mkdir -p dist/PILUN300/runtime/Lib/site-packages dist/PILUN300/komponen
python3 -c "import zipfile; zipfile.ZipFile('build-assets/python-3.14.0-embed-amd64.zip').extractall('dist/PILUN300/runtime')"
for w in build/wheels/*.whl; do
  python3 -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall('dist/PILUN300/runtime/Lib/site-packages')" "$w"
done
# aktifkan site-packages di python embeddable:
#   python314._pth -> tambah 'Lib\site-packages' dan aktifkan 'import site'
cp -r repo/app dist/PILUN300/app
cp repo/installer/Install-PILUN300.ps1 repo/installer/Install-PILUN300.bat dist/PILUN300/
cp build-assets/GoogleDriveSetup.exe dist/PILUN300/komponen/

# 4. ZIP rilis + checksum
cd dist && zip -qr PILUN300-v0.1.0-uji.zip PILUN300 && sha256sum PILUN300-v0.1.0-uji.zip
