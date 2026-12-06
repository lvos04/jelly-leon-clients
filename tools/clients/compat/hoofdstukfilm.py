"""De synthetische film en de wegwerpserver voor F6-S1 (B03-071)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
from pathlib import Path
from uuid import UUID, uuid4

from .jfapi import TICKS, Http
from .netwerk import SERVER_ALIAS, SERVER_POORT
from .server import BEHEERDER, KIJKER, TestServer

FILM = "Hoofdstukproef.mp4"
HERVAT_S, INTRO_S, EINDE_S, DUUR_S = 60, 72, 92, 360
BASIS = "/media/v1/segments"
TV_TYPEN = ("Intro", "Outro", "Preview", "Recap", "Commercial")  # herhaalde parameter; kommastring geeft HTTP 400


class Proeffout(RuntimeError):
    """Fout over een proefvoorwaarde die zonder verzoekinhoud in het bewijs mag."""


def maak_film(map_: Path) -> None:
    map_.mkdir()
    metadata = ";FFMETADATA1\n"
    for naam, begin, eind in (("Vooraf", 0, INTRO_S), ("Intro", INTRO_S, EINDE_S), ("Verhaal", EINDE_S, DUUR_S)):
        metadata += f"[CHAPTER]\nTIMEBASE=1/1\nSTART={begin}\nEND={eind}\ntitle={naam}\n"
    subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "color=s=160x90:r=10",
         "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-f", "ffmetadata", "-i", "pipe:0",
         "-map", "0:v", "-map", "1:a", "-map_chapters", "2", "-c:v", "libx264", "-preset", "ultrafast",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-threads", "1", "-t", str(DUUR_S), str(map_ / FILM)],
        input=metadata, text=True, check=True, timeout=120,
    )


class HoofdstukServer(TestServer):
    gebruiker = "568:568"  # anders geeft de module 503 geheim_niet_beschikbaar; stock draait gelijk mee

    def koppelingen(self) -> list[str]:
        # De module controleert de mount van de bibliotheek zelf.
        return ["-v", f"{self.corpus}:/media/films:ro"]

    def schrijf_logconfig(self) -> None:
        """Bewaar alleen methode, itempad en status van voltooide appverzoeken op het eigen testnetwerk."""
        bron = "Microsoft.AspNetCore.Hosting.Diagnostics"
        filter_ = (f"SourceContext = '{bron}' and Host = '{SERVER_ALIAS}:{SERVER_POORT}' and Method = 'GET' "
                   "and StartsWith(Path, '/MediaSegments/') and IsDefined(StatusCode)")
        config = self.map / "config" / "config"
        config.mkdir()
        serilog = {
            "Using": ["Serilog.Expressions", "Serilog.Sinks.File"],
            "MinimumLevel": {"Default": "Warning", "Override": {bron: "Information"}},
            "Filter": [{"Name": "ByIncludingOnly", "Args": {"expression": filter_}}],
            "WriteTo": [{"Name": "File", "Args": {
                "path": "/cache/segmentverzoeken.log", "outputTemplate": "{Method:l} {Path:l} {StatusCode}{NewLine}",
            }}],
        }
        (config / "logging.default.json").write_text(json.dumps({"Serilog": serilog}), encoding="utf-8")

    @property
    def verzoeklog(self) -> Path:
        return self.map / "cache" / "segmentverzoeken.log"

    def richt_film_in(self) -> tuple[dict, str, Http]:
        assert self.jf
        jf = self.jf
        jf.wizard(BEHEERDER, self.beheer_ww)
        jf.bibliotheek("Hoofdstukproef", "movies", ["/media/films"])
        jf.scan(verwacht_minimaal=1)
        self.kijker_id = jf.gebruiker(KIJKER, self.kijker_ww)
        film, = jf.items(self.kijker_id)
        if film["Path"] != f"/media/films/{FILM}":
            raise Proeffout("De bibliotheek bevat een andere film dan de hoofdstukproef.")
        bib, = (b for b in jf.a.doe("GET", "/Library/VirtualFolders") if b["Name"] == "Hoofdstukproef")
        # Apart apparaat voor de onafhankelijke meting als dezelfde kijker. Alleen de tv-app gebruikt de netwerkalias.
        lezer = Http(self.url, {"Authorization": 'MediaBrowser Client="F6-proef", Device="Lezer", '
                                                'DeviceId="f6-lezer", Version="1"'})
        auth = lezer.doe("POST", "/Users/AuthenticateByName", body={"Username": KIJKER, "Pw": self.kijker_ww})
        lezer.headers["Authorization"] += f', Token="{auth["AccessToken"]}"'
        return film, bib["ItemId"], lezer


def schakel(beheer: Http, aan: bool, slug: str = "segments") -> None:
    pad = "/media/v1/modules"
    status, _, koppen = beheer.verzoek("GET", pad)
    if status != 200 or not koppen.get("etag"):
        raise Proeffout("Het moduleoverzicht of de ETag ontbreekt.")
    antwoord = beheer.doe("PUT", f"{pad}/{slug}", body={"enabled": aan}, headers={
        "If-Match": koppen["etag"], "Idempotency-Key": str(uuid4()),
    })
    if [m["enabled"] for m in antwoord["items"] if m["slug"] == slug] != [aan]:
        raise Proeffout("De server bevestigde de gevraagde modulestand niet.")


def publicatiestand(beheer: Http, bib: str, stand: str) -> None:
    pad = BASIS + "/publication"
    body = {"library_id": bib, "mode": stand}
    if stand == "published":
        body["override_reason"] = "Het introhoofdstuk op de synthetische proeffilm is gecontroleerd."
    voorbeeld = beheer.doe("PUT", pad, body={**body, "dry_run": True}, headers={"Idempotency-Key": str(uuid4())})
    beheer.doe("PUT", pad, body={**body, "dry_run": False, "preview_hash": voorbeeld["preview_hash"]},
               headers={"Idempotency-Key": str(uuid4())})


def hoofdstuk_aanwezig(antwoord: dict, item: str, stand: str) -> bool:
    if (antwoord.get("publication") != stand or UUID(antwoord["item_id"]) != UUID(item)
            or antwoord.get("analysis_state") != "ok"):
        return False
    return [(s["jellyfin_type"], s["source"], s["start_ticks"], s["end_ticks"]) for s in antwoord["segments"]] == [
        ("Intro", "chapter", INTRO_S * TICKS, EINDE_S * TICKS)
    ]


def publiceer(beheer: Http, bib: str, item: str) -> None:
    schakel(beheer, True)
    publicatiestand(beheer, bib, "shadow")
    pad = f"{BASIS}/{item}"
    einde = time.monotonic() + 75
    while not hoofdstuk_aanwezig(beheer.doe("GET", pad, {"view": "candidate"}), item, "shadow"):
        if time.monotonic() >= einde:
            raise Proeffout("Het verwachte introhoofdstuk ontbreekt in de schaduwmodus.")
        time.sleep(1)
    publicatiestand(beheer, bib, "published")
    if not hoofdstuk_aanwezig(beheer.doe("GET", pad), item, "published"):
        raise Proeffout("De module publiceerde het verwachte introhoofdstuk niet.")


def publieksantwoord(lezer: Http, item: str, aan: bool) -> dict:
    status, inhoud = lezer.ruw("GET", f"/MediaSegments/{item}", {"includeSegmentTypes": list(TV_TYPEN)})
    if status != 200:
        raise Proeffout(f"De kijker kreeg HTTP {status} op de segmentroute.")
    data = json.loads(inhoud)
    rijen = data["Items"]
    if not isinstance(rijen, list) or data["TotalRecordCount"] != len(rijen):
        raise Proeffout("De segmentroute gaf een onvolledige lijst.")
    vakken = [(r["Type"], r["StartTicks"], r["EndTicks"]) for r in rijen]
    verwacht = [("Intro", INTRO_S * TICKS, EINDE_S * TICKS)] if aan else []
    if vakken != verwacht or any(UUID(r["ItemId"]) != UUID(item) for r in rijen):
        raise Proeffout("De segmenten van de kijker wijken af van de proeffilm.")
    return {"aantal": len(rijen), "tijdvakken": vakken, "sha256": hashlib.sha256(inhoud).hexdigest()}
