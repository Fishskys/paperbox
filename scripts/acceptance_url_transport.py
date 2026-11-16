#!/usr/bin/env python3
"""Exercise the pinned downloader against a temporary local HTTPS server.

Requires openssl. Generates a temporary certificate/key, uses synthetic DNS and
does not contact external hosts. All sockets, threads and files are cleaned up.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
from threading import Thread
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx

from app.core.config import settings
from app.services import net_guard


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/paper.pdf")
        else:
            self.send_response(200)
        self.end_headers()
        self.wfile.write(b"%PDF synthetic TLS download")

    def log_message(self, *args):
        pass


def main():
    with tempfile.TemporaryDirectory(prefix="paperbox-url-acceptance-") as directory:
        certificate, key = Path(directory) / "certificate.pem", Path(directory) / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-subj", "/CN=download.example", "-addext", "subjectAltName=DNS:download.example",
            "-keyout", str(key), "-out", str(certificate)], check=True, capture_output=True)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate, key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        client_tls = ssl.create_default_context(cafile=str(certificate))
        original_transport = net_guard._PinnedTransport

        class LocalTrustTransport(original_transport):
            def __init__(self):
                httpx.HTTPTransport.__init__(self, verify=client_tls, trust_env=False,
                    limits=httpx.Limits(max_keepalive_connections=0))

        try:
            with patch.object(net_guard, "_PinnedTransport", LocalTrustTransport), \
                    patch.object(net_guard, "resolve", return_value=[ipaddress.ip_address("127.0.0.1")]), \
                    patch.object(settings, "ingest_allow_private_hosts", "download.example,wrong.example"):
                url = f"https://download.example:{server.server_port}"
                with net_guard.open_stream(url + "/redirect", timeout=3) as response:
                    assert response.read() == b"%PDF synthetic TLS download"
                    assert response.request.headers["host"] == f"download.example:{server.server_port}"
                assert response.is_closed
                try:
                    with net_guard.open_stream(f"https://wrong.example:{server.server_port}/paper.pdf", timeout=3):
                        raise AssertionError("hostname mismatch was accepted")
                except httpx.ConnectError as error:
                    assert "CERTIFICATE_VERIFY_FAILED" in str(error), str(error)

            answers = iter([[ipaddress.ip_address("93.184.216.34")], [ipaddress.ip_address("127.0.0.1")]])
            with patch.object(net_guard, "resolve", side_effect=lambda *a: next(answers)), \
                    patch.object(settings, "ingest_allow_private_hosts", ""):
                try:
                    with net_guard.open_stream(f"https://download.example:{server.server_port}/paper.pdf", timeout=3):
                        raise AssertionError("DNS rebinding was accepted")
                except net_guard.URLBlocked:
                    pass
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)
    print("Pinned HTTPS download, relative redirect, certificate hostname rejection and DNS rebinding rejection passed; temporary resources cleaned up.")


if __name__ == "__main__":
    main()