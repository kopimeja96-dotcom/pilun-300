#!/usr/bin/env python3
import json
import os
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as X

out, tmp = map(Path, sys.argv[1:3])
(mode, rc, stage, reason, radio, ui, flight, active,
  instrument, adb_rc, signature, count) = sys.argv[3:]

ends = {
    "preflight_online": "validated_before_regression",
    "cold_start_offline": "capture_cold-offline",
    "session_disconnect_recover": "capture_recovered-fixture",
}

def write(path, text):
    temp = path.with_suffix(".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

events = []
prior = tmp / "prior.json"
if mode == "acceptance" and prior.is_file():
    events.extend(read_json(prior)["events"])
for name in ends:
    journal = tmp / (name + ".json")
    if journal.is_file():
        events.extend(read_json(journal))

write(out / "feature6-network-transitions.json",
      json.dumps({"schemaVersion": 1, "events": events}, indent=2) + "\n")

status = {}
for name, end in ends.items():
    matching = [e for e in events if e["scenario"] == name]
    bad = next((e for e in matching if e["result"] != "PASS"), None)
    if bad is not None:
        status[name] = bad["result"]
        reason = name + "/" + bad["phase"] + ":" + bad["result"]
    elif matching and matching[-1]["phase"] == end:
        status[name] = "PASS"
    elif active == name:
        status[name] = "RUNNER_FAILED"
    else:
        status[name] = "NOT_COMPLETED"

status.update(NetworkGateUiAcceptanceTest=ui, NetworkGateInFlightTest=flight)
required = ["preflight_online"] if mode == "preflight" else list(status)
ok = rc == "0" and all(status[n] == "PASS" for n in required)
if mode == "acceptance":
    ok = ok and radio == "PASS"
    for suffix in ("cold-offline", "session-blocked", "recovered-fixture"):
        path = out / f"feature6-{suffix}.png"
        data = path.read_bytes() if path.is_file() else b""
        valid = (len(data) > 32 and data[:8] == b"\x89PNG\r\n\x1a\n"
                 and data[-8:-4] == b"IEND"
                 and min(struct.unpack(">II", data[16:24])) > 0)
        if not valid:
            if ok and reason == "NONE":
                reason = "invalid_png:" + suffix
            ok = False

if not ok and reason == "NONE":
    reason = "runner_or_evidence:" + stage
result = "PASS" if ok else "FAIL"
lines = [
    "commit=" + os.environ.get("GITHUB_SHA", "lokal"),
    "requiredProfile=emulator-5554/api29/x86_64",
    "mode=" + mode,
    "stage=" + stage,
    "radioRestore=" + radio,
    "deviceConditionTimeoutMs=45000",
    "captureAckTimeoutMs=30000",
    "lastInstrument=" + instrument,
    "lastAdbRc=" + adb_rc,
    "lastInstrumentSignature=" + signature,
    "lastInstrumentCount=" + count,
    "detail=" + reason,
]
lines += [k + "=" + v for k, v in status.items()]
lines.append("result=" + result)
write(out / "feature6-summary.txt", "\n".join(lines) + "\n")

suite = X.Element("testsuite", name="feature6-device", tests=str(len(required)),
                 failures=str(sum(status[n] != "PASS" for n in required)))
for name in required:
    case = X.SubElement(suite, "testcase", classname="feature6.device", name=name)
    if status[name] != "PASS":
        X.SubElement(case, "failure", type=status[name])
write(out / "feature6-test-results/device.xml",
      X.tostring(suite, encoding="unicode") + "\n")

for name in required:
    print(f"F6 scenario={name} result={status[name]}")
print(f"F6 report mode={mode} stage={stage} result={result} detail={reason}")
sys.exit(0 if ok else 1)
