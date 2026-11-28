from __future__ import annotations

import json
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from unittest.mock import Mock
from uuid import uuid4

import pytest
from compat import hoofdstukfilm as film
from compat.jfapi import TICKS


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="ffmpeg en ffprobe nodig")
def test_testfilm_heeft_drie_echte_hoofdstukken(tmp_path):
    media = tmp_path / "media"
    film.maak_film(media)
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_chapters", "-show_format", "-of", "json", str(media / film.FILM),
    ]))
    assert float(info["format"]["duration"]) == 360
    assert [(h["tags"]["title"], float(h["start_time"]), float(h["end_time"])) for h in info["chapters"]] == [
        ("Vooraf", 0, 72), ("Intro", 72, 92), ("Verhaal", 92, 360),
    ]


@pytest.fixture
def intro():
    return {"ItemId": str(uuid4()), "Type": "Intro", "StartTicks": 72 * TICKS, "EndTicks": 92 * TICKS}


def meting(item, rijen, aan):
    lezer = Mock()
    inhoud = json.dumps({"Items": rijen, "TotalRecordCount": len(rijen), "StartIndex": 0}).encode()
    lezer.ruw.return_value = 200, inhoud
    uit = film.publieksantwoord(lezer, item, aan)
    lezer.ruw.assert_called_once_with("GET", f"/MediaSegments/{item}", {"includeSegmentTypes": list(film.TV_TYPEN)})
    return uit


def test_segmenttypen_gaan_als_herhaalde_parameter_mee(monkeypatch):
    # De server weigert één kommastring met HTTP 400; alleen herhaalde parameters geven 200.
    urls = []

    def urlopen(verzoek, timeout):
        urls.append(verzoek.full_url)
        raise urllib.error.HTTPError(verzoek.full_url, 403, "", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(film.Proeffout):
        film.publieksantwoord(film.Http("http://proef"), "item", False)
    query = urllib.parse.urlsplit(urls[0]).query
    assert urllib.parse.parse_qs(query) == {"includeSegmentTypes": ["Intro", "Outro", "Preview", "Recap", "Commercial"]}
    assert "%2C" not in query and "," not in query


def test_kijker_ontvangt_alleen_het_introhoofdstuk(intro):
    assert meting(intro["ItemId"], [intro], True)["tijdvakken"] == [("Intro", 72 * TICKS, 92 * TICKS)]
    assert meting(intro["ItemId"], [], False)["aantal"] == 0


@pytest.mark.parametrize("wijziging", [{"Type": "Outro"}, {"StartTicks": 0}, {"EndTicks": 93 * TICKS}])
def test_verkeerde_hoofdstukgrens_of_type_telt_niet(intro, wijziging):
    with pytest.raises(film.Proeffout):
        meting(intro["ItemId"], [{**intro, **wijziging}], True)


def test_ander_item_ontbrekende_of_achtergebleven_publicatie(intro):
    for item, rijen, aan in ((str(uuid4()), [intro], True), (intro["ItemId"], [], True),
                             (intro["ItemId"], [intro], False), (intro["ItemId"], [intro, intro], True)):
        with pytest.raises(film.Proeffout):
            meting(item, rijen, aan)


def test_geweigerde_leesrechten_tellen_nooit_als_leeg_antwoord(intro):
    lezer = Mock()
    lezer.ruw.return_value = 403, b""
    with pytest.raises(film.Proeffout, match="HTTP 403"):
        film.publieksantwoord(lezer, intro["ItemId"], False)


def test_module_moet_bron_en_publicatie_bevestigen(intro):
    vak = {"jellyfin_type": "Intro", "source": "chapter", "start_ticks": 72 * TICKS, "end_ticks": 92 * TICKS}
    item = intro["ItemId"]
    antwoord = {"item_id": item, "analysis_state": "ok", "publication": "published", "segments": [vak]}
    assert film.hoofdstuk_aanwezig(antwoord, item, "published")
    assert not film.hoofdstuk_aanwezig(antwoord, item, "shadow")
    antwoord["segments"] = [{**vak, "source": "manual"}]
    assert not film.hoofdstuk_aanwezig(antwoord, item, "published")


def test_schakelen_gebruikt_de_ontvangen_etag_en_controleert_de_module():
    beheer = Mock()
    beheer.verzoek.return_value = 200, b"", {"etag": '"versie"'}
    beheer.doe.return_value = {"items": [{"slug": "segments", "enabled": False}]}
    film.schakel(beheer, False)
    _, kwargs = beheer.doe.call_args
    assert kwargs["body"] == {"enabled": False}
    assert kwargs["headers"]["If-Match"] == '"versie"'
    with pytest.raises(film.Proeffout, match="modulestand"):
        film.schakel(beheer, True)


def test_publicatie_gebruikt_preview_van_dezelfde_bibliotheek():
    beheer = Mock()
    beheer.doe.side_effect = [{"preview_hash": "proef"}, {"mode": "published"}]
    film.publicatiestand(beheer, "proefbibliotheek", "published")
    voorbeeld, toepassen = beheer.doe.call_args_list
    assert voorbeeld.args == toepassen.args == ("PUT", "/media/v1/segments/publication")
    assert voorbeeld.kwargs["body"]["dry_run"] is True
    assert toepassen.kwargs["body"] == {**voorbeeld.kwargs["body"], "dry_run": False, "preview_hash": "proef"}
    assert toepassen.kwargs["headers"] != voorbeeld.kwargs["headers"]
