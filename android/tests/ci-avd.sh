#!/usr/bin/env bash
set -euo pipefail
mode=${1:-avd}
case "$mode" in
avd)
  : "${ANDROID_HOME:?SDK runner tidak ditemukan}"
  OUT=build/diagnostik-emulator
  TOOLS="$ANDROID_HOME/cmdline-tools/latest/bin"
  IMAGE='system-images;android-29;google_apis;x86_64'
  EMU="$ANDROID_HOME/emulator/emulator"
  mkdir -p "$OUT"

  "$TOOLS/sdkmanager" 'platform-tools' 'emulator' "$IMAGE"

  sudo apt-get update
  sudo apt-get install -y --no-install-recommends libpulse0:amd64
  dpkg-query -W -f='${Package}:${Architecture} ${Version}\n' \
    libpulse0:amd64 | tee "$OUT/libpulse-paket.txt"

  "$EMU" -version 2>&1 | tee "$OUT/emulator-version.txt"
  "$RUNNER_TEMP/pilun-dengan-kvm" "$EMU" -accel-check \
    2>&1 | tee "$OUT/accel-check.txt"

  AVD_NAME=pilun_docx_api29
  export ANDROID_AVD_HOME="$RUNNER_TEMP/pilun-avd"
  mkdir -p "$ANDROID_AVD_HOME"

  printf 'ANDROID_AVD_HOME=%s\n' "$ANDROID_AVD_HOME" >> "$GITHUB_ENV"

  "$TOOLS/avdmanager" create avd --force \
    --name "$AVD_NAME" --package "$IMAGE" --device pixel \
    --path "$ANDROID_AVD_HOME/$AVD_NAME.avd" <<< no

  {
    printf 'ANDROID_AVD_HOME=%s\n' "$ANDROID_AVD_HOME"
    ls -la "$ANDROID_AVD_HOME"
    if [[ -f "$ANDROID_AVD_HOME/$AVD_NAME.ini" ]]; then
      cat "$ANDROID_AVD_HOME/$AVD_NAME.ini"
    fi
  } | tee "$OUT/avd-lokasi.txt"

  "$EMU" -list-avds > "$OUT/avd-list-setelah-create.txt"
  cat "$OUT/avd-list-setelah-create.txt"

  if [[ ! -s "$ANDROID_AVD_HOME/$AVD_NAME.ini" || \
      ! -s "$ANDROID_AVD_HOME/$AVD_NAME.avd/config.ini" ]]; then
    echo "::error::avdmanager selesai, tetapi indeks .ini atau config.ini tidak ada di lokasi yang ditentukan."
    exit 1
  fi
  if ! grep -Fxq "$AVD_NAME" "$OUT/avd-list-setelah-create.txt"; then
    echo "::error::Berkas AVD ada, tetapi emulator -list-avds tidak mengenali $AVD_NAME."
    exit 1
  fi

  python -m pip install 'python-docx==1.2.0' 'lxml==5.3.0'
  ;;
drive5)
  python3.11 -m venv "$RUNNER_TEMP/pilun-drive5-venv"
  "$RUNNER_TEMP/pilun-drive5-venv/bin/python" -m pip install 'cryptography==44.0.3'
  echo "PILUN_F5_PYTHON=$RUNNER_TEMP/pilun-drive5-venv/bin/python" >> "$GITHUB_ENV"
  ;;
*)
  echo "Pemakaian: bash tests/ci-avd.sh {avd|drive5}" >&2
  exit 2
  ;;
esac
