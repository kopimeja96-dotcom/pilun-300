#!/usr/bin/env bash
# bangun-rilis.sh - urutan bangun paket rilis PILUN300 v0.2 (di VM Linux;
# hasil akhir tetap paket Windows). Keluaran: dist/Setup_PILUN300.exe
# (stub SFX Go + ZIP payload di ekornya).
# Sejak v0.2 Google Drive for Desktop TIDAK dibundel: ia diunduh saat
# pemasangan oleh Install-PILUN300.ps1. Skrip ini GAGAL bila Drive ikut
# masuk paket atau bila berkas akhir lebih dari 60 MB.
set -euo pipefail
cd "$(dirname "$0")/.."
AKAR=$PWD   # ~/workspace/pilun-300
GO=${GO:-go}

# 1. Komponen resmi (hanya Python privat; Drive tidak diunduh di sini)
mkdir -p build-assets
curl -sSL -o build-assets/python-3.14.0-embed-amd64.zip \
  https://www.python.org/ftp/python/3.14.0/python-3.14.0-embed-amd64.zip

# 2. Wheel Windows cp314 dari requirements terkunci.
# build/wheels DIBERSIHKAN dulu: wheel sisa bangun lama (mis. paket yang
# sudah dibuang dari requirements) tidak boleh ikut masuk payload.
rm -rf build/wheels
"$AKAR/venv-uji/bin/pip" download -r repo/app/requirements.txt -d build/wheels \
  --platform win_amd64 --python-version 3.14 --implementation cp --only-binary=:all:

# 3. Susun staging dist/PILUN300 (app + python privat + skrip pasang)
rm -rf dist && mkdir -p dist/PILUN300/runtime/Lib/site-packages
python3 -c "import zipfile; zipfile.ZipFile('build-assets/python-3.14.0-embed-amd64.zip').extractall('dist/PILUN300/runtime')"
for w in build/wheels/*.whl; do
  python3 -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall('dist/PILUN300/runtime/Lib/site-packages')" "$w"
done
# aktifkan site-packages di python embeddable:
#   python314._pth -> tambah 'Lib\site-packages' dan aktifkan 'import site'
python3 - <<'PYEOF'
from pathlib import Path
p = Path('dist/PILUN300/runtime/python314._pth')
baris = p.read_text(encoding='utf-8').splitlines()
keluar = []
for b in baris:
    if b.strip() == '#import site':
        keluar.append('import site')
    else:
        keluar.append(b)
if 'Lib\\site-packages' not in keluar:
    keluar.append('Lib\\site-packages')
p.write_text('\n'.join(keluar) + '\n', encoding='utf-8')
print('python314._pth:', keluar)
PYEOF
# pengaman: build GAGAL bila aktivasi _pth di atas hilang/berubah
grep -qx 'Lib\\site-packages' dist/PILUN300/runtime/python314._pth && grep -qx 'import site' dist/PILUN300/runtime/python314._pth || { echo "BANGUN GAGAL: python314._pth tidak memuat 'Lib\site-packages' + 'import site' aktif." >&2; exit 1; }
cp -r repo/app dist/PILUN300/app
cp repo/installer/Install-PILUN300.ps1 repo/installer/Install-PILUN300.bat dist/PILUN300/

# 4. ZIP payload + rem isi: Drive TIDAK boleh ada di dalam paket
cd dist && zip -qr PILUN300-v0.2.0.zip PILUN300 && cd ..
if unzip -l dist/PILUN300-v0.2.0.zip | grep -qi googledrivesetup; then
  echo "BANGUN GAGAL: GoogleDriveSetup ada di dalam paket (v0.2 tidak membundel Drive)." >&2
  exit 1
fi

# 5. Stub SFX Go + rakit satu berkas Setup_PILUN300.exe
(cd sfx && GOOS=windows GOARCH=amd64 "$GO" build -o ../dist/stub.exe .)
cat dist/stub.exe dist/PILUN300-v0.2.0.zip > dist/Setup_PILUN300.exe

# 6. Rem ukuran + checksum
UKURAN=$(stat -c%s dist/Setup_PILUN300.exe)
echo "Setup_PILUN300.exe: $UKURAN byte"
if [ "$UKURAN" -gt 62914560 ]; then
  echo "BANGUN GAGAL: Setup_PILUN300.exe lebih dari 60 MB - tanda Drive ikut terbundel." >&2
  exit 1
fi
sha256sum dist/Setup_PILUN300.exe
