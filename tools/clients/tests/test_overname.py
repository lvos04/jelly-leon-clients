"""JLT-70 (S-P40-70): invoer van de overnameoverdracht, de API-controle van het hervatpunt en het emulatorscenario,
zonder Docker, emulator of server."""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from compat import cli, overname
from compat import scenario as sc
from compat.jfapi import HttpFout

IMAGE = "jelly-leon:proef"


def _pakket(tmp_path: Path, **wijzig) -> Path:
    pakket = tmp_path / "clientproef"
    (pakket / "config" / "data").mkdir(parents=True)
    (pakket / "media").mkdir()
    pakket.chmod(0o700)
    data = {"schema": overname.SCHEMA, "image": IMAGE, "datamap": "config", "media": "media",
            "gebruikers": [{"naam": "jlbeheer", "wachtwoord": "Beheer_ww1", "item_id": "i0", "verwacht_ticks": 10},
                           {"naam": "Anna", "wachtwoord": "-begintMetStreep", "item_id": "i1", "verwacht_ticks": 20},
                           {"naam": "Gast", "wachtwoord": "Gast_ww-2", "item_id": "i2", "verwacht_ticks": 470_000_007}]}
    data.update(wijzig)
    pad = pakket / "clientproef.json"
    pad.write_text(json.dumps(data), encoding="utf-8")
    pad.chmod(0o600)
    return pad


def test_geldige_overdracht_wordt_gelezen(tmp_path):
    o = overname.lees_overdracht(_pakket(tmp_path), IMAGE, tmp_path / "repo")
    assert o["pakket"] == (tmp_path / "clientproef").resolve() and len(o["gebruikers"]) == 3


@pytest.mark.parametrize("ticks", [0, -5, True, "20", 1.5, None])
def test_ongeldige_ticks_worden_geweigerd(tmp_path, ticks):
    g = [{"naam": "Gast", "wachtwoord": "x", "item_id": "i", "verwacht_ticks": ticks}]
    with pytest.raises(ValueError, match="verwacht_ticks"):
        overname.lees_overdracht(_pakket(tmp_path, gebruikers=g), IMAGE, tmp_path / "repo")


@pytest.mark.parametrize("geval", ["image", "veld", "schema", "rechten", "koppeling", "in_repo", "geen_media"])
def test_overdracht_wordt_fail_closed_geweigerd(tmp_path, geval):
    pad = _pakket(tmp_path, **({"image": "ander:image"} if geval == "image" else {"extra": 1} if geval == "veld"
                               else {"schema": "jelly-leon/clientproef/2"} if geval == "schema" else {}))
    repo = tmp_path / "repo"
    if geval == "rechten":
        pad.chmod(0o644)
    if geval == "koppeling":
        os.symlink("/etc", pad.parent / "config" / "naar_buiten")
    if geval == "in_repo":
        repo = tmp_path
    if geval == "geen_media":
        (pad.parent / "media").rmdir()
    with pytest.raises(ValueError):
        overname.lees_overdracht(pad, IMAGE, repo)


class NepJf:
    """Server na de overname: wachtwoorden en opgeslagen hervatpunten per gebruiker."""

    def __init__(self, opgeslagen: dict[str, int], wachtwoorden: dict[str, str]) -> None:
        self.opgeslagen, self.ww, self.admin_naam = opgeslagen, wachtwoorden, None
        self.anoniem = SimpleNamespace(doe=self._auth)

    def _auth(self, methode, pad, body=None, **k):
        if self.ww.get(body["Username"]) != body["Pw"]:
            raise HttpFout(401, "Invalid username or password")
        return {"User": {"Id": "u-" + body["Username"], "Policy": {"IsAdministrator": body["Username"] == "jlbeheer"}}}

    def login_admin(self, naam, ww):
        self.admin_naam = naam

    def userdata(self, uid, item_id):
        return {"PlaybackPositionTicks": self.opgeslagen[item_id], "Played": False}


def _gebruikers(tmp_path):
    return overname.lees_overdracht(_pakket(tmp_path), IMAGE, tmp_path / "repo")["gebruikers"]


def _ww(gebruikers):
    return {g["naam"]: g["wachtwoord"] for g in gebruikers}


def test_api_controle_kiest_een_gewone_gebruiker_met_typbaar_wachtwoord(tmp_path):
    gb = _gebruikers(tmp_path)
    jf = NepJf({g["item_id"]: g["verwacht_ticks"] for g in gb}, _ww(gb))
    uit = overname.controleer_server(jf, gb)
    assert uit["uitkomst"] == sc.GESLAAGD and jf.admin_naam == "jlbeheer"
    assert uit["emulatorgebruiker"]["naam"] == "Gast"  # Anna's wachtwoord begint met '-' (niet typbaar)


