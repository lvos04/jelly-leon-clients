"""F6-S1 met gesimuleerde appverzoeken, schermen en sessies. Hiervoor start geen emulator."""

from __future__ import annotations

import json
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from compat import cli
from compat import scenario as sc
from compat import segmentproef as proef
from compat.hoofdstukfilm import HoofdstukServer
from compat.jfapi import TICKS


def test_afgerond_appverzoek_is_gebonden_aan_tijdvak_methode_en_item(tmp_path):
    item, ander = uuid4(), uuid4()
    log = tmp_path / "verzoeken"
    assert proef.app_statussen(log, 0, item.hex) == []
    log.write_text(f"GET /MediaSegments/{item} 200\n")
    begin = log.stat().st_size
    with log.open("a") as f:
        f.write(f"GET /MediaSegments/{ander} 200\nPOST /MediaSegments/{item} 200\n")
        f.write(f"GET /MediaSegments/{item.hex} 403\nGET /MediaSegments/{item} 200\n")
    assert proef.app_statussen(log, begin, item.hex) == [403, 200]


def test_log_en_mount_van_de_wegwerpserver(tmp_path):
    server = HoofdstukServer("proef", werk=tmp_path, corpus=tmp_path / "film", ruim_verweesd=False)
    (server.map / "config").mkdir(parents=True)
    server.schrijf_logconfig()
    log = json.loads((server.map / "config/config/logging.default.json").read_text())["Serilog"]
    assert server.koppelingen() == ["-v", f"{tmp_path / 'film'}:/media/films:ro"]
    assert not server.netwerk.ruim_verweesd
    expressie = log["Filter"][0]["Args"]["expression"]
    assert "Host = 'testserver:8096'" in expressie and "Method = 'GET'" in expressie
    assert "StartsWith(Path, '/MediaSegments/')" in expressie and "IsDefined(StatusCode)" in expressie
    assert log["WriteTo"][0]["Args"]["outputTemplate"] == "{Method:l} {Path:l} {StatusCode}{NewLine}"


@pytest.mark.parametrize(("aan", "actieve_knop", "http", "pakket", "goed"), [
    (True, True, 200, "gekozen", True),
    (False, False, 200, "gekozen", True),
    (True, False, 200, "gekozen", False),
    (False, True, 200, "gekozen", False),
    (False, False, 403, "gekozen", False),
    (False, False, None, "gekozen", False),
    (False, False, 200, "ander", False),
])
def test_hervatten_en_segmenten_van_de_bediende_app(tmp_path, monkeypatch, aan, actieve_knop, http, pakket, goed):
    item, log = str(uuid4()), tmp_path / "verzoeken"
    film = {"Id": item}
    sessie = {"Id": "sessie", "ApplicationVersion": "proef", "Client": "Jellyfin Android TV"}
    klok = [0]
    volger = Mock()
    volger.bestuurbaar.return_value = sessie

    def sessies():
        return [{**sessie, "NowPlayingItem": film, "PlayState": {
            "PlayMethod": "DirectPlay", "PositionTicks": (60 + klok[0]) * TICKS,
        }}]

    def scherm():
        klok[0] += 1
        knop = actieve_knop and 12 <= klok[0] < 20
        return [SimpleNamespace(pakket=pakket, label="Skip" if knop else "Speler")]

    def hervat(*_):
        if http is not None:
            log.write_text(f"GET /MediaSegments/{item} {http}\n")
        return True

    volger.sessies.side_effect = sessies
    monkeypatch.setattr(proef.android, "Volger", lambda *_: volger)
    monkeypatch.setattr(proef.android, "dpad_kies", hervat)
    monkeypatch.setattr(proef.android, "stop", lambda *_: True)
    monkeypatch.setattr(proef.time, "monotonic", lambda: klok[0])
    monkeypatch.setattr(proef.time, "sleep", lambda _: None)
    emu = Mock()
    emu.dump.side_effect = scherm
    server = SimpleNamespace(jf=Mock(), kijker_id="proef", verzoeklog=log)
    server.jf.userdata.return_value = {"PlaybackPositionTicks": 94 * TICKS, "IsFavorite": True}
    stappen = proef.afspelen(server, emu, film, {"versionName": "proef", "pakket": "gekozen"}, aan)
    assert stappen["hervatten"]["uitkomst"] == stappen["hervatpunt_bewaard"]["uitkomst"] == sc.GESLAAGD
    assert (sc.eindoordeel(stappen, proef.VEREIST)["validatie"] == "Sim-geslaagd") == goed


