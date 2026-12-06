"""S-G4-26: de pure delen van de probeproef (servertelling en oordeel per geval). Hiervoor start geen emulator."""

from __future__ import annotations

import json

import pytest
from compat import cli
from compat import probeproef as proef
from compat import scenario as sc

LOG = (
    "GET /media/v1/devices/self/advice 200 Request finished\n"
    "GET /media/v1/devices/self/advice 404 Request reached the end of the middleware pipeline\n"
    "PUT /media/v1/devices/self/probe 202 Request finished\n"
    "GET /media/v1/devices/self/advice 200 Request finished\n"
    '   GetPostedPlaybackInfo profile: {"Name": null, "CodecProfiles": []}\n'
    "GET /media/v1/devices/self 200 Request finished\n"
)


def test_log_telt_e1_en_e2_en_bewaart_van_het_profiel_alleen_een_hash():
    v = proef.lees_log(LOG)
    assert v["e1_get"] == [200, 200] and v["e2_put"] == [202]
    assert len(v["profiel_sha256"]) == 1 and "CodecProfiles" not in json.dumps(v)


def test_venster_leest_alleen_vanaf_de_positie(tmp_path):
    server = proef.ProbeServer("proef", werk=tmp_path, corpus=tmp_path / "film", ruim_verweesd=False)
    (server.map / "cache").mkdir(parents=True)
    server.verzoeklog.write_text("PUT /media/v1/devices/self/probe 202 Request finished x\n")
    vanaf = server.positie()
    with server.verzoeklog.open("a") as f:
        f.write("GET /media/v1/devices/self/advice 404 Request finished x\n")
    assert proef.venster(server, vanaf) == {"e1_get": [404], "e2_put": [], "profiel_sha256": []}


def test_logconfig_filtert_op_de_app_alias_en_het_profiel(tmp_path):
    server = proef.ProbeServer("proef", werk=tmp_path, corpus=tmp_path / "film", ruim_verweesd=False)
    (server.map / "config").mkdir(parents=True)
    server.schrijf_logconfig()
    log = json.loads((server.map / "config/config/logging.default.json").read_text())["Serilog"]
    expressie = log["Filter"][0]["Args"]["expression"]
    assert "Host = 'testserver:8096'" in expressie and "/media/v1/devices/self/" in expressie
    assert log["MinimumLevel"]["Override"][proef.INFO] == "Debug"


def telling(get=(), put=(), profielen=()):
    return {"e1_get": list(get), "e2_put": list(put), "profiel_sha256": list(profielen)}


SPEELT = {"uitkomst": sc.GESLAAGD}
STOPT = {"uitkomst": sc.MISLUKT}


@pytest.mark.parametrize(("geval", "v", "afspelen", "basis", "goed"), [
    ("positief", telling([200, 200], [202]), SPEELT, None, True),
    ("positief", telling([200], []), SPEELT, None, False),
    ("positief", telling([200], [202, 202]), SPEELT, None, False),
    ("positief", telling([200], [202]), STOPT, None, False),
    ("a_stock", telling([404]), SPEELT, None, True),
    ("a_stock", telling([404, 404]), SPEELT, None, False),
    ("a_stock", telling([404], [404]), SPEELT, None, False),
    ("a_stock", telling([404]), STOPT, None, False),
    ("b_opt_out", telling([200]), None, None, True),
    ("b_opt_out", telling([200], [202]), None, None, False),
    ("c_verruimend", telling([200], [], ["h0"]), SPEELT, "h0", True),
    ("c_verruimend", telling([200], [], ["h1"]), SPEELT, "h0", False),
    ("c_verruimend", telling([200], [], []), SPEELT, "h0", False),
    ("c_verruimend", telling([200], [], ["h0"]), SPEELT, None, False),
    ("c_controle_beperkend", telling([200], [], ["h1"]), SPEELT, "h0", True),
    ("c_controle_beperkend", telling([200], [], ["h0"]), SPEELT, "h0", False),
    ("d_officieel", telling(), SPEELT, None, True),
    ("d_officieel", telling([200]), SPEELT, None, False),
    ("d_officieel", telling(), STOPT, None, False),
])
def test_oordeel_per_geval(geval, v, afspelen, basis, goed):
    assert (proef.beoordeel(geval, v, afspelen, basis)["uitkomst"] == sc.GESLAAGD) is goed


def test_subcommando_zonder_kvm_draait_niet(monkeypatch, tmp_path):
    monkeypatch.setattr(cli.Path, "exists", lambda self: str(self) != "/dev/kvm")
    assert cli.main(["probeproef", "--image", "x", "--debug-apk", str(tmp_path / "a.apk")]) == 2
