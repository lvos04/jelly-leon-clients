"""Loggende proxy tussen emulator en testserver (S-G4-29, B03-037).

Staat in de testnetwerkcontainer onder de alias van de server en stuurt elk verzoek ongewijzigd door (HTTP en
WebSocket). Het log bevat per verzoek **uitsluitend** ``METHODE PAD STATUS``: het pad zonder query (dus geen
``api_key=…``), nooit een header, token of inhoud. Het bestand draait ook zelfstandig in een wegwerpcontainer
(``python3 -I proxy.py``), daarom importeert de bovenkant alleen de standaardbibliotheek.

Beperking (shortcut): geen TLS en geen ``Expect: 100-continue``; genoeg voor het eigen testnetwerk met platte HTTP.
"""

from __future__ import annotations

import argparse
import http.client
import re
import socket
import sys
import threading
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers", "transfer-encoding",
       "upgrade"}
LOGREGEL = re.compile(r"^([A-Z]+) (/\S*) (\d{3})$")
PROXY_IMAGE = "python:3.12-slim-bookworm"  # alleen lokaal aanwezig gebruikt


def logregel(methode: str, doel: str, status: int) -> str:
    """``METHODE PAD STATUS``: de query en het fragment gaan weg; tekens buiten printbaar ASCII worden %-gecodeerd."""
    pad = doel.split("?", 1)[0].split("#", 1)[0] or "/"
    pad = "".join(c if "!" <= c <= "~" else f"%{ord(c):02X}" for c in pad) if pad.startswith("/") else "/"
    methode = methode if methode.isalpha() and methode.isupper() else "ONBEKEND"
    return f"{methode} {pad} {int(status)}"


def lees_log(tekst: str) -> list[tuple[str, str, int]]:
    """Het log als (methode, pad, status); een regel in een andere vorm telt niet mee."""
    uit = []
    for regel in tekst.splitlines():
        if m := LOGREGEL.match(regel):
            uit.append((m[1], m[2], int(m[3])))
    return uit


def treffers(log: list[tuple[str, str, int]], methode: str, patroon: str) -> list[int]:
    """Statuscodes van de verzoeken met deze methode waarvan het hele pad het patroon volgt."""
    return [s for m, p, s in log if m == methode and re.fullmatch(patroon, p)]


class Schrijver:
    def __init__(self, pad: Path) -> None:
        self.pad = pad
        self.slot = threading.Lock()

    def schrijf(self, regel: str) -> None:
        with self.slot, self.pad.open("a", encoding="ascii") as f:
            f.write(regel + "\n")


def maak_handler(doel: tuple[str, int], schrijver: Schrijver) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_: Any) -> None:  # niets naar stderr: ook daar mag geen pad met query staan
            return

        def _lees_body(self) -> bytes | None:
            if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
                delen = []
                while True:
                    grootte = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                    if grootte == 0:
                        while self.rfile.readline().strip():  # trailers
                            pass
                        return b"".join(delen)
                    delen.append(self.rfile.read(grootte))
                    self.rfile.readline()
            lengte = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(lengte) if lengte else None

        def _stuur_door(self) -> None:
            if self.headers.get("Upgrade", "").lower() == "websocket":
                return self._upgrade()
            try:
                body = self._lees_body()
                kop = {k: v for k, v in self.headers.items() if k.lower() not in HOP | {"content-length"}}
                verbinding = http.client.HTTPConnection(*doel, timeout=300)
                verbinding.request(self.command, self.path, body=body, headers=kop)
                antwoord = verbinding.getresponse()
            except (OSError, http.client.HTTPException, ValueError):
                schrijver.schrijf(logregel(self.command, self.path, 502))
                self.send_error(502)
                self.close_connection = True
                return
            schrijver.schrijf(logregel(self.command, self.path, antwoord.status))
            self.send_response_only(antwoord.status, antwoord.reason)
            lengte = antwoord.getheader("Content-Length")
            for k, v in antwoord.getheaders():
                if k.lower() not in HOP:
                    self.send_header(k, v)
            geen_body = self.command == "HEAD" or antwoord.status in (204, 304) or antwoord.status < 200
            if lengte is None and not geen_body:
                self.send_header("Connection", "close")  # lengte onbekend (chunked): sluiten markeert het einde
                self.close_connection = True
            self.end_headers()
            try:
                while not geen_body and (deel := antwoord.read(65536)):
                    self.wfile.write(deel)
                    self.wfile.flush()
            except OSError:
                self.close_connection = True
            finally:
                verbinding.close()

        def _upgrade(self) -> None:
            try:
                up = socket.create_connection(doel, timeout=30)
            except OSError:
                schrijver.schrijf(logregel(self.command, self.path, 502))
                self.send_error(502)
                self.close_connection = True
                return
            kop = "".join(f"{k}: {v}\r\n" for k, v in self.headers.items())
            up.sendall(f"{self.command} {self.path} HTTP/1.1\r\n{kop}\r\n".encode("latin-1"))
            ontvangen = b""
            while b"\r\n\r\n" not in ontvangen:
                deel = up.recv(65536)
                if not deel:
                    break
                ontvangen += deel
            try:
                status = int(ontvangen.split(b" ", 2)[1])
            except (IndexError, ValueError):
                status = 502
            schrijver.schrijf(logregel(self.command, self.path, status))
            self.close_connection = True
            if status != 101:
                up.close()
                self.send_error(502 if status == 502 else status)
                return
            client = self.connection
            client.sendall(ontvangen)
            up.settimeout(None)
            client.settimeout(None)

            def pijp(van: socket.socket, naar: socket.socket) -> None:
                try:
                    while deel := van.recv(65536):
                        naar.sendall(deel)
                except OSError:
                    pass
                finally:
                    for s in (van, naar):
                        with suppress(OSError):
                            s.shutdown(socket.SHUT_RDWR)

            terug = threading.Thread(target=pijp, args=(up, client), daemon=True)
            terug.start()
            pijp(client, up)
            terug.join(5)
            up.close()

        do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = do_OPTIONS = do_PATCH = _stuur_door

    return Handler


