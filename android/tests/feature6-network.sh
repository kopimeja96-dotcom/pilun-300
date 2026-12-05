#!/usr/bin/env bash
set -euo pipefail
mode=${1:-acceptance}
case "$mode" in preflight|acceptance) ;; *) exit 2 ;; esac
cd "$(dirname "$0")/.."
out=build/bukti-fitur6
xml="$out/feature6-test-results/device.xml"
json="$out/feature6-network-transitions.json"
summary="$out/feature6-summary.txt"
mkdir -p "$(dirname "$xml")"
tmp=$(mktemp -d)
nonce=$(tr -d '-' < /proc/sys/kernel/random/uuid)
pre=preflight_online
cold=cold_start_offline
session=session_disconnect_recover
pkg= runner= pid= sc= wifi= data=
touchradio=0
restored=NOT_REQUIRED
stage=setup
reason=NONE
ui=NOT_RUN
flight=NOT_RUN
work="files/f6-$nonce"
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
  a shell svc wifi disable >/dev/null
  a shell svc data disable >/dev/null
}
collect() {
  [[ -n $sc && -n $pkg ]] || return 0
  a exec-out run-as "$pkg" cat "$work/$sc/events.json" > "$tmp/new" || return 1
  python -c 'import json,sys; assert isinstance(json.load(open(sys.argv[1])),list)' \
    "$tmp/new" || return 1
  mv "$tmp/new" "$tmp/$sc.json"
}
report() {
  python - "$out" "$tmp" "$mode" "$1" "$stage" "$reason" "$restored" "$ui" "$flight" <<'PY'
import json, os, pathlib, struct, sys, xml.etree.ElementTree as X
out,tmp=map(pathlib.Path,sys.argv[1:3])
mode,rc,stage,reason,radio,ui,flight=sys.argv[3:]
names=["preflight_online","cold_start_offline","session_disconnect_recover"]
ends=["validated_before_regression","capture_cold-offline","capture_recovered-fixture"]
jp=out/"feature6-network-transitions.json"
events=[]
if mode=="acceptance" and (tmp/"prior.json").is_file():
    events=json.loads((tmp/"prior.json").read_text())["events"]
for n in names:
    p=tmp/(n+".json")
    if p.is_file(): events.extend(json.loads(p.read_text()))
def write(p,s):
    t=p.with_suffix(".tmp"); t.write_text(s,encoding="utf-8"); t.replace(p)
write(jp,json.dumps(dict(schemaVersion=1,events=events),indent=2)+"\n")
status={}
for n,end in zip(names,ends):
    es=[e for e in events if e["scenario"]==n]
    bad=next((e for e in es if e["result"]!="PASS"),None)
    status[n]=(bad["result"] if bad else "PASS" if es and es[-1]["phase"]==end
               else "RUNNER_FAILED" if stage==n else "NOT_COMPLETED")
    if bad: reason=n+"/"+bad["phase"]+":"+bad["result"]
status.update(NetworkGateUiAcceptanceTest=ui,NetworkGateInFlightTest=flight)
required=names[:1] if mode=="preflight" else list(status)
ok=rc=="0" and all(status[n]=="PASS" for n in required)
if mode=="acceptance":
    ok=ok and radio=="PASS"
    for suffix in ("cold-offline","session-blocked","recovered-fixture"):
        p=out/f"feature6-{suffix}.png"
        b=p.read_bytes() if p.is_file() else b""
        ok=ok and len(b)>32 and b[:8]==b"\x89PNG\r\n\x1a\n" and b[-8:-4]==b"IEND"
        if len(b)>24: ok=ok and min(struct.unpack(">II",b[16:24]))>0
if not ok and reason=="NONE": reason="runner_or_evidence:"+stage
lines=["commit="+os.environ.get("GITHUB_SHA","lokal"),
       "requiredProfile=emulator-5554/api29/x86_64","mode="+mode,"radioRestore="+radio,
       "deviceConditionTimeoutMs=45000","captureAckTimeoutMs=30000","detail="+reason]
lines += [k+"="+v for k,v in status.items()]
lines += ["result="+("PASS" if ok else "FAIL")]
write(out/"feature6-summary.txt","\n".join(lines)+"\n")
suite=X.Element("testsuite",name="feature6-device",tests=str(len(required)),
               failures=str(sum(status[n]!="PASS" for n in required)))
for n in required:
    case=X.SubElement(suite,"testcase",classname="feature6.device",name=n)
    if status[n]!="PASS": X.SubElement(case,"failure",type=status[n])
write(out/"feature6-test-results/device.xml",X.tostring(suite,encoding="unicode")+"\n")
sys.exit(0 if ok else 1)
PY
}
finish() {
  local rc=$?
  trap - EXIT INT TERM
  set +e
  if [[ -n $pid ]]; then wait "$pid"; pid=; fi
  if [[ -n $sc ]]; then collect || rc=1; fi
  restore || rc=1
  if [[ -n $pkg ]]; then a shell run-as "$pkg" rm -rf "$work" >/dev/null || rc=1; fi
  report "$rc" || rc=1
  if [[ $mode == acceptance && $rc == 0 ]]; then
    for f in "$json" "$out/feature6-cold-offline.png" "$out/feature6-session-blocked.png" \
             "$out/feature6-recovered-fixture.png" "$summary" "$xml"; do
      [[ -s $f ]] || rc=1
    done
  fi
  rm -rf "$tmp"
  exit "$rc"
}
trap finish EXIT
trap 'reason=INTERRUPTED; exit 130' INT
trap 'reason=TERMINATED; exit 143' TERM

