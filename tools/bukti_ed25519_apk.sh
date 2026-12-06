#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/bukti-ci/ed25519-apk"
RESULTS="$ROOT/android/app/build/outputs/androidTest-results/connected"
REPORTS="$ROOT/android/app/build/reports/androidTests/connected"
TEST_CLASS="id.pilun.app.Ed25519ApkTest"

# Keluaran khusus tahap ini dibersihkan agar tidak memakai bukti lama.
mkdir -p "$OUT"
rm -f "$OUT/gradle.txt" "$OUT/runtime.txt" "$OUT/logcat.txt"
rm -f "$OUT/ed25519-report-log.txt" "$OUT/xml-validation.txt"

collect() {
    local rc=$?
    trap - EXIT
    {
        echo "exit_code=$rc"
        echo "commit=$(git -C "$ROOT" rev-parse HEAD)"
        echo "utc=$(date -u +%FT%TZ)"
        echo "test_class=$TEST_CLASS"
        adb devices -l || true
        adb shell getprop ro.product.cpu.abi || true
        adb shell getprop ro.build.version.sdk || true
    } > "$OUT/runtime.txt" 2>&1
    adb logcat -d -v threadtime \
             "$OUT/logcat.txt" 2>&1 || true
    adb logcat -d -v brief -s PILUN_ED25519:I '*:S' \
             "$OUT/ed25519-report-log.txt" 2>&1 || true
    exit "$rc"
}
trap collect EXIT

cd "$ROOT/android"
command -v adb >/dev/null
command -v python3 >/dev/null

# Tepat satu target aktif: hindari pengujian perangkat yang tidak dimaksud.
DEVICES="$(adb devices)"
DEVICE_COUNT="$(printf '%s\n' "$DEVICES" \
    | awk 'NR > 1 && $2 == "device" {n++} END {print n+0}')"
if [[ "$DEVICE_COUNT" != "1" ]]; then
    echo "FAIL: wajib tepat satu target adb aktif; ditemukan $DEVICE_COUNT" >&2
    exit 1
fi

adb wait-for-device
adb logcat -c

# XML/HTML lama tidak boleh menjadi bukti eksekusi ini.
rm -rf "$RESULTS" "$REPORTS"

# pipefail mempertahankan kegagalan Gradle meskipun keluaran memakai tee.
bash ./gradlew \
    :app:assembleDebug \
    :app:assembleDebugAndroidTest \
    :app:connectedDebugAndroidTest \
    "-Pandroid.testInstrumentationRunnerArguments.class=$TEST_CLASS" \
    --stacktrace --console=plain \
    2>&1 | tee "$OUT/gradle.txt"

# Python host HANYA memeriksa XML; kriptografi diuji di runtime APK.
python3 - "$RESULTS" "$TEST_CLASS" <<'PY' \
    2>&1 | tee "$OUT/xml-validation.txt"
import pathlib
import sys
import xml.etree.ElementTree as ET

root = pathlib.Path(sys.argv[1])
test_class = sys.argv[2]
test_name = "verifikasiEd25519DalamApk"
cases = []

for path in sorted(root.rglob("*.xml")):
    tree = ET.parse(path)
    for case in tree.iter("testcase"):
        if (
            case.get("classname") == test_class
            and case.get("name") == test_name
        ):
            cases.append((path, case))

if not cases:
    raise SystemExit("FAIL: test APK terpilih tidak ditemukan dalam XML")

for path, case in cases:
    if any(
        case.find(tag) is not None
        for tag in ("failure", "error", "skipped")
    ):
        raise SystemExit("FAIL: test APK gagal/dilewati dalam " + str(path))

print("PASS: instrumentation Ed25519 APK tercatat dalam XML")
print("test=" + test_class + "." + test_name)
print("jumlah_catatan=" + str(len(cases)))
for path, _ in cases:
    print("xml=" + str(path))
PY