def test_lege_of_gemiste_schermen_zijn_geen_negatief_bewijs():
    for schermen in ([], [(70, False), (83, False)], [(75, False)]):
        assert proef.beoordeel_scherm(schermen, False)["uitkomst"] == sc.MISLUKT


@pytest.mark.parametrize(("metingen", "wissel"), [
    ([(0, 60), (7, 67), (14, 74), (21, 81), (23, 83)], False),
    ([(0, 60), (7, 67), (14, 74), (21, 81), (23, 83), (24, 93), (25, 94)], False),
    ([(0, 60), (7, 67), (14, 74), (21, 81), (28, 88), (34, 94)], True),
])
def test_voortijdig_stoppen_sprong_na_de_knop_of_methodewissel_faalt(metingen, wissel):
    monsters = []
    for tijd, positie in metingen:
        methode = "Transcode" if wissel and positie > 83 else "DirectPlay"
        staat = {"PositionTicks": positie * TICKS, "PlayMethod": methode}
        monsters.append(sc.monster({"NowPlayingItem": {"Id": "film"}, "PlayState": staat}, tijd))
    assert proef.beoordeel_doorlopend_intro(monsters, "film")["uitkomst"] == sc.MISLUKT


@pytest.mark.parametrize(("stand", "afwijking"), [("stock", False), ("aan", False), ("uit", False), ("uit", True)])
def test_meting_schakelt_een_bevestigde_publicatie_uit_en_bewaakt_kijkgegevens(tmp_path, monkeypatch, stand, afwijking):
    server = MagicMock()
    server.__enter__.return_value = server
    server.richt_film_in.return_value = ({"Id": "proef"}, "bibliotheek", Mock())
    voor = {"PlaybackPositionTicks": 60 * TICKS, "IsFavorite": True}
    server.jf.userdata.side_effect = [voor, {**voor, "IsFavorite": False} if afwijking else voor]
    monkeypatch.setattr(proef, "HoofdstukServer", lambda *_, **_kw: server)
    volgorde = []
    monkeypatch.setattr(proef, "publiceer", lambda *_: volgorde.append("publiceer"))
    monkeypatch.setattr(proef, "schakel", lambda _, aan: volgorde.append(("schakel", aan)))

    def antwoord(_lezer, _item, aan):
        volgorde.append(("gelezen", aan))
        return {"aantal": int(aan)}

    monkeypatch.setattr(proef, "publieksantwoord", antwoord)
    emu = Mock()
    emu.geheugen.return_value = {"oom_kill": 0}
    emu.pakketversie.return_value = "test"
    monkeypatch.setattr(proef, "Emulator", lambda *_, **_kw: emu)
    monkeypatch.setattr(proef.android, "inloggen_tv", lambda *_: {"uitkomst": sc.GESLAAGD})
    monkeypatch.setattr(proef, "afspelen", lambda *_: {s: {"uitkomst": sc.GESLAAGD} for s in proef.VEREIST})
    doel = {"pakket": "gekozen", "versionName": "test", "pad": str(tmp_path / "proef.apk")}
    if afwijking:
        with pytest.raises(proef.Proeffout, match="kijkgegevens veranderden"):
            proef.meet(tmp_path, "image", stand, doel)
        emu.start.assert_not_called()
    else:
        assert proef.meet(tmp_path, "image", stand, doel)["uitkomst"] == sc.GESLAAGD
        emu.stop.assert_called_once()
    assert volgorde == {
        "stock": [("gelezen", False)], "aan": ["publiceer", ("gelezen", True)],
        "uit": ["publiceer", ("gelezen", True), ("schakel", False), ("gelezen", False)],
    }[stand]
    server.__exit__.assert_called_once()


