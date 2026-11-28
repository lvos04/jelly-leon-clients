"""F5-S2 (g). Lees de webrol en de door de telefoon gemelde profielen tijdens een gewone compat-run."""

from __future__ import annotations

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .emulator import Emulator
from .scenario import GESLAAGD, MISLUKT
from .server import TestServer, docker

CLIENT = "Jellyfin for Android"
OFFICIELE_VERSIE = "2.7.3"  # de release die compat/apk.py op sha256 vastzet
WEBMETING = re.compile(
    r"^JLC-F5-S2 shell=(aanwezig|afwezig) marker=(waar|ontbreekt|ongeldig) doorgegeven=(true|false)(?:, |$)"
)
PROFIELLOG = "Jellyfin.Api.Controllers.MediaInfoController: GetPostedPlaybackInfo profile: "


def voeg_webmeting_toe(server: TestServer) -> None:
    """Voeg de meetcode toe aan de webpagina van uitsluitend deze wegwerpcontainer, vóór de app inlogt."""
    index = f"{server.naam}:/jellyfin/jellyfin-web/index.html"
    script = Path(__file__).with_suffix(".js").read_bytes()
    with TemporaryDirectory(dir=server.map / "cache") as mapnaam:
        kopie = Path(mapnaam) / "index.html"
        docker("cp", index, str(kopie))
        pagina = kopie.read_bytes()
        # De gebundelde HTML kan optionele sluittags weglaten. Achter de bestaande inhoud mag ook een script staan.
        positie = pagina.lower().find(b"</body>")
        if positie < 0:
            positie = len(pagina)
        kopie.write_bytes(pagina[:positie] + b"<script>" + script + b"</script>" + pagina[positie:])
        docker("cp", str(kopie), index)


def lees_webmeting(emu: Emulator, pakket: str) -> dict[str, Any]:
    pid = emu.adb("shell", "pidof", pakket).stdout.strip()
    if not pid.isdecimal():
        return {}
    log = emu.adb("logcat", "-d", "--pid", pid, "-v", "raw", "-e", "^JLC-F5-S2 ", "WebView:I", "*:S")
    metingen = {m.groups() for regel in log.stdout.splitlines() if (m := WEBMETING.match(regel))}
    if log.returncode or len(metingen) != 1:
        return {}
    shell, marker, doorgegeven = metingen.pop()
    return {"shell": shell, "marker": marker, "profiel_doorgegeven": doorgegeven == "true"}


def webrol(sessie: dict[str, Any], web: dict[str, Any]) -> str:
    """Herken alleen de twee onderzochte Android-webweergaven. De bediende APK is het onafhankelijke orakel."""
    if (
        sessie.get("Client") != CLIENT or sessie.get("SupportsMediaControl") is not True
        or web.get("shell") != "aanwezig" or web.get("profiel_doorgegeven") is not True
    ):
        return "onbekend"
    if web.get("marker") == "waar":
        return "Jelly Leon-app"
    if web.get("marker") == "ontbreekt" and sessie.get("ApplicationVersion") == OFFICIELE_VERSIE:
        return "officiële app met serverweb"
    return "onbekend"


def profielnaam(profiel: Any) -> str:
    if not isinstance(profiel, dict):
        return "niet gemeld"
    naam = profiel.get("Name")
    if not naam:
        return "naamloos"
    # Alleen bekende namen in het bewijs. Andere app- of apparaatgegevens uit het profiel blijven lokaal.
    return naam if naam in (CLIENT, "ExoPlayer Stub", "Android External Player Stub") else "overig"


def geposte_profielen(log: str) -> list[str]:
    namen = set()
    for regel in log.splitlines():
        _, gevonden, tekst = regel.partition(PROFIELLOG)
        if gevonden:
            try:
                profiel = json.loads(tekst)
            except ValueError:
                continue
            if isinstance(profiel, dict) and profiel:
                namen.add(profielnaam(profiel))
    return sorted(namen)


def beoordeel(
    sessie: dict[str, Any], web: dict[str, Any], profielen: list[str], afspeelsessies: list[dict[str, Any]],
    item_id: str, bediend: str,
) -> dict[str, Any]:
    rol = webrol(sessie, web)
    verwacht = {"officieel": "officiële app met serverweb", "fork": "Jelly Leon-app"}[bediend]
    native_sessie = any(
        s.get("SupportsMediaControl") is False and s.get("Client") == CLIENT
        and s.get("ApplicationVersion") == sessie.get("ApplicationVersion")
        and (s.get("NowPlayingItem") or {}).get("Id") == item_id
        for s in afspeelsessies
    )
    native_speler = native_sessie and CLIENT in profielen
    return {
        "uitkomst": GESLAAGD if rol == verwacht and native_speler else MISLUKT,
        "rol_webweergave": rol,
        "verwachte_rol": verwacht,
        "sessieprofiel": profielnaam((sessie.get("Capabilities") or {}).get("DeviceProfile")),
        "playbackinfo_profielen": profielen,
        "native_afspeelsessie": native_sessie,
        "rol_native_speler": "stock-native" if native_speler else "onbekend",
        "nativeshell": web or "geen eenduidige meting",
    }
