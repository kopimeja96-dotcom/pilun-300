#!/usr/bin/env bash
set -euo pipefail
chmod +x ./gradlew
./gradlew --version

DIAG=build/diagnostik-gradle
mkdir -p "$DIAG"

if ./gradlew --console=plain --info --stacktrace :app:assembleDebug \
  2>&1 | tee "$DIAG/build-1.log"; then
  exit 0
fi

if ! grep -Fq \
  "Plugin [id: 'com.chaquo.python', version: '16.1.0', apply: false] was not found" \
  "$DIAG/build-1.log"; then
  echo "::error::Build gagal di luar kasus resolusi plugin Run #13; tidak diulang."
  exit 1
fi

probe() {
  local nama="$1" url="$2" rc=0
  curl --silent --show-error --location --fail \
    --connect-timeout 5 --max-time 20 \
    --output "$DIAG/$nama.pom" \
    --write-out "$nama HTTP=%{http_code} redirects=%{num_redirects} waktu=%{time_total}s\n" \
    "$url" >> "$DIAG/probe.txt" 2>&1 || rc=$?
  printf '%s curl_exit=%s\n' "$nama" "$rc" >> "$DIAG/probe.txt"
}

MARKER='com/chaquo/python/com.chaquo.python.gradle.plugin/16.1.0/com.chaquo.python.gradle.plugin-16.1.0.pom'
IMPL='com/chaquo/python/gradle/16.1.0/gradle-16.1.0.pom'
probe central-marker "https://repo.maven.apache.org/maven2/$MARKER"
probe portal-marker "https://plugins.gradle.org/m2/$MARKER"
probe central-implementasi "https://repo.maven.apache.org/maven2/$IMPL"
cat "$DIAG/probe.txt"
echo "::warning::Resolusi Chaquopy 16.1.0 gagal; ulang satu kali dengan metadata disegarkan."
sleep 20
./gradlew --console=plain --info --stacktrace --refresh-dependencies \
  :app:assembleDebug 2>&1 | tee "$DIAG/build-2.log"