def goede_rij():
    return {"uitkomst": sc.GESLAAGD, "publieksantwoord": {"sha256": "zelfde"},
            "stappen": {"afspelen": {"methode": "DirectPlay"}}}


def test_vergelijk_vereist_drie_metingen_zelfde_afspelen_en_volledig_antwoord():
    rijen = {s: goede_rij() for s in proef.STANDEN}
    assert proef.vergelijk(rijen)["uitkomst"] == sc.GESLAAGD
    rijen["uit"]["publieksantwoord"]["sha256"] = "afwijkend"
    assert proef.vergelijk(rijen)["uitkomst"] == sc.MISLUKT
    rijen["uit"] = goede_rij()
    rijen["aan"]["stappen"]["afspelen"]["methode"] = "Transcode"
    assert proef.vergelijk(rijen)["uitkomst"] == sc.MISLUKT
    rijen["aan"] = goede_rij()
    rijen["stock"]["uitkomst"] = sc.MISLUKT
    assert proef.vergelijk(rijen)["uitkomst"] == sc.MISLUKT
    del rijen["stock"]
    assert proef.vergelijk(rijen)["uitkomst"] == sc.MISLUKT


@pytest.mark.parametrize(("stackslot", "oom"), [(False, False), (True, False), (True, True)])
def test_cli_meet_beide_apks_onder_slot_en_stopt_na_oom(tmp_path, monkeypatch, stackslot, oom):
    werkmap = tmp_path / "werk"
    monkeypatch.setattr(proef, "WERK", werkmap)
    monkeypatch.setattr(cli, "image_herkomst", lambda i: {"image_id": i})
    monkeypatch.delenv("STACKSLOT", raising=False)
    if stackslot:
        monkeypatch.setenv("STACKSLOT", "2")
    bezet, cellen = [], []

    @contextmanager
    def slot(naam, _log):
        bezet.append(naam)
        yield
        assert bezet.pop() == naam

    def meet(_werk, image, stand, doel):
        assert bezet == (["gradle.lock"] if stackslot else ["stack.lock", "gradle.lock"])
        assert image == ("stockimage" if stand == "stock" else "forkimage")
        cellen.append((doel["rol"], stand))
        return {"uitkomst": sc.MISLUKT, "geheugen": {"oom_kill": 1}} if oom else goede_rij()

    monkeypatch.setattr(proef.bewijs, "slot", slot)
    monkeypatch.setattr(proef, "maak_film", lambda p: p.mkdir())
    monkeypatch.setattr(proef.apk, "sha256", lambda _: "film")
    voorbereiden = Mock(return_value={"androidtv": {r: {"rol": r, "sha256": r} for r in proef.ROLLEN}})
    monkeypatch.setattr(proef.apk, "bereid_voor", voorbereiden)
    monkeypatch.setattr(proef, "meet", meet)
    rapport = tmp_path / "uit.json"
    assert proef.run("forkimage", "stockimage", rapport, tmp_path, tmp_path) == (1 if oom else 0)
    assert voorbereiden.call_args.kwargs == {"apps": ("androidtv",)}
    inhoud = json.loads(rapport.read_text())
    verwacht = [(r, s) for r in ("fork", "officieel") for s in ("stock", "aan", "uit")]
    assert cellen == (verwacht[:1] if oom else verwacht)
    assert inhoud["validatie"] == ("Sim-mislukt" if oom else "Sim-geslaagd")
    if oom:
        assert inhoud["resultaten"]["officieel"]["uit"]["uitkomst"] == "NIET GEDRAAID"
    assert not list(werkmap.iterdir())
