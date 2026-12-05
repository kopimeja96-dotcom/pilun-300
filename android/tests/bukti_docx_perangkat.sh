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
adb shell am instrument -w -r \
  -e class id.pilun.app.ProvisioningUiTest \
  id.pilun.app.test/androidx.test.runner.AndroidJUnitRunner \
  | tee "$OUT/instrumentasi-provisioning.txt"
grep -Eq '^OK \(4 tests\)' "$OUT/instrumentasi-provisioning.txt"
printf 'BUKTI UI PROVISIONING PERANGKAT LULUS\n'
