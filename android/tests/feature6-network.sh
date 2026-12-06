#!/usr/bin/env bash
set -euo pipefail
mode=${1:-acceptance}
case "$mode" in preflight|acceptance) ;; *) exit 2 ;; esac
stage=setup
mark() { stage=$1; printf 'F6 mode=%s stage=%s\n' "$mode" "$stage"; }
mark setup
cd "$(dirname "$0")/.."
out=build/bukti-fitur6
xml="$out/feature6-test-results/device.xml"
json="$out/feature6-network-transitions.json"
summary="$out/feature6-summary.txt"
mkdir -p "$(dirname "$xml")"
tmp=$(mktemp -d)
nonce=$(tr -d '-' < /proc/sys/kernel/random/uuid)
pre=preflight_online; cold=cold_start_offline; session=session_disconnect_recover
pkg= runner= pid= sc= wifi= data=
touchradio=0; restored=NOT_REQUIRED; reason=NONE; ui=NOT_RUN; flight=NOT_RUN
last_instrument=NONE; last_rc=NONE; signature=NONE; count=absent
work="files/f6-$nonce"
diag="$PWD/build/diagnostik-fitur6/$mode-$nonce"
mkdir -p "$diag"
printf 'commit=%s\nmode=%s\nnonce=%s\n' \
  "${GITHUB_SHA:-lokal}" "$mode" "$nonce" > "$diag/context.txt"
