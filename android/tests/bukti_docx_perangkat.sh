#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
OUT="$ROOT/build/bukti-docx"
APK="app/build/outputs/apk/debug/app-debug.apk"
APK_TES="app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk"
mkdir -p "$OUT"
test -s "$APK"
test -s "$APK_TES"
command -v adb >/dev/null
command -v python >/dev/null

adb wait-for-device
for _ in $(seq 1 90); do
  [[ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == "1" ]] && break
  sleep 2
done
[[ "$(adb shell getprop sys.boot_completed | tr -d '\r')" == "1" ]]

PENANDA="PILUN-DOCX-$(date -u +%Y%m%dT%H%M%SZ)-$(cat /proc/sys/kernel/random/uuid)"
printf '%s\n' "$PENANDA" > "$OUT/penanda.txt"
adb shell getprop ro.product.cpu.abi > "$OUT/abi.txt"
adb shell getprop ro.build.version.sdk > "$OUT/api.txt"
printf '%s\n' "${GITHUB_SHA:-lokal}" > "$OUT/commit-sumber.txt"

adb install -r "$APK" >/dev/null
adb install -r "$APK_TES" >/dev/null
adb shell am instrument -w -r \
  -e penanda "$PENANDA" \
  -e class id.pilun.app.DocxAndroidTest#pythonMembuatDocxDiPenyimpananAplikasi \
  id.pilun.app.test/androidx.test.runner.AndroidJUnitRunner \
  | tee "$OUT/instrumentasi.txt"
grep -Eq '^OK \(1 test\)' "$OUT/instrumentasi.txt"

adb exec-out run-as id.pilun.app cat files/bukti-fitur-3.docx \
  > "$OUT/bukti-fitur-3.docx"
test -s "$OUT/bukti-fitur-3.docx"
python - "$OUT/bukti-fitur-3.docx" "$PENANDA" <<'PY'
import sys
from docx import Document

dokumen = Document(sys.argv[1])
teks = [p.text for p in dokumen.paragraphs]
assert teks == ["Bukti DOCX PILUN", sys.argv[2]], teks
PY
(cd "$OUT" && sha256sum bukti-fitur-3.docx > SHA256SUMS)
printf 'BUKTI DOCX PERANGKAT LULUS: %s\n' "$PENANDA"

# Fitur 4 irisan 2: brankas kredensial (Keystore asli) pada perangkat yang sama.
# Skrip bukti provisioning khusus menyusul di irisan 4; di sini buktinya
# adalah ringkasan instrumentasi tersimpan.
adb shell am instrument -w -r \
  -e class id.pilun.app.BrankasKredensialTest \
  id.pilun.app.test/androidx.test.runner.AndroidJUnitRunner \
  | tee "$OUT/instrumentasi-brankas.txt"
grep -Eq '^OK \(6 tests\)' "$OUT/instrumentasi-brankas.txt"
printf 'BUKTI BRANKAS PERANGKAT LULUS\n'

# Fitur 4 irisan 3: alur UI provisioning lewat provider fixture.
# Probe pendaftaran provider: authority fixture WAJIB terdaftar pada paket
# aplikasi debug (Run 39 membuktikan deklarasi manifes androidTest tidak
# terdaftar — "No content provider"). Gagal di sini, bukan di tengah tes.
adb shell dumpsys package id.pilun.app | grep -F 'id.pilun.app.uji' \
  | tee "$OUT/provider-terdaftar.txt"
  test -s "$OUT/provider-terdaftar.txt"
  
adb shell am instrument -w -r \
  -e class id.pilun.app.ProvisioningUiTest \
  id.pilun.app.test/androidx.test.runner.AndroidJUnitRunner \
  | tee "$OUT/instrumentasi-provisioning.txt"
grep -Eq '^OK \(4 tests\)' "$OUT/instrumentasi-provisioning.txt"
printf 'BUKTI UI PROVISIONING PERANGKAT LULUS\n'

# Fitur 4 irisan 4: restart dua proses — impor, force-stop, baca kembali.
# Bukti provisioning dikumpulkan terpisah sesuai allowlist Astra.
OUTP="$ROOT/build/bukti-provisioning"
mkdir -p "$OUTP"
printf '%s\n' "${GITHUB_SHA:-lokal}" > "$OUTP/commit-sumber.txt"
cp "$OUT/api.txt" "$OUTP/api.txt"
cp "$OUT/abi.txt" "$OUTP/abi.txt"

adb shell am instrument -w -r \
  -e class id.pilun.app.ProvisioningRestartTahap1Test \
  id.pilun.app.test/androidx.test.runner.AndroidJUnitRunner \
  | tee "$OUTP/instrumentasi-restart-1.txt"
grep -Eq '^OK \(1 test\)' "$OUTP/instrumentasi-restart-1.txt"

adb shell am force-stop id.pilun.app

adb shell am instrument -w -r \
  -e class id.pilun.app.ProvisioningRestartTahap2Test \
  id.pilun.app.test/androidx.test.runner.AndroidJUnitRunner \
  | tee "$OUTP/instrumentasi-restart-2.txt"
grep -Eq '^OK \(1 test\)' "$OUTP/instrumentasi-restart-2.txt"

adb exec-out run-as id.pilun.app cat files/digest-restart-1.txt \
  | tr -d '\r' > "$OUTP/digest-tahap1.txt"
adb exec-out run-as id.pilun.app cat files/digest-restart-2.txt \
  | tr -d '\r' > "$OUTP/digest-tahap2.txt"
test -s "$OUTP/digest-tahap1.txt"
cmp "$OUTP/digest-tahap1.txt" "$OUTP/digest-tahap2.txt"
{
  printf 'restart: OK (1 test) + force-stop + OK (1 test)\n'
  printf 'digest sama: %s\n' "$(cat "$OUTP/digest-tahap1.txt")"
  printf 'envelope di noBackupFilesDir: ya (dijamin jalur direktori tahap 1)\n'
} > "$OUTP/ringkasan.txt"
(cd "$OUTP" && sha256sum commit-sumber.txt api.txt abi.txt \
  digest-tahap1.txt digest-tahap2.txt ringkasan.txt > SHA256SUMS)
printf 'BUKTI PROVISIONING RESTART LULUS\n'