if [[ $mode == acceptance ]]; then
  stage=verify_preflight
  grep -Fxq 'mode=preflight' "$summary"
  grep -Fxq 'result=PASS' "$summary"
  grep -Fxq "commit=${GITHUB_SHA:-lokal}" "$summary"
  cp "$json" "$tmp/prior.json"
  python - "$tmp/prior.json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1])); e,=d["events"]
assert d["schemaVersion"]==1 and e["scenario"]=="preflight_online"
assert e["phase"]=="validated_before_regression" and e["result"]=="PASS"
assert e["gate"] is None and e["defaultPresent"] and e["internet"] and e["validated"]
assert not e["captivePortal"]
PY
fi
rm -f "$out"/feature6-{cold-offline,session-blocked,recovered-fixture}.png
rm -f "$out"/{preflight,acceptance}.txt
stage=verify_device
[[ ${ANDROID_SERIAL:-} == emulator-5554 ]]
[[ $(shv getprop ro.build.version.sdk) == 29 && $(shv getprop ro.product.cpu.abi) == x86_64 ]]
[[ $(shv getprop ro.kernel.qemu) == 1 || $(shv getprop ro.boot.qemu) == 1 ]]
mapfile -t rows < <(shv pm list instrumentation |
  grep -E '^instrumentation:[^ ]+ \(target=id\.pilun\.app(\.[[:alnum:]_]+)*\)$')
[[ ${#rows[@]} == 1 ]]
runner=${rows[0]#instrumentation:}; runner=${runner%% *}
pkg=${rows[0]##*target=}; pkg=${pkg%)}
passed() {
  tr -d '\r' < "$1" > "$tmp/parsed"
  grep -Fxq 'OK (1 test)' "$tmp/parsed" &&
    ! grep -Eq 'FAILURES!!!|INSTRUMENTATION_FAILED|Process crashed|shortMsg=' "$tmp/parsed"
}
start() {
  sc=$1; stage=$sc
  timeout 250 adb -s "$ANDROID_SERIAL" shell am instrument -w \
    -e class 'id.pilun.app.NetworkGateDeviceAcceptanceTest#siklusNyata' \
    -e f6nonce "$nonce" -e f6scenario "$sc" "$runner" > "$tmp/device" 2>&1 &
  pid=$!
}
endrun() {
  local rc=0
  wait "$pid" || rc=$?
  pid=
  collect
  (( rc == 0 )) && passed "$tmp/device" || return 1
  sc=
}
marker() {
  local end=$((SECONDS+105))
  while (( SECONDS < end )); do
    if a shell run-as "$pkg" test -f "$work/$sc/$1" >/dev/null 2>&1; then return 0; fi
    kill -0 "$pid" 2>/dev/null || return 1
    sleep .25
  done
  reason="HOST_TIMEOUT:$sc/$1"; return 1
}
picture() {
  marker "ready-$1"
  a exec-out run-as "$pkg" cat "$work/$sc/$1.png" > "$tmp/$1.png"
  test -s "$tmp/$1.png"
  mv "$tmp/$1.png" "$out/feature6-$1.png"
  a shell run-as "$pkg" touch "$work/$sc/ack-$1"
}
if [[ $mode == preflight ]]; then start "$pre"; endrun; exit 0; fi

for cls in NetworkGateUiAcceptanceTest NetworkGateInFlightTest; do
  stage=$cls
  if timeout 75 adb -s "$ANDROID_SERIAL" shell am instrument -w \
       -e class "id.pilun.app.$cls" "$runner" > "$tmp/test" 2>&1 && passed "$tmp/test"; then
    result=PASS
  else result=TEST_FAILED; fi
  if [[ $cls == NetworkGateUiAcceptanceTest ]]; then ui=$result; else flight=$result; fi
  [[ $result == PASS ]]
done
stage=prepare_clean_fixture
[[ $(shv pm clear "$pkg") == Success ]]
wifi=$(radio wifi_on); data=$(radio mobile_data)
stage=prepare_cold_offline
off
start "$cold"; picture cold-offline; endrun
restore
start "$session"
marker disconnect-now; off
picture session-blocked
marker restore-now; restore
picture recovered-fixture; endrun
stage=complete
