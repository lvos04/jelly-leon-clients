"""S-G4-26 (B03-069, JLC-0007): capabilityrapport (E2) en profieladvies (E1) op de Android TV-emulator.

Positief: de Jelly Leon-build stuurt na de eerste start één rapport en de server kent het apparaat als Jelly Leon-app.
Negatief: (a) stock-server: geen rapport, afspelen werkt; (b) opt-out aan: geen PUT naar E2; (c) een verruimende regel
verandert het geposte apparaatprofiel niet (controle: een beperkende regel wel); (d) de officiële app stuurt niets naar
E1/E2 en speelt af. Zoals de tv-segmentproef houdt het harnas gradle.lock (en zonder STACKSLOT ook stack.lock) vast.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from . import android, apk, bewijs
from . import scenario as sc
from .emulator import AVDS, Emulator
from .hoofdstukfilm import FILM, HoofdstukServer, Proeffout, maak_film, schakel
from .netwerk import SERVER_ALIAS, SERVER_POORT
from .segmentproef import veilige_reden
from .server import WERK, docker, run_wachtwoorden

ADVIES = "/media/v1/devices/self/advice"
PROBE = "/media/v1/devices/self/probe"
INFO = "Jellyfin.Api.Controllers.MediaInfoController"
# Alleen "Request finished": stock logt een 404 daarnaast nog eens als "end of the middleware pipeline" (gemeten).
VERZOEK_RE = re.compile(r"^(GET|PUT) (/media/v1/devices/self/(?:advice|probe)) (\d{3}) Request finished\b")
PROFIEL = "GetPostedPlaybackInfo profile: "
OPT_OUT = ('<?xml version="1.0" encoding="utf-8" standalone="yes" ?>\n'
           '<map>\n    <boolean name="automatisch_rapport" value="false" />\n</map>\n')
VERRUIMEND = {"direct_play": "allow", "options": {"supportsDolbyVision": True, "maxAudioChannels": 8}}
BEPERKEND = {"direct_play": "deny"}
SQLITE_IMAGE = "python:3.12-slim-bookworm"  # alleen lokaal aanwezig gebruikt; --network none
WACHT_S = 25


class ProbeServer(HoofdstukServer):
    """Logt alleen methode, pad en status van E1/E2 via de netwerkalias van de app, plus het geposte profiel."""

    def schrijf_logconfig(self) -> None:
        bron = "Microsoft.AspNetCore.Hosting.Diagnostics"
        filter_ = (f"(SourceContext = '{bron}' and Host = '{SERVER_ALIAS}:{SERVER_POORT}' "
                   "and StartsWith(Path, '/media/v1/devices/self/') and IsDefined(StatusCode)) "
                   f"or (SourceContext = '{INFO}' and StartsWith(@mt, 'GetPostedPlaybackInfo profile'))")
        config = self.map / "config" / "config"
        config.mkdir()
        serilog = {
            "Using": ["Serilog.Expressions", "Serilog.Sinks.File"],
            "MinimumLevel": {"Default": "Warning", "Override": {bron: "Information", INFO: "Debug"}},
            "Filter": [{"Name": "ByIncludingOnly", "Args": {"expression": filter_}}],
            "WriteTo": [{"Name": "File", "Args": {
                "path": "/cache/probeverzoeken.log",
                "outputTemplate": "{Method:l} {Path:l} {StatusCode} {Message:lj}{NewLine}",
            }}],
        }
        (config / "logging.default.json").write_text(json.dumps({"Serilog": serilog}), encoding="utf-8")

    @property
    def verzoeklog(self) -> Path:
        return self.map / "cache" / "probeverzoeken.log"

    def positie(self) -> int:
        return self.verzoeklog.stat().st_size if self.verzoeklog.exists() else 0


def lees_log(tekst: str) -> dict[str, Any]:
    """Telt E1/E2 per methode met hun statussen; van een gepost profiel alleen de sha256 (geen apparaatgegevens)."""
    advies, probe, profielen = [], [], []
    for regel in tekst.splitlines():
        if m := VERZOEK_RE.match(regel):
            (advies if m[2] == ADVIES else probe).append(int(m[3]))
        elif PROFIEL in regel:
            profielen.append(hashlib.sha256(regel.split(PROFIEL, 1)[1].strip().encode()).hexdigest())
    return {"e1_get": advies, "e2_put": probe, "profiel_sha256": profielen}


def venster(server: ProbeServer, vanaf: int) -> dict[str, Any]:
    if not server.verzoeklog.exists():
        return lees_log("")
    with server.verzoeklog.open("rb") as f:
        f.seek(vanaf)
        return lees_log(f.read().decode("utf-8", "replace"))


def beoordeel(geval: str, v: dict[str, Any], afspelen: dict[str, Any] | None = None,
              basis: str | None = None) -> dict[str, Any]:
    """Het oordeel per geval uit de servertelling (pure functie, getest)."""
    speelt = afspelen is None or afspelen.get("uitkomst") == sc.GESLAAGD
    put, get, profielen = v["e2_put"], v["e1_get"], set(v["profiel_sha256"])
    ok = {
        "positief": put == [202] and bool(get) and all(s == 200 for s in get),
        "a_stock": not put and len(get) <= 1 and all(s == 404 for s in get),
        "b_opt_out": not put and len(get) <= 1,
        "c_verruimend": not put and basis is not None and profielen == {basis},
        "c_controle_beperkend": not put and basis is not None and bool(profielen) and basis not in profielen,
        "d_officieel": not put and not get,
    }[geval]
    return android.stap_uit(ok and speelt, **v, **({"afspelen": afspelen} if afspelen else {}))


def sessie_van(volger: android.Volger, versie: str, timeout: float = 60) -> dict[str, Any] | None:
    einde = time.monotonic() + timeout
    while time.monotonic() < einde:
        rij = [s for s in volger.sessies() if s.get("SupportsMediaControl") and s.get("ApplicationVersion") == versie]
        if rij:
            return max(rij, key=lambda s: s.get("LastActivityDate") or "")
        time.sleep(2)
    return None


def speel(server: ProbeServer, emu: Emulator, film: dict, versie: str) -> dict[str, Any]:
    assert server.jf
    volger = android.Volger(server.jf, android.CLIENTNAAM["androidtv"])
    sessie = sessie_van(volger, versie)
    if sessie is None:
        return android.stap_uit(False, reden="geen bestuurbare sessie van de bediende app")
    server.jf.speel(sessie["Id"], film["Id"])
    monsters = volger.volg(film["Id"], 45, minimaal_s=6)
    android.stop(emu, "androidtv", server.jf, sessie, volger)
    return sc.beoordeel_afspelen(monsters, film["Id"])


def herstart(emu: Emulator, pakket: str) -> bool:
    emu.sh(f"am force-stop {pakket}")
    emu.sh(f"monkey -p {pakket} -c android.intent.category.LEANBACK_LAUNCHER 1 >/dev/null 2>&1")
    return emu.wacht_op(android.THUIS, timeout=90) is not None


def logcat(emu: Emulator) -> list[str]:
    """Alleen de eigen JLC-regels (zonder adressen of tokens)."""
    regels = emu.adb("logcat", "-d", "-v", "raw", "-s", "JellyLeonAdvies").stdout.splitlines()
    return [r for r in regels if r.startswith(("JLC-PROBE", "JLC-ADVIES"))]


def zet_regel(server: ProbeServer, soort: str, effect: dict) -> str:
    """Zet één geleverde regel (scope leeg) voor het Jelly Leon-app-apparaat in de wegwerp-devices.db."""
    # De datamappen van de module zijn alleen voor UID 568 leesbaar: zoeken en schrijven in de wegwerpcontainer.
    script = (
        "import glob,sqlite3,sys,time\n"
        "db=glob.glob('/w/**/devices/devices.db',recursive=True)\n"
        "assert len(db)==1,db\n"
        "v=sqlite3.connect(db[0],timeout=30)\n"
        "rij=v.execute(\"SELECT apparaat FROM device_profile WHERE rol='jelly_leon_app'\").fetchall()\n"
        "assert len(rij)==1,len(rij)\n"
        "v.execute(\"INSERT INTO learned_rule(id,apparaat,soort,scope,effect,staat,bron,beslist_rol,beslist_op,"
        "bijgewerkt)"
        " VALUES(?,?,?,'{}',?,'actief','admin','admin',?,?)\","
        "(sys.argv[1],rij[0][0],sys.argv[2],sys.argv[3],int(time.time()),int(time.time())))\n"
        "v.commit()\n"
    )
    regel = "r_" + secrets.token_hex(16)
    docker("run", "--rm", "--network", "none", "--security-opt", "no-new-privileges", "--cap-drop", "ALL",
           "--user", HoofdstukServer.gebruiker, "-v", f"{server.map / 'config'}:/w", SQLITE_IMAGE,
           "python3", "-I", "-c", script, regel, soort, json.dumps(effect, separators=(",", ":")))
    return regel


def apparaat_rollen(server: ProbeServer, versie: str) -> list[str]:
    """E9 (lijst) en E10 (detail) als beheerder: de rol per apparaat met deze clientversie (zonder ID's)."""
    assert server.jf
    rijen = server.jf.a.doe("GET", "/media/v1/devices").get("items", [])
    return sorted(server.jf.a.doe("GET", f"/media/v1/devices/{r['device_id']}").get("role", "")
                  for r in rijen if r.get("client_version") == versie)


def nieuwe_emulator(server: ProbeServer, werk: Path, apk_map: Path) -> Emulator:
    emu = Emulator("tv", apk_map, avd_map=werk / "avd", geheugen_gib=4, netwerk=server.netwerk)
    emu.start()
    return emu


def installeer_en_login(emu: Emulator, server: ProbeServer, pad: Path, pakket: str, versie: str) -> None:
    emu.installeer(pad)
    if emu.pakketversie(pakket) != versie:
        raise Proeffout(f"{pakket} {versie} is niet geïnstalleerd.")
    if pakket.endswith(".debug"):
        emu.adb("push", "/apk/jellyleon_probe.xml", "/data/local/tmp/jellyleon_probe.xml")
        emu.sh(f"cat /data/local/tmp/jellyleon_probe.xml | run-as {pakket} sh -c "
               "'mkdir -p shared_prefs && cat > shared_prefs/jellyleon_probe.xml'")
        if "automatisch_rapport" not in emu.sh(f"run-as {pakket} cat shared_prefs/jellyleon_probe.xml"):
            raise Proeffout("De opt-out kon niet vóór de eerste start gezet worden.")
    if android.inloggen_tv(emu, pakket, server.intern_url, server.kijker_ww)["uitkomst"] != sc.GESLAAGD:
        raise Proeffout("De tv-app heeft de proefkijker niet aangemeld.")


def geheugen(emu: Emulator) -> dict[str, Any]:
    return {k: v for k, v in emu.geheugen().items() if k in ("limiet_bytes", "piek_bytes", "oom_kill")}


def jelly_leon(werk: Path, image: str, apks: dict[str, dict], debug: dict) -> dict[str, Any]:
    """Eén Jelly Leon-server en één emulator: (d) officieel, (b) opt-out, positief, (c) verruimend + controle."""
    uit: dict[str, Any] = {}
    with ProbeServer(image, werk=werk, corpus=werk / "media", ruim_verweesd=False) as server:
        server.start()
        film, _, _ = server.richt_film_in()
        assert server.jf
        schakel(server.jf.a, True, "devices")
        emu = nieuwe_emulator(server, werk, werk / "apk")
        try:
            off = apks["officieel"]
            vanaf = server.positie()
            installeer_en_login(emu, server, Path(off["pad"]), off["pakket"], off["versionName"])
            afspelen = speel(server, emu, film, off["versionName"])
            uit["d_officieel"] = beoordeel("d_officieel", venster(server, vanaf), afspelen)
            emu.adb("uninstall", off["pakket"])

            vanaf = server.positie()
            installeer_en_login(emu, server, Path(debug["pad"]), debug["pakket"], debug["versionName"])
            time.sleep(WACHT_S)
            uit["b_opt_out"] = {**beoordeel("b_opt_out", venster(server, vanaf)), "logcat": logcat(emu)}
            emu.adb("uninstall", debug["pakket"])

            fork = apks["fork"]
            vanaf = server.positie()
            installeer_en_login(emu, server, Path(fork["pad"]), fork["pakket"], fork["versionName"])
            time.sleep(WACHT_S)
            afspelen = speel(server, emu, film, fork["versionName"])
            v = venster(server, vanaf)
            rollen = apparaat_rollen(server, fork["versionName"])
            uit["positief"] = {**beoordeel("positief", v, afspelen), "apparaatrollen_e9": rollen}
            if rollen != ["jelly_leon_app"]:
                uit["positief"].update(uitkomst=sc.MISLUKT, reden="E9 toont geen Jelly Leon-app")
            basis = (v["profiel_sha256"] or [None])[-1]

            for geval, soort, effect in (("c_verruimend", "enable", VERRUIMEND),
                                         ("c_controle_beperkend", "restrict", BEPERKEND)):
                zet_regel(server, soort, effect)
                vanaf = server.positie()
                if not herstart(emu, fork["pakket"]):
                    raise Proeffout("De tv-app kwam na de herstart niet op het startscherm.")
                time.sleep(10)
                afspelen = speel(server, emu, film, fork["versionName"])
                v = venster(server, vanaf)
                uit[geval] = {**beoordeel(geval, v, afspelen, basis), "basis_profiel_sha256": basis}
            uit["logcat_fork"] = logcat(emu)
        except Exception as fout:  # noqa: BLE001 - een onderbroken proef komt met reden in het bewijs
            uit["fout"] = veilige_reden(fout)
        finally:
            try:
                uit["geheugen"] = geheugen(emu)
            finally:
                emu.stop()
    return uit


def stock(werk: Path, image: str, fork: dict) -> dict[str, Any]:
    """(a): de Jelly Leon-build tegen een stock-server."""
    uit: dict[str, Any] = {}
    with ProbeServer(image, werk=werk, corpus=werk / "media", ruim_verweesd=False) as server:
        server.start()
        film, _, _ = server.richt_film_in()
        emu = nieuwe_emulator(server, werk, werk / "apk")
        try:
            vanaf = server.positie()
            installeer_en_login(emu, server, Path(fork["pad"]), fork["pakket"], fork["versionName"])
            time.sleep(WACHT_S)
            afspelen = speel(server, emu, film, fork["versionName"])
            uit["a_stock"] = {**beoordeel("a_stock", venster(server, vanaf), afspelen), "logcat": logcat(emu)}
        except Exception as fout:  # noqa: BLE001
            uit["fout"] = veilige_reden(fout)
        finally:
            try:
                uit["geheugen"] = geheugen(emu)
            finally:
                emu.stop()
    return uit


GEVALLEN = ("positief", "a_stock", "b_opt_out", "c_verruimend", "c_controle_beperkend", "d_officieel")


def run(image: str, stock_image: str, debug_apk: Path, uitpad: Path, repo: Path, cache: Path) -> int:
    from .cli import image_herkomst

    document: dict[str, Any] = {
        "schema": "jelly-leon-clients/s-g4-26-probe-tv/1", "begin": bewijs.nu(), "emulator": AVDS["tv"]["image"],
        "servers": {s: image_herkomst(i) for s, i in (("jelly-leon", image), ("stock", stock_image))},
        "decoder": "NIET GEVALIDEERD (hardware): de emulator heeft geen echte decoder; de inhoud van het rapport is "
                   "niet tegen echte hardware gemeten",
    }
    if not all(s["image_id"] for s in document["servers"].values()):
        print("NIET GEDRAAID: een lokale serverimage ontbreekt.")
        return 2
    WERK.mkdir(parents=True, exist_ok=True)
    stack = nullcontext() if os.environ.get("STACKSLOT") else bewijs.slot("stack.lock", android.log)
    with stack, bewijs.slot("gradle.lock", android.log), TemporaryDirectory(dir=WERK) as mapnaam:
        werk = Path(mapnaam)
        maak_film(werk / "media")
        document["film_sha256"] = apk.sha256(werk / "media" / FILM)
        apks = apk.bereid_voor(repo, werk / "apk", cache, apps=("androidtv",))["androidtv"]
        debug_doel = werk / "apk" / debug_apk.name
        debug_doel.write_bytes(debug_apk.read_bytes())
        (werk / "apk" / "jellyleon_probe.xml").write_text(OPT_OUT, encoding="utf-8")
        debug = {**apk.badging(debug_doel), "pad": str(debug_doel), "sha256": apk.sha256(debug_doel)}
        document["apps"] = {
            "fork_release": {k: apks["fork"][k] for k in ("pakket", "versionName")}
            | {"sha256": apk.sha256(Path(apks["fork"]["pad"]))},
            "fork_debug_opt_out": {k: debug[k] for k in ("pakket", "versionName", "sha256")},
            "officieel": {k: apks["officieel"].get(k) for k in ("pakket", "versionName")}
            | {"sha256": apk.sha256(Path(apks["officieel"]["pad"]))},
        }
        for naam, meet in (("jelly-leon", lambda: jelly_leon(werk, image, apks, debug)),
                           ("stock", lambda: stock(werk, stock_image, apks["fork"]))):
            try:
                document[naam] = meet()
            except Exception as fout:  # noqa: BLE001 - ook een fout bij de inrichting telt
                document[naam] = {"fout": veilige_reden(fout)}
            android.log(f"{naam}: {sorted(document[naam])}")
    gemeten = {**document["jelly-leon"], **document["stock"]}
    uitkomsten = {g: gemeten[g]["uitkomst"] if g in gemeten else "ontbreekt" for g in GEVALLEN}
    oom = any(document[s].get("geheugen", {}).get("oom_kill") for s in ("jelly-leon", "stock"))
    goed = not oom and all(u == sc.GESLAAGD for u in uitkomsten.values())
    document.update(uitkomsten=uitkomsten, eind=bewijs.nu(), validatie="Sim-geslaagd" if goed else "Sim-mislukt")
    bewijs.schrijf(uitpad, document, geheimen=run_wachtwoorden())
    print(document["validatie"], json.dumps(uitkomsten, ensure_ascii=False))
    return 0 if goed else 1
