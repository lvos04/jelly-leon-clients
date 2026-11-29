"""F5-S2 (g). Dezelfde clientnaam, sessie en profielen voor twee verschillende Android-webweergaven."""

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from compat import cli, rolproef, server
from compat.scenario import GESLAAGD, MISLUKT

SESSIE = {"Client": "Jellyfin for Android", "ApplicationVersion": "2.7.3", "SupportsMediaControl": True}
WEB = {"shell": "aanwezig", "marker": "ontbreekt", "profiel_doorgegeven": True}
NATIEF = ["Jellyfin for Android"]
AFSPELEND = [{**SESSIE, "SupportsMediaControl": False, "NowPlayingItem": {"Id": "speelfilm"}}]


def test_dezelfde_clientnaam_versie_en_profielen_onderscheiden_de_twee_webrollen_niet():
    officieel = rolproef.beoordeel(SESSIE, WEB, NATIEF, AFSPELEND, "speelfilm", "officieel")
    assert officieel["uitkomst"] == GESLAAGD and officieel["rol_webweergave"] == "officiële app met serverweb"
    assert officieel["sessieprofiel"] == "niet gemeld" and officieel["rol_native_speler"] == "stock-native"
    gemarkeerd = {**WEB, "marker": "waar"}
    assert rolproef.beoordeel(SESSIE, gemarkeerd, NATIEF, AFSPELEND, "speelfilm", "fork")["uitkomst"] == GESLAAGD
    verkeerd = rolproef.beoordeel(SESSIE, gemarkeerd, NATIEF, AFSPELEND, "speelfilm", "officieel")
    assert verkeerd["rol_webweergave"] == "Jelly Leon-app" and verkeerd["uitkomst"] == MISLUKT
    assert rolproef.beoordeel(SESSIE, WEB, NATIEF, AFSPELEND, "speelfilm", "fork")["uitkomst"] == MISLUKT


@pytest.mark.parametrize(("sessie", "web"), [
    ({"ApplicationVersion": "2.7.3-jl.1"}, WEB),  # ook een oudere ongemarkeerde fork valt buiten de pin
    ({"ApplicationVersion": "2.7.4"}, WEB),
    ({"Client": "Jellyfin Web"}, WEB),
    ({"SupportsMediaControl": False}, WEB),  # de native afspeelsessie krijgt de webrol niet
    ({}, {}), ({}, {**WEB, "shell": "afwezig"}), ({}, {**WEB, "marker": "ongeldig"}),
    ({}, {**WEB, "profiel_doorgegeven": False}),
])
def test_onvoldoende_of_tegenstrijdig_bewijs_geeft_geen_officiele_webrol(sessie, web):
    assert rolproef.webrol({**SESSIE, **sessie}, web) == "onbekend"


def test_alleen_bekende_profielnamen_uit_playbackinfo_van_de_server_komen_in_het_bewijs():
    profiel = {"Name": "Jellyfin for Android", "Id": "niet-bewaren"}
    regels = [
        "andere controller: " + json.dumps(profiel),
        rolproef.PROFIELLOG + "null",
        rolproef.PROFIELLOG + "onleesbaar",
        rolproef.PROFIELLOG + json.dumps({"Name": "persoonlijk apparaat"}),
        rolproef.PROFIELLOG + json.dumps(profiel),
    ]
    assert rolproef.geposte_profielen("\n".join(regels)) == ["Jellyfin for Android", "overig"]
    assert rolproef.geposte_profielen(regels[0]) == []
    for profielen in ([], ["ExoPlayer Stub"], ["overig"]):
        uit = rolproef.beoordeel(SESSIE, WEB, profielen, AFSPELEND, "speelfilm", "officieel")
        assert uit["uitkomst"] == MISLUKT and uit["rol_native_speler"] == "onbekend"
    uit = rolproef.beoordeel(SESSIE, WEB, NATIEF, AFSPELEND, "andere film", "officieel")
    assert uit["uitkomst"] == MISLUKT and uit["rol_native_speler"] == "onbekend"


def test_logcat_meet_alleen_het_bediende_proces_en_weigert_tegenstrijdige_metingen():
    regel = "JLC-F5-S2 shell=aanwezig marker=ontbreekt doorgegeven=true, pagina (1)"
    regels = [regel]

    def adb(*args):
        if args == ("shell", "pidof", "org.jellyfin.mobile"):
            return SimpleNamespace(stdout="42\n")
        assert args == ("logcat", "-d", "--pid", "42", "-v", "raw", "-e", "^JLC-F5-S2 ", "WebView:I", "*:S")
        return SimpleNamespace(stdout="\n".join(regels), returncode=0)

    emu = SimpleNamespace(adb=adb)
    assert rolproef.lees_webmeting(emu, "org.jellyfin.mobile") == WEB
    regels.append(regel.replace("ontbreekt", "waar"))
    assert rolproef.lees_webmeting(emu, "org.jellyfin.mobile") == {}
    regels.clear()
    assert rolproef.lees_webmeting(emu, "org.jellyfin.mobile") == {}


