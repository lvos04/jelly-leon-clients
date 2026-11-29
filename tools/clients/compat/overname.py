"""JLT-70, emulatordeel: na een overname vanuit Emby hervat een overgenomen gebruiker in de telefoon-app op het
overgenomen punt.

Invoer is de privéoverdracht van S-P40-32 (jelly-leon ``proefrun.py --clientproef``): ``clientproef.json``
(schema ``jelly-leon/clientproef/1``) met ``config/`` en ``media/`` ernaast. Alles wordt vóór de serverstart
gecontroleerd (schema, paden, rechten, herkomst van de image). Per bediende app start een verse werkkopie van de
datamap (``/config``), de media alleen-lezen op ``/data/media`` en een lege ``/cache``; het pakket zelf wordt nooit
beschreven. Eerst moet via de
API het hervatpunt van elke gebruiker exact gelijk zijn aan ``verwacht_ticks``; daarna logt een gewone (geen beheerder)
overgenomen gebruiker in en hervat met de eigen knop van de app (marge van de hervatproef, ± 10 s).

    python3 tools/clients/client_compat.py android --image <jelly-leon-image> --overname-overdracht <clientproef.json>
"""

from __future__ import annotations

import json
import re
import shutil
import stat
from pathlib import Path
from typing import Any

from . import scenario as sc
from .android import CLIENTNAAM, Volger, inloggen_telefoon, log, stap_uit, stop
from .emulator import Emulator
from .jfapi import TICKS, HttpFout
from .server import TestServer

SCHEMA = "jelly-leon/clientproef/1"
VELDEN = {"schema", "image", "datamap", "media", "gebruikers"}
GEBRUIKER_VELDEN = {"naam", "wachtwoord", "item_id", "verwacht_ticks"}
# Wat `adb shell input text` betrouwbaar typt; een leidend '-' zou als optie gelezen kunnen worden.
TYPBAAR = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*")
VEREIST = ["server_hervatpunt", "naast_officieel", "inloggen", "hervatten", "netwerkafscherming", "geheugen"]


def lees_overdracht(pad: Path, image: str, repo: Path) -> dict[str, Any]:
    """Schema-, pad- en herkomstcontrole (fail-closed, ValueError). Geeft de overdracht met ``pakket`` (de map)."""
    if pad.is_symlink() or not pad.is_file():
        raise ValueError("de overdracht is geen gewoon bestand")
    pakket = pad.parent.resolve()
    if pakket.is_relative_to(repo.resolve()):
        raise ValueError("het overdrachtspakket ligt in de repo; het hoort privé en lokaal buiten de werkboom")
    if stat.S_IMODE(pad.stat().st_mode) & 0o077 or stat.S_IMODE(pakket.stat().st_mode) & 0o077:
        raise ValueError("clientproef.json en de pakketmap mogen alleen voor de eigenaar toegankelijk zijn")
    data = json.loads(pad.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or set(data) != VELDEN or data["schema"] != SCHEMA or data["datamap"] != "config"
            or data["media"] != "media" or not isinstance(data["image"], str)):
        raise ValueError("onbekend schema of veld in de overdracht")
    if data["image"] != image:
        raise ValueError(f"herkomst: de overdracht hoort bij image {data['image']!r}, niet bij {image!r}")
    gebruikers = data["gebruikers"]
    if not isinstance(gebruikers, list) or not gebruikers:
        raise ValueError("de overdracht mist de proefgebruikers")
    for g in gebruikers:
        if (not isinstance(g, dict) or set(g) != GEBRUIKER_VELDEN
                or not all(isinstance(g[k], str) and g[k] for k in ("naam", "wachtwoord", "item_id"))
                or type(g["verwacht_ticks"]) is not int or g["verwacht_ticks"] <= 0):
            raise ValueError("ongeldige gebruiker in de overdracht (verwacht_ticks: positief geheel getal)")
    for sub in ("config", "media"):
        map_ = pakket / sub
        if map_.is_symlink() or not map_.is_dir():
            raise ValueError(f"{sub}/ ontbreekt of is een koppeling")
        if any(p.is_symlink() for p in map_.rglob("*")):
            raise ValueError(f"{sub}/ bevat een koppeling; alleen gewone bestanden en mappen")
    return {**data, "pakket": pakket}


