"""Mesin loopback untuk pembuktian Flask di dalam aplikasi Android.

Tidak mengimpor API Android, membuka Drive, atau membaca konfigurasi laptop.
Informasi dari mulai() hanya untuk pemanggil tepercaya; jangan log kamusnya.
"""
import secrets
from hmac import compare_digest
from socketserver import ThreadingMixIn
from threading import Lock, Thread
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from flask import Flask, Response, request


class _ServerLokal(ThreadingMixIn, WSGIServer):
    # Satu koneksi yang belum mengirim request tidak boleh menahan listener.
    daemon_threads = True


class _HandlerSenyap(WSGIRequestHandler):
    def log_message(self, format, *args):
        # Jangan catat URL, baris request, atau header klien ke log akses.
        pass


def _buat_aplikasi(penanda: str, rahasia: str) -> Flask:
    app = Flask(__name__, static_folder=None)
    otorisasi = "Bearer " + rahasia

    @app.after_request
    def tanpa_cache(respons):
        respons.headers["Cache-Control"] = "no-store"
        return respons

    @app.get("/bukti")
    def bukti():
        nilai = request.headers.get("Authorization", "")
        if not nilai.isascii() or not compare_digest(nilai, otorisasi):
            return Response("Ditolak", status=403, mimetype="text/plain")

        # penanda berasal dari token_hex, bukan input atau kredensial klien.
        html = (
            '<!doctype html><html lang="id"><meta charset="utf-8">'
            "<title>Bukti mesin PILUN</title>"
            f'<body><p id="penanda">{penanda}</p></body></html>'
        )
        return Response(html, mimetype="text/html")

    return app


class MesinLokal:
    """Satu pemilik listener; mulai dan henti aman dipanggil berulang."""

    def __init__(self):
        self._kunci = Lock()
        self._server = None
        self._utas = None
        self._info = None

    def mulai(self) -> dict[str, str]:
        with self._kunci:
            if self._info is not None:
                return self._info.copy()

            penanda = secrets.token_hex(16)
            rahasia = secrets.token_urlsafe(32)
            aplikasi = _buat_aplikasi(penanda, rahasia)

            # Port 0: kernel memilih dan langsung mengikat port dalam satu
            # operasi, tanpa selang antara "cari port kosong" dan bind.
            server = make_server(
                "127.0.0.1",
                0,
                aplikasi,
                server_class=_ServerLokal,
                handler_class=_HandlerSenyap,
            )
            info = {
                "asal": f"http://127.0.0.1:{server.server_address[1]}",
                "penanda": penanda,
                "rahasia": rahasia,
            }
            utas = Thread(
                target=server.serve_forever,
                kwargs={"poll_interval": 0.05},
                name="pilun-wsgi",
                daemon=True,
            )
            try:
                utas.start()
            except RuntimeError:
                server.server_close()
                raise

            self._server = server
            self._utas = utas
            self._info = info
            return info.copy()

    def henti(self) -> None:
        with self._kunci:
            if self._server is None:
                return

            # Dipanggil oleh pemilik mesin, bukan oleh utas serve_forever.
            self._server.shutdown()
            self._server.server_close()
            self._utas.join()
            self._server = None
            self._utas = None
            self._info = None
