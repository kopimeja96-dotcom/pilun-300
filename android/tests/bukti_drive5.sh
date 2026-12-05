#!/usr/bin/env bash
set -euo pipefail
set +x
umask 077

repo="$(git rev-parse --show-toplevel)"
t="$repo/android/tests"
: "${RUNNER_TEMP:?harus berjalan di runner bukti}"
py="${PILUN_F5_PYTHON:-python3.11}"
work="$(mktemp -d "$RUNNER_TEMP/pilun-drive5.XXXXXXXX")"
dest="$RUNNER_TEMP/pilun-fitur5-bukti"
pkg=id.pilun.app

# Jangan meninggalkan artefak run sebelumnya yang dapat disalahunggah.
[[ ! -e "$dest" ]] || { echo 'Direktori bukti sudah ada'; exit 1; }
[[ "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" == 1 ]]
[[ "$(adb shell getprop ro.build.version.sdk | tr -d '\r')" == 29 ]]

# Emulator CI AOSP/google_apis yang mendukung adb root; gagal tertutup bila
# runner memakai image Play Store atau tidak dapat menerapkan isolasi.
adb root >/dev/null
adb wait-for-device
[[ "$(adb shell id -u | tr -d '\r')" == 0 ]]
uid="$(adb shell cmd package list packages -U "$pkg" | tr -d '\r' |
  awk '$1=="package:id.pilun.app" {sub("uid:", "", $2); print $2}')"
[[ "$uid" =~ ^[0-9]+$ ]]

v4=0
v6=0
cleanup() {
  if [[ "$v4" == 1 ]]; then
    adb shell iptables -D OUTPUT -m owner --uid-owner "$uid" '!' -o lo -j REJECT >/dev/null || :
  fi
  if [[ "$v6" == 1 ]]; then
    adb shell ip6tables -D OUTPUT -m owner --uid-owner "$uid" '!' -o lo -j REJECT >/dev/null || :
  fi
  rm -rf -- "$work"
}
trap cleanup EXIT
adb shell iptables -I OUTPUT 1 -m owner --uid-owner "$uid" '!' -o lo -j REJECT
v4=1
adb shell ip6tables -I OUTPUT 1 -m owner --uid-owner "$uid" '!' -o lo -j REJECT
v6=1

"$py" -m unittest discover -s "$t" -p test_fitur5_evidence.py
"$py" "$t/run_drive5_device.py" "$work/device.json"
"$py" "$t/drive5_evidence.py" "$work/device.json" "$work/bundle"
mv -- "$work/bundle" "$dest"
echo 'Gerbang penerimaan Drive Fitur 5 lulus.'