def test_opgeslagen_nul_of_ander_hervatpunt_laat_de_proef_falen(tmp_path):
    gb = _gebruikers(tmp_path)
    jf = NepJf({"i0": 10, "i1": 20, "i2": 0}, _ww(gb))
    uit = overname.controleer_server(jf, gb)
    assert uit["uitkomst"] == sc.MISLUKT and uit["gebruikers"][2]["server_ticks"] == 0
    jf.opgeslagen["i2"] = 470_000_000  # 0,7 µs ernaast: de API-controle is exact, zonder marge
    assert overname.controleer_server(jf, gb)["uitkomst"] == sc.MISLUKT


def test_verkeerd_wachtwoord_eindigt_als_niet_ingelogd(tmp_path):
    gb = _gebruikers(tmp_path)
    ww = {**_ww(gb), "Gast": "eenAnderWachtwoord"}
    uit = overname.controleer_server(NepJf({g["item_id"]: g["verwacht_ticks"] for g in gb}, ww), gb)
    assert uit["uitkomst"] == sc.MISLUKT and uit["gebruikers"][2]["reden"] == "niet ingelogd (HTTP 401)"


class NepServer:
    def __init__(self, image, pakket, jf):
        self.jf, self.info, self.netwerk, self.intern_url = jf, {"Version": "12.4.0-jl.2"}, None, "http://testserver"
        self.verwijderd = False

    def start(self):
        return self

    def image_id(self):
        return "sha256:proef"

    def verwijder(self):
        self.verwijderd = True


class NepEmu:
    afscherming = {"uitkomst": sc.GESLAAGD}

    def __init__(self, *a, **k):
        self.gestart = False

    def start(self):
        self.gestart = True

    def installeer(self, pad):
        return "Success"

    def pakketten(self, voorvoegsel):
        return ["org.jellyfin.mobile", "org.jellyfin.mobile.jellyleon"]

    def geheugen(self):
        return {"oom_kill": 0}

    def stop(self):
        pass


APKS = {"android": {"fork": {"pad": "/x/f.apk", "pakket": "org.jellyfin.mobile.jellyleon", "versionName": "2.7.3-jl.1"},
                    "officieel": {"pad": "/x/o.apk", "pakket": "org.jellyfin.mobile", "versionName": "2.7.3"}}}


def _run(monkeypatch, tmp_path, opgeslagen=None, login=sc.GESLAAGD):
    overdracht = overname.lees_overdracht(_pakket(tmp_path), IMAGE, tmp_path / "repo")
    gb = overdracht["gebruikers"]
    jf = NepJf(opgeslagen or {g["item_id"]: g["verwacht_ticks"] for g in gb}, _ww(gb))
    jf.toon = lambda *a: pytest.fail("geen afspeelpoging")
    servers, emus = [], []
    monkeypatch.setattr(overname, "OvernameServer", lambda *a, **k: servers.append(NepServer(*a, jf=jf)) or servers[-1])
    monkeypatch.setattr(overname, "Emulator", lambda *a, **k: emus.append(NepEmu()) or emus[-1])
    monkeypatch.setattr(overname, "inloggen_telefoon", lambda *a, **k: {"uitkomst": login, "stappen": []})
    res = overname.run(IMAGE, overdracht, APKS, "officieel")
    return res, servers, emus


def test_run_met_een_verkeerd_wachtwoord_in_de_app_faalt_zonder_afspeelpoging(monkeypatch, tmp_path):
    res, servers, emus = _run(monkeypatch, tmp_path, login=sc.MISLUKT)
    assert res["oordeel"]["validatie"] == "Sim-mislukt" and "inloggen" in res["oordeel"]["mislukte_stappen"]
    assert emus[0].gestart and servers[0].verwijderd


def test_run_met_hervatpunt_nul_op_de_server_start_geen_emulator(monkeypatch, tmp_path):
    res, servers, emus = _run(monkeypatch, tmp_path, opgeslagen={"i0": 10, "i1": 20, "i2": 0})
    assert res["oordeel"]["validatie"] == "Sim-mislukt" and not emus and servers[0].verwijderd
    assert "server_hervatpunt" in res["oordeel"]["mislukte_stappen"]


def test_hervatten_op_nul_in_de_app_is_mislukt():
    rij = [sc.Monster(t=4.0, positie_s=4.0, item_id="i2", sessie="s", gepauzeerd=False, methode="DirectPlay",
                      ondertitel=None, audio=None, transcode=None, client="Jellyfin Android", versie="2.7.3")]
    assert sc.beoordeel_hervatten(rij, "i2", 47.0000007)["uitkomst"] == sc.MISLUKT


def test_cli_weigert_een_ongeldige_overdracht_voor_de_serverstart(monkeypatch, tmp_path, capsys):
    pad = _pakket(tmp_path, image="ander:image")
    monkeypatch.setattr(cli.Path, "exists", lambda self: True)
    monkeypatch.setattr(cli.apk, "bereid_voor", lambda *a: pytest.fail("geen voorbereiding na een weigering"))
    argv = ["android", "--image", IMAGE, "--overname-overdracht", str(pad), "--uit", str(tmp_path / "b.json")]
    assert cli.main(argv) == 2
    assert "overdracht geweigerd: herkomst" in capsys.readouterr().err
