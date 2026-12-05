AUTH = "DriveAuthAcceptanceTest"
READ = "DriveReadAcceptanceTest"
BRIDGE = "DrivePythonBridgeAcceptanceTest"
DOC = "media:doc"


def faults(key, statuses, start=1, reason=None):
    return {"faults": {key: {
        str(i): {"status": status, "reason": reason or "fixtureError"}
        for i, status in enumerate(statuses, start)
    }}}


# (kelas, metode, skenario, jumlah hit yang diwajibkan).
CASES = [
    (AUTH, "refreshBersama", {}, {"token": 2, "@issued": 2, "@get": 0}),
    (AUTH, "satu401Pulih", faults(DOC, [401]), {DOC: 2, "token": 2}),
    (AUTH, "dua401Berhenti", faults(DOC, [401, 401]), {DOC: 2, "token": 2}),
    (AUTH, "gantiKunciMembuangToken", {}, {"token": 2, "@issued": 1}),
    (AUTH, "belumTanpaRequest", {}, {"@get": 0, "@post": 0}),
    (AUTH, "rusakTanpaRequest", {}, {"@get": 0, "@post": 0}),
    (READ, "pohonDanHalaman", {"special": True}, {"media:bin": 1, "media:empty": 1,
        "media:shortcut": 0, "media:trash": 0}),
    (READ, "ambigu", {"ambiguous": True}, {"media:cfg": 0, "media:cfg-other": 0}),
    (READ, "halamanGagalTotal", faults("list:root-pilun-test", [503]*3, 2),
        {"list:root-pilun-test": 4}),
    (READ, "izin403", faults(DOC, [403]), {DOC: 1}),
    (READ, "media404", faults(DOC, [404]), {DOC: 1}),
    (READ, "laju403Pulih", faults(DOC, [403], reason="rateLimitExceeded"), {DOC: 2}),
    (READ, "laju429Pulih", faults(DOC, [429]), {DOC: 2}),
    (READ, "putusDiTengah", {"stream": "broken"}, {DOC: 3}),
    (READ, "batasStreaming", {"stream": "large"}, {DOC: 1}),
    (BRIDGE, "pythonSampaiHttpsLaluOffline", {}, {"@stop": 1, "media:cfg": 1,
        "media:doc": 1, "media:bin": 1}),
]
PY_TESTS = ["test_daftar_dan_byte", "test_json", "test_galat", "test_paritas_pembaca_laptop"]
