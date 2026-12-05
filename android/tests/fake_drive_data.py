"""Drive v3 subset sintetis. Jalankan hanya pada loopback, memakai TLS."""

import argparse
import base64
import io
import json
import re
import socket
import ssl
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from fake_drive_oauth import OAuth, TOKEN_PATH

ROOT = "root-pilun-test"
FOLDER = "application/vnd.google-apps.folder"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PREFIX = "/drive/v3/files"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
OFF = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

def docx_bytes():
    members = {
        "[Content_Types].xml": f'<Types xmlns="{CT}"><Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{REL}"><Relationship Id="r1" '
        f'Type="{OFF}" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f'<w:document xmlns:w="{WORD}"><w:body><w:p><w:r>'
        '<w:t>PILUN CI</w:t></w:r></w:p></w:body></w:document>',
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in members.items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            z.writestr(info, text.encode("utf-8"))
    return buf.getvalue()

def tree(ambiguous=False):
    rows = [
        (ROOT, None, "PILUN", FOLDER, None),
        ("cases", ROOT, "perkara", FOLDER, None),
        ("case-a", "cases", "CI-001", FOLDER, None),
        ("case-b", "cases", "CI-002", FOLDER, None),
        ("templates", ROOT, "template", FOLDER, None),
        ("doc", "templates", "contoh.docx", DOCX, docx_bytes()),
        ("cfg", ROOT, "config.json", "application/json", b'{"versi":1,"uji":true}'),
        ("old", ROOT, "data lama", FOLDER, None),
        ("bin", "old", "Arsip 'A.bin", "application/octet-stream", b"\x00\x80\xffCI"),
        ("empty", "old", "kosong.bin", "application/octet-stream", b""),
    ]
    if ambiguous:
        rows.append(("cfg-other", ROOT, "config.json", "application/json", b"{}"))
    return {i: (p, n, m, b) for i, p, n, m, b in rows}

def meta(nodes, i):
    _, name, mime, body = nodes[i]
    row = dict(id=i, name=name, mimeType=mime, trashed=False)
    if body is not None:
        row["size"] = str(len(body))
    return row

_LITERAL = r"'((?:\\['\\]|[^'\\])*)'"
QUERY = re.compile(_LITERAL + r" in parents and trashed = false(?: and name = " + _LITERAL
+ r")?")

class State:
    def __init__(self, oauth, scenario):
        self.oauth = oauth
        self.nodes = tree(scenario.get("ambiguous", False))
        self.page_size = scenario.get("page_size", 1)
        if type(self.page_size) is not int or not 1 <= self.page_size <= 100:
            raise ValueError("page_size")
        self.faults = scenario.get("faults", {})
        self.counts = {}
        self.lock = threading.Lock()

    def hit(self, key):
        with self.lock:
            n = self.counts.get(key, 0) + 1
            self.counts[key] = n
            return self.faults.get(key, {}).get(str(n))

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, data, mime="application/json"):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def fault(self, key):
        f = self.server.state.hit(key)
        if f is None:
            return False
        status = int(f["status"])
        reason = f.get("reason", "fixtureError")
        self.reply(status, {"error": {"errors": [{"reason": reason}]}})
        return True

    def do_POST(self):
        if self.path != TOKEN_PATH:
            return self.reply(405, {})
        if self.fault("token"):
            return
        try:
            n = int(self.headers.get("Content-Length", "-1"))
            if not 0 < n <= 16_384 or self.headers.get_content_type() != "application/x-www-form-urlencoded":
                raise ValueError()
            result = self.server.state.oauth.exchange(self.rfile.read(n))
        except (ValueError, UnicodeError):
            return self.reply(400, {"error": "invalid_grant"})
        self.reply(200, result)

    def do_GET(self):
        s = self.server.state
        if not s.oauth.accepts(self.headers.get("Authorization")):
            s.hit("bad bearer")
            return self.reply(401, {})
        u = urlsplit(self.path)
        try:
            parsed = parse_qs(u.query, strict_parsing=True, keep_blank_values=True)
            if any(len(v) != 1 for v in parsed.values()):
                raise ValueError()
            a = {k: v[0] for k, v in parsed.items()}
            if u.path == PREFIX:
                return self.listing(s, a)
            if not u.path.startswith(PREFIX + "/"):
                return self.reply(404, {})
            i = unquote(u.path[len(PREFIX) + 1:])
            media = a.get("alt") == "media"
            if self.fault(("media:" if media else "meta:") + i):
                return
            if i not in s.nodes:
                return self.reply(404, {})
            if not media:
                return self.reply(200, meta(s.nodes, i))
            _, _, mime, data = s.nodes[i]
            if data is None:
                return self.reply(403, {})
            return self.reply(200, data, mime)
        except (KeyError, ValueError):
            return self.reply(400, {})

    def listing(self, s, a):
        m = QUERY.fullmatch(a["q"])
        if not m or a.get("spaces") != "drive" or a.get("corpora") != "user":
            raise ValueError()
        parent, name = m.groups()
        if name is not None:
            name = re.sub(r"\\(['\\])", r"\1", name)
        if self.fault("list:" + parent):
            return
        ids = [i for i, (p, n, _, _) in s.nodes.items()
               if p == parent and (name is None or n == name)]
        start = int(a.get("pageToken", "0"))
        count = min(int(a["pageSize"]), s.page_size)
        if not 0 <= start <= len(ids) or count < 1:
            raise ValueError()
        result = {"files": [meta(s.nodes, i) for i in ids[start:start + count]]}
        if start + count < len(ids):
            result["nextPageToken"] = str(start + count)
        self.reply(200, result)

def main():
    p = argparse.ArgumentParser()
    for arg in ("public-key", "tls-cert", "tls-key"):
        p.add_argument("--" + arg, required=True, type=Path)
    p.add_argument("--scenario", type=Path)
    p.add_argument("--port", type=int, default=18443)
    args = p.parse_args()
    sc = json.loads(args.scenario.read_text()) if args.scenario else {}
    oauth = OAuth(args.public_key.read_bytes(), sc.get("ttl_seconds", 300))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(args.tls_cert, args.tls_key)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as srv:
        srv.state = State(oauth, sc)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        srv.serve_forever()

if __name__ == "__main__":
    main()