class OvernameServer(TestServer):
    """Testserver op een werkkopie van de overgedragen datamap; media alleen-lezen op /data/media."""

    def __init__(self, image: str, pakket: Path, **kw: Any) -> None:
        super().__init__(image, **kw)
        self.pakket = pakket

    def vul_datamap(self) -> None:
        shutil.copytree(self.pakket / "config", self.map / "config", dirs_exist_ok=True)

    def koppelingen(self) -> list[str]:
        return ["-v", f"{self.pakket / 'media'}:/data/media:ro"]


def controleer_server(jf: Any, gebruikers: list[dict[str, Any]]) -> dict[str, Any]:
    """Elke gebruiker meldt zich via de API aan; zijn hervatpunt moet exact ``verwacht_ticks`` zijn (> 0, niet gezien).
    De beheerder wordt het harnasaccount, de eerste gewone gebruiker met een typbaar wachtwoord gaat de emulator in."""
    rijen, beheerder, kandidaat = [], None, None
    for g in gebruikers:
        rij: dict[str, Any] = {"naam": g["naam"], "verwacht_ticks": g["verwacht_ticks"]}
        rijen.append(rij)
        try:
            auth = jf.anoniem.doe(
                "POST", "/Users/AuthenticateByName", body={"Username": g["naam"], "Pw": g["wachtwoord"]}
            )
        except HttpFout as fout:
            rij.update(uitkomst=sc.MISLUKT, reden=f"niet ingelogd (HTTP {fout.status})")
            continue
        rij["beheerder"] = bool(auth["User"].get("Policy", {}).get("IsAdministrator"))
        rij["user_id"] = auth["User"]["Id"]
        if rij["beheerder"] and beheerder is None:
            beheerder = g
        elif not rij["beheerder"] and kandidaat is None and TYPBAAR.fullmatch(g["wachtwoord"]):
            kandidaat = g
    if beheerder is None:
        return stap_uit(False, reden="geen beheerder in de overdracht die zich kan aanmelden", gebruikers=rijen)
    jf.login_admin(beheerder["naam"], beheerder["wachtwoord"])
    for g, rij in zip(gebruikers, rijen, strict=True):
        if "user_id" not in rij:
            continue
        data = jf.userdata(rij["user_id"], g["item_id"])
        rij["server_ticks"], rij["gezien"] = data.get("PlaybackPositionTicks"), data.get("Played")
        ok = rij["server_ticks"] == g["verwacht_ticks"] > 0 and not rij["gezien"]
        rij["uitkomst"] = sc.GESLAAGD if ok else sc.MISLUKT
        if not ok:
            rij["reden"] = f"hervatpunt op de server {rij['server_ticks']} ≠ verwacht {g['verwacht_ticks']} (of gezien)"
    ok = all(r["uitkomst"] == sc.GESLAAGD for r in rijen) and kandidaat is not None
    reden = "niet elk hervatpunt exact" if kandidaat else "geen gewone gebruiker met typbaar wachtwoord"
    reden = {} if ok else {"reden": reden}
    return {**stap_uit(ok, gebruikers=rijen, **reden), "emulatorgebruiker": kandidaat}


