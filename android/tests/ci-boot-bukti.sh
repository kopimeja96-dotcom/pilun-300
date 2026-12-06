#!/usr/bin/env bash
set -euo pipefail
export PATH="$ANDROID_HOME/platform-tools:$PATH"
export ANDROID_SERIAL=emulator-5554
DIAG=build/diagnostik-emulator
OUT=build/bukti-docx
EMU="$ANDROID_HOME/emulator/emulator"
: "${ANDROID_AVD_HOME:?Lokasi AVD tidak diwariskan dari langkah persiapan}"
printf 'ANDROID_AVD_HOME=%s\n' "$ANDROID_AVD_HOME" \
  | tee "$DIAG/avd-lokasi-boot.txt"
"$EMU" -list-avds > "$DIAG/avd-list-sebelum-boot.txt"
cat "$DIAG/avd-list-sebelum-boot.txt"
if ! grep -Fxq 'pilun_docx_api29' "$DIAG/avd-list-sebelum-boot.txt"; then
  echo "::error::Langkah boot tidak melihat AVD yang sudah diverifikasi pada langkah persiapan."
  exit 1
fi
adb start-server

"$RUNNER_TEMP/pilun-dengan-kvm" "$EMU" \
  -avd pilun_docx_api29 -port 5554 -accel on \
  -no-window -no-audio -no-snapshot -no-boot-anim \
  -gpu swiftshader > "$DIAG/emulator.log" 2>&1 &
PID_EMU=$!

bersihkan() {
  rc=$?
  trap - EXIT
  set +e
  if (( rc != 0 )); then
    adb devices -l > "$DIAG/adb-devices.txt" 2>&1
    timeout 8 adb -s "$ANDROID_SERIAL" logcat -d -t 300 \
      > "$DIAG/logcat-akhir.txt" 2>&1
    tail -80 "$DIAG/emulator.log"
  fi
  kill "$PID_EMU" 2>/dev/null || true
  exit "$rc"
}
trap bersihkan EXIT

deadline=$((SECONDS + 300))
siap=false
while (( SECONDS < deadline )); do
  if ! kill -0 "$PID_EMU" 2>/dev/null; then
    echo "::error::Proses emulator mati sebelum boot; lihat emulator.log."
    exit 1
  fi
  boot="$(timeout 4 adb -s "$ANDROID_SERIAL" shell getprop sys.boot_completed \
    2>/dev/null | tr -d '\r' || true)"
  if [[ "$boot" == 1 ]]; then
    siap=true
    break
  fi
  sleep 2
done
if [[ "$siap" != true ]]; then
  echo "::error::Proses emulator hidup tetapi Android belum selesai boot dalam 300 detik."
  exit 1
fi

bash tests/bukti_docx_perangkat.sh
bash tests/bukti_drive5.sh
bash tests/feature6-network.sh acceptance
# TAHAP 5: sisipkan pemanggilan feature7-auth.sh acceptance di sini.
# TAHAP 0: belum ada pemanggilan F7; rantai penerimaan tetap Fitur 1-6.
grep -Fx x86_64 "$OUT/abi.txt"
grep -Fx 29 "$OUT/api.txt"
printf '%s\n' "$GITHUB_SHA" > "$OUT/commit-sumber.txt"
