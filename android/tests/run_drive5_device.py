import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from drive5_cases import CASES
from drive5_server import start
from fake_drive_data import docx_bytes
from fake_drive_oauth import EMAIL

PKG = "id.pilun.app"
RUNNER = PKG + ".test/androidx.test.runner.AndroidJUnitRunner"


def command(*cmd, data=None, timeout=45):
    p = subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=timeout)
    if p.returncode:
        raise RuntimeError("perintah fixture gagal: " + cmd[0])
    return p.stdout


def adb(*args, **kw):
    return command("adb", *args, **kw)


def private_file(name, data):
    assert name in {"ca.pem", "doc.sha256", "sa.json", "other.json"}
    script = f"umask 077; mkdir -p files/drive5-ci && cat > files/drive5-ci/{name}"
    adb("shell", "-T", f"run-as {PKG} sh -c '{script}'", data=data)


def pair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    pub = key.public_key().public_bytes(serialization.Encoding.PEM,
                                        serialization.PublicFormat.SubjectPublicKeyInfo)
    obj = dict(type="service_account", project_id="pilun-ci", private_key_id="1"*40,
               private_key=pem, client_email=EMAIL, client_id="100000000000000000001",
               auth_uri="https://accounts.google.com/o/oauth2/auth",
               token_uri="https://oauth2.googleapis.com/token",
               auth_provider_x509_cert_url="https://www.googleapis.com/oauth2/v1/certs",
               client_x509_cert_url="https://www.googleapis.com/robot/v1/metadata/x509/pilun-ci",
               universe_domain="googleapis.com")
    return json.dumps(obj).encode(), pub


def tls(d):
    def openssl(*args):
        command("openssl", *[str(x) for x in args])
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
            "-subj", "/CN=PILUN CI CA", "-addext", "basicConstraints=critical,CA:TRUE",
            "-keyout", d/"ca.key", "-out", d/"ca.pem")
    openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost",
            "-keyout", d/"tls.key", "-out", d/"tls.csr")
    (d/"ext").write_text("subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth\n"
                         "basicConstraints=critical,CA:FALSE\n")
    openssl("x509", "-req", "-in", d/"tls.csr", "-CA", d/"ca.pem", "-CAkey", d/"ca.key",
            "-CAcreateserial", "-days", "2", "-extfile", d/"ext", "-out", d/"tls.pem")


def reverse_18443_aktif():
    # Format adb reverse --list: <transport> <remote> <local>.
    # Periksa kolom remote, bukan asal ada teks "18443" di baris.
    rows = adb("reverse", "--list", timeout=5).decode("utf-8").splitlines()
    return any(len(cols) >= 2 and cols[-2] == "tcp:18443"
               for cols in (row.split() for row in rows))


def marker_offline_siap():
    # Belum ada marker adalah hasil normal. Kegagalan adb/run-as bukan
    # "marker belum ada": command() harus tetap menggagalkan fixture.
    script = ("if test -f files/drive5-ci/offline.ready; "
              "then printf READY; else printf WAIT; fi")
    answer = adb("shell", "-T", f"run-as {PKG} sh -c '{script}'", timeout=5)
    if answer not in (b"READY", b"WAIT"):
        raise RuntimeError("jawaban marker offline tidak sah")
    return answer == b"READY"


def instrumentasi(name, method):
    args = ("shell", "am", "instrument", "-w", "-r", "-e", "class",
            f"{name}#{method}", RUNNER)

    if method != "pythonSampaiHttpsLaluOffline":
        return adb(*args, timeout=110).decode(errors="replace")

    if not reverse_18443_aktif():
        raise RuntimeError("mapping reverse hilang sebelum skenario bridge")

    dicabut = False
    try:
        # adb instrument menunggu tes berakhir. Host harus tetap dapat
        # melayani permintaan pelepasan reverse saat tes itu masih berjalan.
        with ThreadPoolExecutor(max_workers=1) as pool:
            hasil = pool.submit(adb, *args, timeout=110)
            akhir = time.monotonic() + 100
            while not hasil.done():
                if marker_offline_siap():
                    adb("reverse", "--remove", "tcp:18443", timeout=5)
                    dicabut = True
                    if reverse_18443_aktif():
                        raise RuntimeError("mapping reverse masih aktif")
                    adb("shell", "-T",
                        f"run-as {PKG} touch files/drive5-ci/offline.ack",
                        timeout=5)
                    break
                if time.monotonic() >= akhir:
                    raise RuntimeError("tes bridge tidak mencapai fase offline")
                time.sleep(0.1)

            # Bila instrumentasi gagal sebelum membuat marker, tetap
            # kembalikan output ke parser JUnit biasa untuk diagnosis.
            out = hasil.result().decode(errors="replace")

        if not dicabut and re.search(r"^OK \(1 test\)\s*$", out, re.M):
            raise RuntimeError("tes bridge selesai tanpa koordinasi offline")
        return out
    finally:
        # Pulihkan hanya SETELAH instrumentasi berakhir. Dengan demikian
        # finally di main() tetap memiliki mapping yang dapat dibersihkan,
        # dan tes tidak bergantung pada posisi skenario ini dalam CASES.
        if dicabut:
            adb("reverse", "tcp:18443", "tcp:18443", timeout=5)