a() { timeout 8 adb -s "$ANDROID_SERIAL" "$@"; }
shv() { a shell "$@" | tr -d '\r'; }
radio() {
  case "$(shv settings get global "$1")" in
    1) echo enable ;; 0) echo disable ;; *) return 1 ;;
  esac
}
restore() {
  (( touchradio )) || return 0
  restored=FAILED
  a shell svc wifi "$wifi" >/dev/null || return 1
  a shell svc data "$data" >/dev/null || return 1
  for _ in {1..12}; do
    if [[ $(radio wifi_on) == "$wifi" && $(radio mobile_data) == "$data" ]]; then
      restored=PASS; touchradio=0; return 0
    fi
    sleep .25
  done
  return 1
}
off() {
  touchradio=1
  mark "$1.wifi_disable"; a shell svc wifi disable >/dev/null
  mark "$1.data_disable"; a shell svc data disable >/dev/null
}
collect() {
  [[ -n $sc && -n $pkg ]] || return 0
  a exec-out run-as "$pkg" cat "$work/$sc/events.json" > "$tmp/new" || return 1
  python -c 'import json,sys; assert isinstance(json.load(open(sys.argv[1])),list)' \
    "$tmp/new" || return 1
  mv "$tmp/new" "$tmp/$sc.json"
}
# Klasifikasi hanya untuk diagnosis. Putusan tetap memakai dua grep asli + rc nol.
inspect() {
  local parsed="$tmp/parsed"
  last_instrument=$1; last_rc=$2; signature=NO_VERDICT; count=absent
  tr -d '\r' < "$3" > "$parsed" || return 1
  count=$(sed -nE 's/^OK \(([0-9]+) tests?\)$/\1/p' "$parsed" | sed -n '1p')
  if [[ -z $count ]]; then
    count=$(sed -nE 's/^Tests run: ([0-9]+),.*$/\1/p' "$parsed" | sed -n '1p')
  fi
  count=${count:-absent}
  if grep -Eq 'Process crashed|shortMsg=' "$parsed"; then signature=PROCESS_FAILURE
  elif grep -Fq 'INSTRUMENTATION_FAILED' "$parsed"; then signature=INSTRUMENTATION_FAILED
  elif grep -Fq 'FAILURES!!!' "$parsed"; then signature=JUNIT_FAILURE
  elif grep -Fxq 'OK (1 test)' "$parsed"; then signature=EXACT_PASS
  elif [[ $count != absent ]]; then signature=UNEXPECTED_JUNIT_RESULT
  fi
  printf 'F6 instrument=%s adb_rc=%s signature=%s count=%s expected=1\n' \
    "$last_instrument" "$last_rc" "$signature" "$count"
  printf 'instrument=%s\nadb_rc=%s\nsignature=%s\ncount=%s\n' \
    "$last_instrument" "$last_rc" "$signature" "$count" \
    > "$diag/$last_instrument.result.txt" ||
    printf 'F6 diagnostic result_write=FAILED instrument=%s\n' \
      "$last_instrument" >&2
  [[ $last_rc == 0 ]] && grep -Fxq 'OK (1 test)' "$parsed" &&
    ! grep -Eq 'FAILURES!!!|INSTRUMENTATION_FAILED|Process crashed|shortMsg=' "$parsed"
}
reap_device() {
  local rc=0
  wait "$pid" || rc=$?
  pid=
  inspect "$sc" "$rc" "$diag/$sc.instrumentation.txt"
}
finish() {
  local rc=$? f
  trap - EXIT INT TERM
  set +e
  printf 'F6 finalize stage=%s body_rc=%s\n' "$stage" "$rc"
  printf 'stage=%s\nbody_rc=%s\nreason=%s\n' "$stage" "$rc" "$reason" \
    > "$diag/host-body.txt" ||
    printf 'F6 diagnostic host_body_write=FAILED\n' >&2
  if [[ -n $pid ]]; then reap_device || rc=1; fi
  if [[ -n $sc ]]; then
    collect || { printf 'F6 finalize journal=unavailable scenario=%s\n' "$sc"; rc=1; }
  fi
  restore || { printf 'F6 finalize radio_restore=FAILED\n'; rc=1; }
  if [[ -n $pkg ]]; then
    a shell run-as "$pkg" rm -rf "$work" >/dev/null ||
      { printf 'F6 finalize device_cleanup=FAILED\n'; rc=1; }
  fi
  printf 'F6 finalize report stage=%s radio_restore=%s input_rc=%s\n' "$stage" "$restored" "$rc"
  python tests/feature6-report.py "$out" "$tmp" "$mode" "$rc" "$stage" "$reason" \
    "$restored" "$ui" "$flight" "$sc" "$last_instrument" "$last_rc" "$signature" "$count" \
  || rc=1
  if [[ $mode == acceptance && $rc == 0 ]]; then
    for f in "$json" "$out/feature6-cold-offline.png" "$out/feature6-session-blocked.png" \
             "$out/feature6-recovered-fixture.png" "$summary" "$xml"; do
      printf 'F6 verify_file=%s\n' "${f##*/}"
      [[ -s $f ]] || { printf 'F6 missing_or_empty=%s\n' "${f##*/}"; rc=1; }
    done
  fi
  printf 'stage=%s\nfinal_rc=%s\nradio_restore=%s\nreason=%s\n' \
    "$stage" "$rc" "$restored" "$reason" > "$diag/host-final.txt" ||
    printf 'F6 diagnostic host_final_write=FAILED\n' >&2
  rm -rf "$tmp"
  printf 'F6 end mode=%s stage=%s rc=%s\n' "$mode" "$stage" "$rc"
  exit "$rc"
}
trap finish EXIT
trap 'reason=INTERRUPTED; exit 130' INT
trap 'reason=TERMINATED; exit 143' TERM

mark output.reset
rm -f "$out"/feature6-{cold-offline,session-blocked,recovered-fixture}.png
rm -f "$out"/{preflight,acceptance}.txt
if [[ $mode == preflight ]]; then
  rm -f "$json" "$summary" "$xml"
else
  mark verify_preflight.mode; grep -Fxq 'mode=preflight' "$summary"
  mark verify_preflight.result; grep -Fxq 'result=PASS' "$summary"
  mark verify_preflight.commit; grep -Fxq "commit=${GITHUB_SHA:-lokal}" "$summary"
  mark verify_preflight.copy_json; cp "$json" "$tmp/candidate.json"
  mark verify_preflight.validate_json
  python - "$tmp/candidate.json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1])); e,=d["events"]