def maak_server(luister: tuple[str, int], doel: tuple[str, int], logpad: Path) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(luister, maak_handler(doel, Schrijver(logpad)))
    server.daemon_threads = True
    return server


# --- kant van het harnas (alleen daar nodig: docker) ------------------------------------------------------------------


class ProxyContainer:
    """De proxy als wegwerpcontainer op het testnetwerk, onder de alias die de app als serveradres gebruikt."""

    def __init__(self, netwerk: Any, naam: str, alias: str, doel_alias: str, poort: int, logmap: Path) -> None:
        self.netwerk, self.naam, self.alias, self.doel_alias, self.poort = netwerk, naam, alias, doel_alias, poort
        self.logmap = logmap
        self.log = logmap / "proxy.log"

    def start(self) -> None:
        import os

        from .netwerk import EIGENAAR_LABEL, docker, eigenaar

        self.logmap.mkdir(parents=True, exist_ok=True)
        self.log.write_text("", encoding="ascii")
        docker("rm", "-f", self.naam, check=False)
        docker(
            "run", "-d", "--name", self.naam, "--label", f"{EIGENAAR_LABEL}={eigenaar()}",
            "--label", "jelly-leon-clients.compat=proxy", "--user", f"{os.getuid()}:{os.getgid()}",
            "--network", self.netwerk.naam, "--network-alias", self.alias, "--memory", "256m", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--read-only",
            "-v", f"{Path(__file__).resolve()}:/proxy/proxy.py:ro", "-v", f"{self.logmap}:/log",
            PROXY_IMAGE, "python3", "-I", "/proxy/proxy.py", "--luister", f"0.0.0.0:{self.poort}",
            "--doel", f"{self.doel_alias}:{self.poort}", "--log", "/log/proxy.log",
        )  # fmt: skip

    def positie(self) -> int:
        return self.log.stat().st_size if self.log.exists() else 0

    def sinds(self, vanaf: int) -> list[tuple[str, str, int]]:
        with self.log.open("rb") as f:
            f.seek(vanaf)
            return lees_log(f.read().decode("ascii", "replace"))

    def stop(self) -> None:
        from .netwerk import docker

        docker("rm", "-f", self.naam, check=False)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Loggende proxy (alleen methode, pad zonder query en status)")
    p.add_argument("--luister", required=True, help="adres:poort")
    p.add_argument("--doel", required=True, help="adres:poort van de server")
    p.add_argument("--log", type=Path, required=True)
    a = p.parse_args(argv)
    (lh, _, lp), (dh, _, dp) = a.luister.rpartition(":"), a.doel.rpartition(":")
    maak_server((lh, int(lp)), (dh, int(dp)), a.log).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