def one_case(d, sa, other, pub, cls, method, sc, required):
    if adb("shell", "pm", "clear", PKG).strip() != b"Success":
        raise RuntimeError("pm clear gagal")
    private_file("ca.pem", (d/"ca.pem").read_bytes())
    private_file("doc.sha256", hashlib.sha256(docx_bytes()).hexdigest().encode())
    private_file("sa.json", sa)
    if method == "gantiKunciMembuangToken":
        private_file("other.json", other)
    srv, thread = start(d, pub, sc)
    try:
        name = f"{PKG}.{cls}"
        out = instrumentasi(name, method)
        # am instrument dapat exit 0 walau JUnit gagal. Validasi event final
        # beserta identitas tes, bukan pencarian substring "OK".
        events = re.findall(r"(.*?)INSTRUMENTATION_STATUS_CODE: (-?\d+)", out, re.S)
        done = [(part, code) for part, code in events if code != "1"]
        if len(done) != 1 or done[0][1] != "0":
            known = (
                "TLS_TIDAK_SAH", "JARINGAN_TIDAK_TERSEDIA", "LAYANAN_SEMENTARA",
                "AUTENTIKASI_GAGAL", "KUNCI_RUSAK", "KUNCI_BELUM_DIPASANG",
                "AKSES_DITOLAK", "RESPONS_TIDAK_SAH", "FORMAT_TIDAK_SAH",
                "TIDAK_DITEMUKAN", "ROOT_TIDAK_TERSEDIA", "MELEBIHI_BATAS",
            )
            codes = ",".join(k for k in known if re.search(r"\b" + k + r"\b", out))
            phase = "sesudah-stop" if srv.state.counts.get("@stop", 0) else "sebelum-stop"
            raise RuntimeError(
                f"instrumentasi tidak lulus: {method}; fase={phase}; "
                f"kode-terlihat={codes or 'tidak-tersedia'}"
            )
        fields = dict(re.findall(r"^INSTRUMENTATION_STATUS: (class|test)=([^\r\n]+)",
                                 done[0][0], re.M))
        if fields != {"class": name, "test": method} or not re.search(
                r"^INSTRUMENTATION_CODE: -1\s*$", out, re.M):
            raise RuntimeError("identitas/terminasi instrumentasi tidak sah: " + method)
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(5)
    counts = dict(srv.state.counts)
    counts["@issued"] = srv.state.oauth.issued
    expected = {"@unexpected": 0, "@handler_error": 0, "bad_bearer": 0, **required}
    for key, n in expected.items():
        if counts.get(key, 0) != n:
            raise RuntimeError(f"kontrak request gagal: {method} / {key}")
    if counts.get("@post", 0) != counts.get("token", 0):
        raise RuntimeError("POST di luar endpoint token")
    return dict(id=method, get=counts.get("@get", 0), token=counts.get("token", 0),
                issued=counts["@issued"], media=sum(v for k, v in counts.items()
                if k.startswith("media:")), stop=counts.get("@stop", 0))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    out = p.parse_args().output
    out.unlink(missing_ok=True)
    api = adb("shell", "getprop", "ro.build.version.sdk").decode().strip()
    abi = adb("shell", "getprop", "ro.product.cpu.abi").decode().strip()
    if (api, abi) != ("29", "x86_64") or adb("shell", "getprop", "ro.kernel.qemu").strip() != b"1":
        raise RuntimeError("wajib emulator bukti API 29 x86_64")
    os.umask(0o077)
    sa, pub = pair()
    other, _ = pair()
    rows = []
    with tempfile.TemporaryDirectory() as temp:
        d = Path(temp)
        tls(d)
        adb("reverse", "tcp:18443", "tcp:18443")
        try:
            for cls, method, sc, required in CASES:
                print("Penerimaan:", method, flush=True)
                rows.append(one_case(d, sa, other, pub, cls, method, sc, required))
        finally:
            adb("reverse", "--remove", "tcp:18443")
            adb("shell", "pm", "clear", PKG)
    out.write_text(json.dumps(dict(api=int(api), abi=abi, android=rows)))


if __name__ == "__main__":
    main()