def run(
    image: str, overdracht: dict[str, Any], apks: dict[str, Any], bediend: str, geheugen_gib: float = 4
) -> dict[str, Any]:
    """Eén verse werkkopie en één telefoon-emulator voor de bediende app (fork of officieel)."""
    fork, officieel = apks["android"]["fork"], apks["android"]["officieel"]
    doel = fork if bediend == "fork" else officieel
    res: dict[str, Any] = {"bediend": bediend, "client": f"android {doel['versionName']} ({bediend}, {doel['pakket']})",
                           "emulator": "telefoon", "stappen": {}}
    st = res["stappen"]
    server = OvernameServer(image, overdracht["pakket"])
    emu = None
    try:
        server.start()
        assert server.jf
        jf = server.jf
        controle = controleer_server(jf, overdracht["gebruikers"])
        g = controle.pop("emulatorgebruiker")
        st["server_hervatpunt"] = controle
        res["server"] = {"versie": server.info.get("Version"), "image_id": server.image_id()}
        if controle["uitkomst"] == sc.GESLAAGD:
            emu = Emulator("telefoon", Path(fork["pad"]).parent, geheugen_gib=geheugen_gib, netwerk=server.netwerk)
            _emulatordeel(emu, jf, server, g, doel, fork, officieel, st)
    except Exception as fout:  # noqa: BLE001 - eerlijk in het bewijs
        res["fout"] = f"{type(fout).__name__}: {str(fout)[:600]}"
    finally:
        if emu is not None:
            res["geheugen"] = emu.geheugen()
            st["netwerkafscherming"] = emu.afscherming or stap_uit(False, reden="niet gemeten")
            emu.stop()
            oom = res["geheugen"].get("oom_kill")  # None = niet gemeten: fail-closed zoals android.run
            reden = {} if oom == 0 else {"reden": f"OOM-kill of geen meting ({geheugen_gib} GiB)"}
            st["geheugen"] = stap_uit(oom == 0, **reden)
        server.verwijder()  # alleen de werkkopie; het pakket blijft tot het bewust wordt opgeruimd
    res["oordeel"] = sc.eindoordeel(st, VEREIST)
    return res


def _emulatordeel(emu: Emulator, jf: Any, server: TestServer, g: dict[str, Any], doel: dict[str, Any],
                  fork: dict[str, Any], officieel: dict[str, Any], st: dict[str, Any]) -> None:
    emu.start()
    installatie = {"officieel": emu.installeer(Path(officieel["pad"])), "fork": emu.installeer(Path(fork["pad"]))}
    pakketten = emu.pakketten("org.jellyfin")
    st["naast_officieel"] = stap_uit(fork["pakket"] in pakketten and officieel["pakket"] in pakketten,
                                     pakketten=pakketten, installatie=installatie)
    st["inloggen"] = inloggen_telefoon(emu, doel["pakket"], server.intern_url, g["wachtwoord"], gebruiker=g["naam"])
    st["inloggen"]["gebruiker"] = g["naam"]
    volger = Volger(jf, CLIENTNAAM["android"], gebruiker=g["naam"])
    sessie = volger.bestuurbaar() if st["inloggen"]["uitkomst"] == sc.GESLAAGD else None
    if sessie is None:
        st["inloggen"].update(uitkomst=sc.MISLUKT, reden=st["inloggen"].get("reden", "geen bestuurbare sessie"))
        return
    log(f"overname: ingelogd als {g['naam']}")
    item = jf.a.doe("GET", f"/Items/{g['item_id']}", {"userId": sessie["UserId"]})
    jf.toon(volger.id(), item)
    knop = emu.wacht_op(r"^Resume$", timeout=30)
    if knop is None:
        st["hervatten"] = stap_uit(False, reden=f"geen hervatknop op de detailpagina: {emu.teksten()}")
        return
    emu.tik(knop)
    monsters = volger.volg(g["item_id"], 25, minimaal_s=6)
    st["hervatten"] = {**sc.beoordeel_hervatten(monsters, g["item_id"], g["verwacht_ticks"] / TICKS),
                       "item": item.get("Name"), "verwacht_ticks": g["verwacht_ticks"]}
    log(f"overname: hervatten {st['hervatten']['uitkomst']} ({st['hervatten'].get('afwijking_s')} s)")
    stop(emu, "android", jf, {}, volger)