assert d["schemaVersion"]==1 and e["scenario"]=="preflight_online"
assert e["phase"]=="validated_before_regression" and e["result"]=="PASS"
assert e["gate"] is None and e["defaultPresent"] and e["internet"] and e["validated"]
assert not e["captivePortal"]
PY
  mv "$tmp/candidate.json" "$tmp/prior.json"
fi
mark verify_device.serial; [[ ${ANDROID_SERIAL:-} == emulator-5554 ]]
mark verify_device.api; [[ $(shv getprop ro.build.version.sdk) == 29 ]]
mark verify_device.abi; [[ $(shv getprop ro.product.cpu.abi) == x86_64 ]]
mark verify_device.qemu
[[ $(shv getprop ro.kernel.qemu) == 1 || $(shv getprop ro.boot.qemu) == 1 ]]
mark verify_device.runner_query
shv pm list instrumentation > "$tmp/runners"
mark verify_device.runner_count
mapfile -t rows < <(grep -E '^instrumentation:[^ ]+ \(target=id\.pilun\.app(\.[[:alnum:]_]+)*\)$' "$tmp/runners")
printf 'F6 matching_runners=%s expected=1\n' "${#rows[@]}"
[[ ${#rows[@]} == 1 ]]
runner=${rows[0]#instrumentation:}; runner=${runner%% *}
pkg=${rows[0]##*target=}; pkg=${pkg%)}
start() {
  sc=$1; mark "$sc.start"
  timeout 250 adb -s "$ANDROID_SERIAL" shell am instrument -w \
    -e class 'id.pilun.app.NetworkGateDeviceAcceptanceTest#siklusNyata' \
    -e f6nonce "$nonce" -e f6scenario "$sc" "$runner" > "$diag/$sc.instrumentation.txt" 2>&1 &
  pid=$!
}
endrun() {
  mark "$sc.instrument_result"; reap_device
  mark "$sc.collect"; collect
  sc=
}
marker() {
  local end=$((SECONDS+105))
  mark "$sc.wait_$1"
  while (( SECONDS < end )); do
    if a shell "run-as '$pkg' sh -c 'test -f \"$work/$sc/$1\"'" >/dev/null 2>&1; then return 0; fi
    kill -0 "$pid" 2>/dev/null || return 1
    sleep .25
  done
  reason="HOST_TIMEOUT:$sc/$1"; return 1
}
picture() {
  marker "ready-$1"
  mark "$sc.pull_$1"; a exec-out run-as "$pkg" cat "$work/$sc/$1.png" > "$tmp/$1.png"
  mark "$sc.verify_$1"; test -s "$tmp/$1.png"
  mv "$tmp/$1.png" "$out/feature6-$1.png"
  mark "$sc.ack_$1"; a shell run-as "$pkg" touch "$work/$sc/ack-$1"
}
if [[ $mode == preflight ]]; then start "$pre"; endrun; mark complete; exit 0; fi

for cls in NetworkGateUiAcceptanceTest NetworkGateInFlightTest; do
  mark "$cls.instrument"; adb_rc=0
  timeout 75 adb -s "$ANDROID_SERIAL" shell am instrument -w \
    -e class "id.pilun.app.$cls" "$runner" > "$diag/$cls.instrumentation.txt" 2>&1 || adb_rc=$?
  mark "$cls.result"
  if inspect "$cls" "$adb_rc" "$diag/$cls.instrumentation.txt"; then result=PASS; else result=TEST_FAILED; fi
  if [[ $cls == NetworkGateUiAcceptanceTest ]]; then ui=$result; else flight=$result; fi
  [[ $result == PASS ]]
done
mark prepare_clean_fixture; [[ $(shv pm clear "$pkg") == Success ]]
mark radio.snapshot_wifi; wifi=$(radio wifi_on)
mark radio.snapshot_data; data=$(radio mobile_data)
off prepare_cold_offline
start "$cold"; picture cold-offline; endrun
mark cold.restore_radio; restore
start "$session"
marker disconnect-now; off "$session"
picture session-blocked
marker restore-now; mark "$session.restore_radio"; restore
picture recovered-fixture; endrun
mark complete