def test_meetscript_komt_alleen_in_de_pagina_van_de_wegwerpserver(monkeypatch, tmp_path):
    pagina = tmp_path / "origineel.html"
    pagina.write_bytes(b"<body>serverweb</body>")
    (tmp_path / "cache").mkdir()
    bestemming = "testcontainer:/jellyfin/jellyfin-web/index.html"

    def docker(opdracht, bron, doel):
        assert opdracht == "cp"
        if bron == bestemming:
            shutil.copyfile(pagina, doel)
        else:
            assert doel == bestemming
            shutil.copyfile(bron, pagina)

    monkeypatch.setattr(rolproef, "docker", docker)
    rolproef.voeg_webmeting_toe(SimpleNamespace(naam="testcontainer", map=tmp_path))
    script = Path(rolproef.__file__).with_suffix(".js").read_bytes()
    assert pagina.read_bytes() == b"<body>serverweb<script>" + script + b"</script></body>"
    assert not list((tmp_path / "cache").iterdir())


@pytest.mark.parametrize("meet", [False, True])
def test_profiellog_staat_voor_de_containerstart_alleen_in_de_gevraagde_wegwerpserver(monkeypatch, tmp_path, meet):
    proefserver = server.TestServer("testimage", werk=tmp_path, log_afspeelprofiel=meet)
    configuratie = proefserver.map / "config" / "config" / "logging.json"

    def bij_start():
        assert configuratie.exists() == meet
        if meet:
            verwacht = {"Jellyfin.Api.Controllers.MediaInfoController": "Debug"}
            assert json.loads(configuratie.read_bytes()) == {"Serilog": {"MinimumLevel": {"Override": verwacht}}}

    monkeypatch.setattr(server, "ruim_verweesde_containers", lambda _: [])
    monkeypatch.setattr(server, "vrije_poort", lambda: 0)
    monkeypatch.setattr(proefserver.netwerk, "maak", lambda: None)
    monkeypatch.setattr(proefserver, "_draai", bij_start)
    assert proefserver.start() is proefserver


@pytest.mark.parametrize("bediend", ["fork", "officieel"])
def test_rolproef_gebruikt_twee_telefoonruns_en_eigen_bewijs_per_app(monkeypatch, bediend):
    monkeypatch.setattr(cli.Path, "exists", lambda _pad: True)
    monkeypatch.setattr(cli, "android_cmd", lambda args: args)
    args = cli.main(["android", "--image", "lokaal", "--rolproef", "--bediend", bediend])
    assert args.soorten == args.vergelijk_soorten == "telefoon"
    assert args.uit.name == f"f5-s2-g-telefoon-{bediend}.json"


def test_ontbrekende_stockmeting_maakt_het_rolbewijs_onvolledig(monkeypatch, tmp_path):
    def run(label, image, soort, apks, uitmap, gib, migratie_van, bediend, meet_rol):
        assert meet_rol and soort == "telefoon" and bediend == "officieel"
        if label == "stock":
            return {"oordeel": {"validatie": "Sim-mislukt"}}
        return {"stappen": {"rolherkenning": {"uitkomst": GESLAAGD}}, "oordeel": {"validatie": "Sim-geslaagd"}}

    monkeypatch.setattr(cli.apk, "bereid_voor", lambda *_: {})
    monkeypatch.setattr(cli, "image_herkomst", lambda image: {"image": image})
    monkeypatch.setattr(cli, "corpus_herkomst", list)
    monkeypatch.setattr(cli, "een_android_run", run)
    args = SimpleNamespace(soorten="telefoon", vergelijk_soorten="telefoon", image="jl", stock_image="stock",
                           uit=tmp_path / "rol.json", migratie_van=None, bediend="officieel", rolproef=True,
                           aanvullen=False, alleen_4gib=False)
    assert cli.android_cmd(args) == 0  # exit 0 betekent dat het bewijs is geschreven
    document = json.loads(args.uit.read_text())
    assert document["samenvatting"]["jelly-leon/telefoon"] == "Sim-geslaagd"
    assert document["validatie"] == "Sim-mislukt"
