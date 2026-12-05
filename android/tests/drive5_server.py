import socket
import ssl
import threading
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from fake_drive_data import Handler, State, PREFIX, ROOT
from fake_drive_oauth import OAuth


class AcceptanceHandler(Handler):
    def do_POST(self):
        s = self.server.state
        if self.path == "/__fixture/stop":
            s.hit("@stop")
            # Handler berjalan pada worker, bukan thread serve_forever.
            self.server.shutdown()
            self.server.server_close()
            self.send_response(204)
            self.end_headers()
            return
        s.hit("@post")
        if self.path != "/token":
            s.hit("@unexpected")
        super().do_POST()

    def do_GET(self):
        s = self.server.state
        s.hit("@get")
        u = urlsplit(self.path)
        if u.path != PREFIX and not u.path.startswith(PREFIX + "/"):
            s.hit("@unexpected")
        args = parse_qs(u.query)
        if (u.path == PREFIX + "/doc" and args.get("alt") == ["media"]
                and s.stream is not None and s.oauth.accepts(self.headers.get("Authorization"))):
            s.hit("media:doc")
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            if s.stream == "broken":
                self.send_header("Content-Length", "9000")
            self.end_headers()
            if s.stream == "broken":
                self.wfile.write(b"prefix")
                self.wfile.flush()
                self.connection.shutdown(socket.SHUT_WR)
            else:
                # Tak ada Content-Length; wajib berhenti karena jumlah aktual.
                chunk = b"x" * 65536
                try:
                    for _ in range(257):
                        self.wfile.write(chunk)
                except (ConnectionResetError, BrokenPipeError):
                    pass
            return
        super().do_GET()

    def listing(self, s, a):
        if "trashed = false" not in a.get("q", ""):
            s.hit("@unexpected")
            return self.reply(400, {})
        # Snapshot per request, jangan mutasi shared tree.
        class Visible:
            nodes = {i: row for i, row in s.nodes.items() if i != "trash"}
            page_size = s.page_size
            hit = staticmethod(s.hit)
        return super().listing(Visible, a)

    def send_error(self, code, *args, **kw):
        # Termasuk verba PUT/PATCH/DELETE yang tidak diimplementasikan.
        self.server.state.hit("@unexpected")
        return super().send_error(code, *args, **kw)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        # Jangan biarkan traceback handler masuk log CI atau diam-diam hijau.
        self.state.hit("@handler_error")


def start(folder, public_pem, scenario):
    state = State(OAuth(public_pem, scenario.get("ttl_seconds", 300)), scenario)
    state.stream = scenario.get("stream")
    if scenario.get("special"):
        state.nodes["shortcut"] = (ROOT, "pintasan", "application/vnd.google-apps.shortcut", None)
        state.nodes["trash"] = (ROOT, "dibuang.bin", "application/octet-stream", b"trash")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(folder / "tls.pem", folder / "tls.key")
    srv = Server(("127.0.0.1", 18443), AcceptanceHandler)
    srv.state = state
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": .05}, daemon=True)
    thread.start()
    return srv, thread
