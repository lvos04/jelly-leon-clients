"""S-G4-29: de loggende proxy legt alleen methode, pad zonder query en status vast (nooit token, header of inhoud)."""

import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from compat import proxy

TOKEN = "TESTTOKEN-9f3a"


class Bron(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        return

    def do_GET(self):
        if self.path.startswith("/nope"):
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.headers.get("Upgrade"):
            self.send_response(101)
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.end_headers()
            self.wfile.flush()
            self.connection.sendall(self.connection.recv(100).upper())
            return
        body = b'{"ok":true}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(204)
        self.end_headers()


@pytest.fixture
def opstelling(tmp_path: Path):
    bron = ThreadingHTTPServer(("127.0.0.1", 0), Bron)
    log = tmp_path / "proxy.log"
    px = proxy.maak_server(("127.0.0.1", 0), ("127.0.0.1", bron.server_address[1]), log)
    for s in (bron, px):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    yield px.server_address[1], log
    for s in (bron, px):
        s.shutdown()
        s.server_close()


def vraag(poort: int, methode: str, pad: str, body: bytes = b"") -> tuple[int, bytes]:
    import http.client

    c = http.client.HTTPConnection("127.0.0.1", poort, timeout=10)
    kop = {"X-Emby-Token": TOKEN, "Authorization": f'MediaBrowser Token="{TOKEN}"'}
    c.request(methode, pad, body=body or None, headers=kop)
    r = c.getresponse()
    return r.status, r.read()


def test_logregel_zonder_query():
    assert proxy.logregel("GET", f"/Items/ab/Similar?api_key={TOKEN}&limit=5", 200) == "GET /Items/ab/Similar 200"
    assert proxy.logregel("GET", "/x y\n", 200) == "GET /x%20y%0A 200"


def test_log_bevat_geen_token_en_geen_api_key(opstelling):
    poort, log = opstelling
    assert vraag(poort, "GET", f"/Items/ab/Similar?api_key={TOKEN}") == (200, b'{"ok":true}')
    assert vraag(poort, "GET", "/nope")[0] == 404
    assert vraag(poort, "POST", "/Users/AuthenticateByName", f'{{"Pw":"{TOKEN}"}}'.encode())[0] == 204
    tekst = log.read_text()
    assert TOKEN not in tekst and "api_key" not in tekst and "=" not in tekst  # negatief (c): 0 treffers
    assert proxy.lees_log(tekst) == [("GET", "/Items/ab/Similar", 200), ("GET", "/nope", 404),
                                     ("POST", "/Users/AuthenticateByName", 204)]
    assert proxy.treffers(proxy.lees_log(tekst), "GET", r"/Items/[0-9a-f]+/Similar") == [200]


def test_websocket_wordt_doorgegeven_en_gelogd(opstelling):
    poort, log = opstelling
    s = socket.create_connection(("127.0.0.1", poort), timeout=10)
    kopregels = "Host: x\r\nUpgrade: websocket\r\nConnection: Upgrade"
    s.sendall(f"GET /socket?api_key={TOKEN} HTTP/1.1\r\n{kopregels}\r\n\r\n".encode())
    kop = b""
    while b"\r\n\r\n" not in kop:
        kop += s.recv(4096)
    assert kop.startswith(b"HTTP/1.1 101")
    s.sendall(b"ping")
    assert s.recv(10) == b"PING"
    s.close()
    assert proxy.lees_log(log.read_text()) == [("GET", "/socket", 101)]


def test_upstream_weg_geeft_502(tmp_path: Path):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    dood = s.getsockname()[1]
    s.close()
    log = tmp_path / "p.log"
    px = proxy.maak_server(("127.0.0.1", 0), ("127.0.0.1", dood), log)
    threading.Thread(target=px.serve_forever, daemon=True).start()
    assert vraag(px.server_address[1], "GET", "/a?b=c")[0] == 502
    px.shutdown()
    px.server_close()
    assert proxy.lees_log(log.read_text()) == [("GET", "/a", 502)]
