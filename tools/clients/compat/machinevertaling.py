"""S-P5-130 (JLT-25, B03-049): clientmatrix van een gepubliceerde machinevertaling in de emulators en de desktop.

De testbibliotheek is die van S-P5-115 en wordt niet nagebouwd: ``b03h/machinevertaling.py`` uit de
jelly-leon-checkout naast deze repo (of ``JLC_B03H``) levert het corpus (``hero``: EN + menselijk NL; ``zonder``: alleen
EN; alleen-lezen op ``/media/movies``), de nagebootste mt-app (MOCK, GEEN ECHTE MOTOR) en ``publiceer`` (vertalen,
goedkeuren, publiceren via de plugin-API). Deze module voegt alleen de server (eisen van de fork uit S-P5-115 §3
punt 2) en de meting per client toe.

Per client twee verse servers met dezelfde image: een referentie ZONDER het spoor (``hero`` en ``zonder`` afspelen
zonder spoorkeuze) en een run die eerst publiceert en dan MET het spoor hetzelfde doet, plus ``hero`` met de
machinevertaling gekozen. Eén server voor beide kan niet: na afspelen wacht een publicatie terecht op de beheerder
(SelectionGuard). Beoordeeld wordt wat de server van de client ziet (sessies: ondertitelspoor, afspeelmethode,
omzetredenen), niet de tekst in een menu.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import nullcontext, suppress
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from . import android, apk, bewijs
from . import scenario as sc
from .emulator import AVDS, VRIJ_EXTRA_GIB, Emulator
from .jfapi import TICKS
from .server import BEHEERDER, CORPUS, KIJKER, LOKAAL, WERK, TestServer, run_wachtwoorden

MARKERING = "Machinevertaling"  # zelfde markering als b03h.machinevertaling.MARKERING
B03H = Path(os.environ.get("JLC_B03H", str(LOKAAL.parent / "jelly-leon" / "tools" / "b03-harnas")))
MT_CORPUS = WERK / "machinevertaling-corpus"
# Zelfde instelling als b03h.machinevertaling.zet_voorkeur, hier voor de kijker (de clients loggen als kijker in).
VOORKEUR = {"SubtitleMode": "Always", "SubtitleLanguagePreference": "nld", "RememberSubtitleSelections": False}
VEREIST = ["inloggen", "publicatie", "spoor_te_kiezen", "naam_machinevertaling", "standaard_menselijk_nl",
           "methode_gelijk"]  # plus referentie_zonder_spoor (combineer)
# Gemeten in de bron (android/app/.../downloads/DownloadFileType.kt): alleen ITEM en IMAGE_PRIMARY, geen ondertitels.
DOWNLOAD = {
    "android": {"uitkomst": sc.NIET_AANWEZIG, "reden": "de app downloadt alleen het bronbestand en de hoofdafbeelding "
                "(DownloadFileType ITEM, IMAGE_PRIMARY), geen externe ondertitels"},
    "androidtv": {"uitkomst": sc.NIET_AANWEZIG, "reden": "de tv-app heeft geen downloadbeheer"},
    "desktop": {"uitkomst": sc.NIET_AANWEZIG, "reden": "de desktop-app heeft geen downloadbeheer"},
}
KOPIE = {"uitkomst": sc.NIET_AANWEZIG, "reden": "de opzet van S-P5-115 publiceert geen gesynchroniseerde kopie"}


def b03h() -> Any:
    """``b03h.machinevertaling`` uit de jelly-leon-checkout (alleen lezen; alleen deze run, niet in CI)."""
    if not (B03H / "b03h" / "machinevertaling.py").exists():
        raise FileNotFoundError(f"b03h/machinevertaling.py ontbreekt onder {B03H} (zet JLC_B03H)")
    if str(B03H) not in sys.path:
        sys.path.insert(0, str(B03H))
    from b03h import diffrun, jfapi, machinevertaling

    return SimpleNamespace(mv=machinevertaling, jfapi=jfapi, diffrun=diffrun)


def herkomst() -> dict[str, Any]:
    bron = B03H / "b03h" / "machinevertaling.py"
    commit = subprocess.run(["git", "-C", str(B03H), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    return {"bron": "jelly-leon tools/b03-harnas/b03h/machinevertaling.py", "commit": commit.stdout.strip(),
            "sha256": sha256(bron.read_bytes()).hexdigest()}


class MtServer(TestServer):
    """Fork als uid 568 met eigen /run/jelly-leon, datamappen 0700 en JELLY_LEON_ONTWIKKELMACHINE=1 (S-P5-115 §3
    punt 2); het corpus als geheel alleen-lezen op /media/movies (de planner eist dat van de bibliotheekmap)."""

    gebruiker = "568:568"

    def koppelingen(self) -> list[str]:
        return ["-v", f"{MT_CORPUS}:/media/movies:ro", "-e", "JELLY_LEON_ONTWIKKELMACHINE=1",
                "--tmpfs", "/run/jelly-leon:uid=568,gid=568,mode=0700,size=1m"]

    def _chmod(self, modus: str, check: bool = True) -> None:
        self._wegwerp("--user", self.gebruiker or "", "--entrypoint", "chmod", self.image, modus,
                      "/w/config", "/w/cache", check=check)

    def _draai(self, timeout: float = 300) -> None:
        self._chmod("0700")  # de plugin eist 0700 op data- en cachemap (anders storage_unavailable)
        super()._draai(timeout)

    def inrichten(self, voorkeuren: bool = False) -> dict[str, Any]:
        assert self.jf
        jf = self.jf
        jf.wizard(BEHEERDER, self.beheer_ww)
        jf.bibliotheek("Films", "movies", ["/media/movies"])
        scan_s = jf.scan(verwacht_minimaal=2)
        self.kijker_id = jf.gebruiker(KIJKER, self.kijker_ww)
        jf.gebruikersconfig(self.kijker_id, VOORKEUR)
        self.films = {Path(i["Path"]).stem: i for i in jf.items(self.kijker_id)}
        return {"scan_s": round(scan_s, 1), "films": sorted(self.films), "voorkeur_kijker": VOORKEUR}

    def verwijder(self) -> None:
        if (self.map / "config").is_dir():
            self._chmod("0755", check=False)  # anders kan rmtree de lege 0700-mappen van uid 568 niet weghalen
        super().verwijder()


# --- beoordeling (pure functies, getest) ----------------------------------------------------------------------------


def spoorsoort(sporen: list[dict[str, Any]], index: int | None) -> str:
    if index is None or index < 0:
        return "geen"
    s = next((s for s in sporen if s.get("Index") == index), None)
    if s is None:
        return f"onbekend:{index}"
    if any(MARKERING in (s.get(k) or "") for k in ("Path", "Title", "DisplayTitle")):
        return "machine"
    taal = str(s.get("Language") or "").lower()
    return "menselijk_nl" if taal in sc.NL_TALEN else f"ander:{taal}"


def waarneming(monsters: list[sc.Monster], item_id: str, sporen: list[dict[str, Any]], gekozen: bool) -> dict[str, Any]:
    """Wat de server van één keer afspelen zag. Standaard: het meest gemelde spoor; gekozen: het laatst gemelde."""
    rij = sc.van_item(monsters, item_id)
    gemeld = [m.ondertitel for m in rij]
    index = next((i for i in reversed(gemeld) if i is not None), None) if gekozen else sc.meest_voorkomend(gemeld)
    redenen = sorted({r for m in rij if m.transcode for r in (m.transcode.get("TranscodeReasons") or [])})
    af = sc.beoordeel_afspelen(monsters, item_id)
    return {"afspelen": af["uitkomst"], "opgelopen_s": af["opgelopen_s"], "afspeelreden": af.get("reden"),
            "ondertitel_index": index,
            "ondertitel": spoorsoort(sporen, index), "gemeld": gemeld[-8:],
            "methoden": sorted({m.methode for m in rij if m.methode}), "omzetredenen": redenen}


def beoordeel(voor: dict[str, dict[str, Any]], na: dict[str, dict[str, Any]], kies: dict[str, Any],
              machine_titel: str | None) -> dict[str, dict[str, Any]]:
    """JLT-25 per client. ``voor``/``na``: hero en zonder zonder spoorkeuze, vóór en na de publicatie; ``kies``: hero
    met de machinevertaling gekozen. Elke afwijking is mislukt (ook machinevertaling standaard naast menselijk NL)."""
    def stap(ok: bool, reden: str, **g: Any) -> dict[str, Any]:
        return {"uitkomst": sc.GESLAAGD if ok else sc.MISLUKT, **g, **({} if ok else {"reden": reden})}

    speelt = all(w["afspelen"] == sc.GESLAAGD for w in (*voor.values(), *na.values(), kies))
    paren = {f"{n}/zonder_spoor→met_spoor": (voor[n], na[n]) for n in ("hero", "zonder")}
    paren["hero/zonder_spoor→machinevertaling_gekozen"] = (voor["hero"], kies)
    def mr(w: dict[str, Any]) -> tuple[Any, Any]:
        return w["methoden"], w["omzetredenen"]

    verschil = {k: {"zonder": mr(a), "met": mr(b)} for k, (a, b) in paren.items() if mr(a) != mr(b)}
    return {
        "spoor_te_kiezen": stap(kies["afspelen"] == sc.GESLAAGD and kies["ondertitel"] == "machine",
                                "de client meldde de gekozen machinevertaling niet", gemeld=kies["ondertitel"]),
        "naam_machinevertaling": stap(MARKERING in (machine_titel or ""), "naam zonder markering",
                                      DisplayTitle=machine_titel),
        "standaard_menselijk_nl": stap(na["hero"]["ondertitel"] == "menselijk_nl" == voor["hero"]["ondertitel"],
                                       f"standaard {voor['hero']['ondertitel']} zonder en {na['hero']['ondertitel']} "
                                       "met het spoor (verwacht: menselijk_nl, nooit machine)",
                                       zonder_spoor=voor["hero"]["ondertitel"], met_spoor=na["hero"]["ondertitel"]),
        "methode_gelijk": stap(speelt and not verschil, "niet elke keer afgespeeld" if not speelt else
                               "afspeelmethode of omzetredenen verschillen met en zonder het spoor", verschil=verschil),
        # Informatief: zonder menselijk NL mag de server met voorkeur nld de machinevertaling kiezen (S-P5-115).
        "standaard_zonder_menselijk_nl": {"uitkomst": sc.GESLAAGD, "informatief": True,
                                          "zonder_spoor": voor["zonder"]["ondertitel"],
                                          "met_spoor": na["zonder"]["ondertitel"]},
    }


def eindoordeel(stappen: dict[str, dict[str, Any]], geheugen: dict[str, Any] | None, gib: float | None,
                vereist: list[str]) -> dict[str, Any]:
    """Een OOM-kill (of geen meting) van een emulator is Sim-mislukt met de reden, nooit overgeslagen."""
    vereist = list(vereist)
    if gib is not None and (geheugen is None or geheugen.get("oom_kill") or "oom_kill" not in geheugen):
        g = geheugen or {}
        stappen["geheugen"] = {"uitkomst": sc.MISLUKT, "reden": f"OOM-kill van de emulator binnen {gib} GiB"
                               if g.get("oom_kill") else f"geheugen niet meetbaar: {g.get('fout')}"}
        vereist.append("geheugen")
    return sc.eindoordeel(stappen, vereist)


def combineer(ref: dict[str, Any], mt: dict[str, Any], gib: float | None) -> dict[str, Any]:
    """Referentierun (zelfde image, geen publicatie) en machinevertalingsrun van één client samen beoordelen. Twee runs
    omdat een publicatie na afspelen terecht wacht op de beheerder (SelectionGuard, onthouden spoorkeuze)."""
    rs, ms = ref.setdefault("stappen", {}), mt.setdefault("stappen", {})
    ref["oordeel"] = eindoordeel(rs, ref.get("geheugen"), gib, ["inloggen", "afspelen_zonder_spoor"])
    rm, mm = rs.get("metingen", {}), ms.get("metingen", {})
    if "zonder_spoor" in rm and "machinevertaling_gekozen" in mm:
        ms.update(beoordeel(rm["zonder_spoor"], mm["met_spoor"], mm["machinevertaling_gekozen"],
                            mm.get("machine_titel")))
    ms["referentie_zonder_spoor"] = {"uitkomst": sc.GESLAAGD if ref["oordeel"]["validatie"] == "Sim-geslaagd"
                                     else sc.MISLUKT, "oordeel": ref["oordeel"]}
    mt["oordeel"] = eindoordeel(ms, mt.get("geheugen"), gib, [*VEREIST, "referentie_zonder_spoor"])
    return {"client": mt.get("client", ref.get("client")), "rol": mt.get("rol", ref.get("rol")),
            "pakket": mt.get("pakket", ref.get("pakket")), "referentie_zonder_spoor": ref, "machinevertaling": mt,
            "oordeel": mt["oordeel"]}


# --- meting --------------------------------------------------------------------------------------------------------


def meet(server: MtServer, volger: android.Volger, stop: Callable[[], Any], schot: Callable[[str], Any],
         publiceer: Callable[[], dict[str, Any]] | None, st: dict[str, Any]) -> None:
    """Zonder ``publiceer``: referentie (hero en zonder zonder spoorkeuze). Met: eerst publiceren (vóór elk afspelen),
    dan hero en zonder zonder spoorkeuze en hero met de machinevertaling gekozen."""
    jf = server.jf
    assert jf

    def sporen(naam: str) -> list[dict[str, Any]]:
        bron = jf.playbackinfo(server.kijker_id, server.films[naam]["Id"])["MediaSources"][0]
        return [s for s in bron["MediaStreams"] if s.get("Type") == "Subtitle"]

    def speel(naam: str, fase: str, sp: list[dict[str, Any]], index: int | None = None) -> dict[str, Any]:
        item = server.films[naam]["Id"]
        jf.speel(volger.id(), item, start_ticks=4 * TICKS, ondertitel=index)
        m = volger.volg(item, 45, minimaal_s=6)  # zoals de Direct Play-scenario's van android.py
        route = "PlayNow" if index is None else "PlayNow met subtitleStreamIndex"
        if index is not None and index not in [x.ondertitel for x in sc.van_item(m, item)]:
            # androidtv negeert de index in PlayNow (zie android.py); dan wisselen tijdens het afspelen
            jf.algemeen_commando(volger.id(), "SetSubtitleStreamIndex", {"Index": str(index)})
            m += volger.volg(item, 20, minimaal_s=99, tot_ondertitel=index)
            route += ", daarna SetSubtitleStreamIndex tijdens het afspelen"
        schot(f"{fase}-{naam}")
        stop()
        uit = {**waarneming(m, item, sp, gekozen=index is not None), "route": route}
        android.log(f"{fase}/{naam}: {uit['ondertitel']} {uit['methoden']} {uit['omzetredenen']}")
        return uit

    if publiceer is None:
        sp = {n: sporen(n) for n in ("hero", "zonder")}
        voor = {n: speel(n, "zonder_spoor", sp[n]) for n in ("hero", "zonder")}
        st["afspelen_zonder_spoor"] = {"uitkomst": sc.GESLAAGD if all(w["afspelen"] == sc.GESLAAGD
                                                                      for w in voor.values()) else sc.MISLUKT}
        st["metingen"] = {"zonder_spoor": voor, "sporen": sp}
        return
    pub = publiceer()
    films = pub.get("films", {})
    gelijk = bool(films) and all(f.get("inhoud_gelijk_aan_motor") for f in films.values())
    st["publicatie"] = {"uitkomst": sc.GESLAAGD if gelijk else sc.MISLUKT, **pub}
    sp = {n: sporen(n) for n in ("hero", "zonder")}
    na = {n: speel(n, "met_spoor", sp[n]) for n in ("hero", "zonder")}
    machine = next((s for s in sp["hero"] if spoorsoort(sp["hero"], s["Index"]) == "machine"), None)
    st["metingen"] = {"met_spoor": na, "sporen": sp}
    if machine is None:
        st["spoor_te_kiezen"] = {"uitkomst": sc.MISLUKT, "reden": "geen machinevertaling in PlaybackInfo van de kijker"}
        return
    st["metingen"].update(machinevertaling_gekozen=speel("hero", "gekozen", sp["hero"], machine["Index"]),
                          machine_titel=machine.get("DisplayTitle"))


def beheer(server: MtServer, b: Any) -> Any:
    bj = b.jfapi.Jellyfin(server.url)
    bj.login(BEHEERDER, server.beheer_ww)
    return bj


def richt_in(server: MtServer, b: Any) -> dict[str, Any]:
    """Inrichten plus alle modules aan, zoals S-P5-115 (``--alle-modules``): de planner leest de live-bezetting uit de
    module Devices (anders 409 ``live_onbekend``). In beide runs, zodat referentie en meting dezelfde stand hebben."""
    return {**server.inrichten(), "modules_aan": b.diffrun.zet_alle_modules_aan(beheer(server, b).a)}


def publiceer_fn(server: MtServer, b: Any) -> Callable[[], dict[str, Any]]:
    def doe() -> dict[str, Any]:
        bj = beheer(server, b)
        with b.mv.Motor(server.image) as motor:
            return b.mv.publiceer(SimpleNamespace(jf=bj), motor)
    return doe


def meet_android(server: MtServer, soort: str, apks: dict[str, Any], uitmap: Path, bediend: str, gib: float,
                 publiceer: Callable[[], dict[str, Any]] | None) -> dict[str, Any]:
    app = AVDS[soort]["app"]
    fork, officieel = apks[app]["fork"], apks[app]["officieel"]
    doel = fork if bediend == "fork" else officieel
    fase = "referentie" if publiceer is None else "mt"
    res: dict[str, Any] = {"client": f"{app} {doel['versionName']} ({bediend}, {doel['pakket']})", "emulator": soort,
                           "rol": sc.matrix_rol(app, bediend, soort), "systeemimage": AVDS[soort]["image"],
                           "pakket": {k: doel[k] for k in ("pakket", "versionName", "sha256")}, "stappen": {}}
    st = res["stappen"]
    emu = Emulator(soort, Path(fork["pad"]).parent, geheugen_gib=gib, netwerk=server.netwerk)
    try:
        jf = server.jf
        assert jf
        res["boot_s"] = round(emu.start(), 1)
        for p in (officieel, fork):
            emu.installeer(Path(p["pad"]))
        st["inloggen"] = (android.inloggen_tv if app == "androidtv" else android.inloggen_telefoon)(
            emu, doel["pakket"], server.intern_url, server.kijker_ww)
        volger = android.Volger(jf, android.CLIENTNAAM[app])
        sessie = volger.bestuurbaar() if st["inloggen"]["uitkomst"] == sc.GESLAAGD else None
        if sessie is None:
            st["inloggen"] = {**st["inloggen"], "uitkomst": sc.MISLUKT, "reden": "geen bestuurbare sessie van de app"}
        else:
            st["inloggen"]["sessie"] = {"client": sessie.get("Client"), "versie": sessie.get("ApplicationVersion")}
            meet(server, volger, lambda: android.stop(emu, app, jf, sessie, volger),
                 lambda n: emu.schermafdruk(uitmap / f"jelly-leon-{soort}-{bediend}-{fase}-{n}.png"), publiceer, st)
    except Exception as fout:  # noqa: BLE001 - elke harnas- of emulatorfout eerlijk in het bewijs
        res["fout"] = f"{type(fout).__name__}: {str(fout)[:600]}"
    finally:
        try:
            res["geheugen"] = emu.geheugen()
        except Exception as fout:  # noqa: BLE001
            res["geheugen"] = {"fout": f"{type(fout).__name__}: {str(fout)[:200]}"}
        res["netwerkafscherming"] = emu.afscherming or {"uitkomst": sc.MISLUKT, "reden": "niet gemeten"}
        with suppress(Exception):
            emu.stop()
    if publiceer is not None:
        st["offline_download"] = DOWNLOAD[app]
        st["gesynchroniseerde_kopie"] = KOPIE
    return res


def meet_desktop(server: MtServer, build: Path, uitmap: Path,
                 publiceer: Callable[[], dict[str, Any]] | None) -> dict[str, Any]:
    from . import desktop

    fase = "referentie" if publiceer is None else "mt"
    res: dict[str, Any] = {"client": "jellyfin-desktop 2.0.0 (forkbron desktop/)", "emulator": "desktop (Xvfb)",
                           "rol": "Jelly Leon-web-client", "pakket": {"binary_sha256": sha256(
                               (build / "build/src/jellyfin-desktop").read_bytes()).hexdigest()}, "stappen": {}}
    st = res["stappen"]
    d = desktop.Desktop(build, netwerk=server.netwerk)
    try:
        assert server.jf
        jf = server.jf
        d.start()
        v = d.cdp("verbind", server=server.intern_url)
        i = (d.cdp("inloggen", server=server.intern_url, gebruiker=KIJKER, wachtwoord=server.kijker_ww)
             if v.get("ok") else {})
        volger = android.Volger(jf, desktop.CLIENT)
        sessie = volger.bestuurbaar(30) if i.get("ok") else None
        st["inloggen"] = {"uitkomst": sc.GESLAAGD if sessie else sc.MISLUKT,
                          **({"sessie": {"client": sessie.get("Client"), "versie": sessie.get("ApplicationVersion")}}
                             if sessie else {"reden": f"verbind {v.get('ok')}, inloggen {i.get('ok')}"})}

        def stop() -> None:
            jf.afspeelcommando(volger.id(), "Stop")
            volger.wacht_tot_gestopt()
            time.sleep(2)

        if sessie:
            schot = lambda n: d.schermafdruk(uitmap / f"jelly-leon-desktop-{fase}-{n}.png")  # noqa: E731
            meet(server, volger, stop, schot, publiceer, st)
    except Exception as fout:  # noqa: BLE001
        res["fout"] = f"{type(fout).__name__}: {str(fout)[:600]}"
    finally:
        with suppress(Exception):
            res["geheugen"] = d.geheugen()
        res["netwerkafscherming"] = d.afscherming or {"uitkomst": sc.MISLUKT, "reden": "niet gemeten"}
        d.stop()
    if publiceer is not None:
        st["offline_download"] = DOWNLOAD["desktop"]
        st["gesynchroniseerde_kopie"] = KOPIE
    return res


def cmd(a: Any) -> int:
    """``client_compat.py machinevertaling``: zie cli.py."""
    from .cli import APK_CACHE, REPO, image_herkomst, stack_slot

    b = b03h()
    soorten = [s for s in a.soorten.split(",") if s]
    uitmap = a.uit.with_suffix("")
    uitmap.mkdir(parents=True, exist_ok=True)
    b.mv.bereid_corpus(CORPUS / "bron/blender/hero/hero.mp4", MT_CORPUS)
    android_soorten = [s for s in soorten if s != "desktop"]
    apks = apk.bereid_voor(REPO, WERK / "apk", APK_CACHE) if android_soorten else {}
    oud = json.loads(a.uit.read_text(encoding="utf-8")) if a.aanvullen and a.uit.exists() else {}
    document: dict[str, Any] = {
        "schema": "jelly-leon-clients/s-p5-130-machinevertaling/1",
        "begin": oud.get("begin", bewijs.nu()),
        "doel": "JLT-25 / B03-049: clientmatrix met een gepubliceerde machinevertaling (MOCK, GEEN ECHTE MOTOR) "
        "in de Android-emulators en de desktop",
        "server": image_herkomst(a.image),
        "opzet": {**herkomst(), "tekst": b.mv.__doc__, "voorkeur_kijker": VOORKEUR,
                  "per_client": "twee verse servers met dezelfde image: referentie zonder publicatie en een run die "
                  "vóór elk afspelen publiceert (een publicatie na afspelen wacht terecht op de beheerder)"},
        "resultaten": oud.get("resultaten", {}),
        "vervangen": oud.get("vervangen", []),
        "niet_hier": bewijs.NIET_HIER,
    }

    def run(soort: str, publiceren: bool, gib: float) -> dict[str, Any]:
        server = MtServer(a.image)
        try:
            server.start()
            inrichting = richt_in(server, b)
            pub = publiceer_fn(server, b) if publiceren else None
            r = (meet_desktop(server, a.build.resolve(), uitmap, pub) if soort == "desktop" else
                 meet_android(server, soort, apks, uitmap, a.bediend, gib, pub))
            return {**r, "inrichting": inrichting}
        except Exception as fout:  # noqa: BLE001 - eerlijk in het bewijs
            return {"fout": f"{type(fout).__name__}: {str(fout)[:600]}", "stappen": {}}
        finally:
            server.verwijder()

    for soort in soorten:
        bediend = "desktop" if soort == "desktop" else a.bediend
        eigen = None if soort == "desktop" else AVDS[soort].get("geheugen_gib")
        fasen = {}
        for publiceren in (False, True):
            for gib in (0,) if soort == "desktop" else (eigen,) if eigen else (4, 5):
                with stack_slot(), (nullcontext() if soort == "desktop" else bewijs.slot("gradle.lock", android.log)):
                    android.log(f"== {soort}/{bediend} {'machinevertaling' if publiceren else 'referentie'}")
                    r = run(soort, publiceren, gib)
                if not r.get("geheugen", {}).get("oom_kill"):
                    break
                document["vervangen"].append({"client": f"{soort}/{bediend}", "reden": f"OOM-kill binnen {gib} GiB",
                                              "resultaat": r})  # blijft zichtbaar, telt niet als gehaald
            fasen[publiceren] = (r, None if soort == "desktop" else gib)
        uit = combineer(fasen[False][0], fasen[True][0], fasen[True][1])
        if eigen:
            uit["geheugen_afwijking"] = (f"{soort}: grens {eigen} GiB; "
                                         f"start alleen met {eigen + VRIJ_EXTRA_GIB} GiB vrij")
        vorig = document["resultaten"].setdefault(soort, {}).get(bediend)
        if vorig:
            document["vervangen"].append({"client": f"{soort}/{bediend}", "reden": "opnieuw gedraaid",
                                          "resultaat": vorig})
        document["resultaten"][soort][bediend] = uit
        android.log(f"== {soort}/{bediend}: {uit['oordeel']['validatie']} {uit['oordeel'].get('mislukte_stappen', '')}")
    alle = [r for per in document["resultaten"].values() for r in per.values()]
    document["samenvatting"] = {f"{s}/{k}": r["oordeel"]["validatie"] for s, per in document["resultaten"].items()
                                for k, r in per.items()}
    document["validatie"] = "Sim-geslaagd" if alle and all(
        r["oordeel"]["validatie"] == "Sim-geslaagd" for r in alle) else "Sim-mislukt"
    document["eind"] = bewijs.nu()
    nieuw = bewijs.comprimeer_schermafdrukken(uitmap)
    document["schermafdrukken"] = sorted(set(oud.get("schermafdrukken", [])) | set(nieuw))
    bewijs.schrijf(a.uit, document, geheimen=run_wachtwoorden())
    shutil.rmtree(MT_CORPUS, ignore_errors=True)
    android.log(f"bewijs geschreven: {a.uit} — validatie {document['validatie']}")
    return 0
