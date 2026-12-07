"""F6-S1 en JLT-63 op Android TV. Elke cel gebruikt een verse kijker, server en emulator."""

from __future__ import annotations

import os
import re
import time
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from . import android, apk, bewijs
from . import scenario as sc
from .emulator import AVDS, Emulator
from .hoofdstukfilm import (
    EINDE_S,
    FILM,
    HERVAT_S,
    INTRO_S,
    HoofdstukServer,
    Proeffout,
    maak_film,
    publiceer,
    publieksantwoord,
    schakel,
)
from .jfapi import TICKS, HttpFout
from .server import WERK, run_wachtwoorden

STANDEN = ("stock", "aan", "uit")
ROLLEN = ("fork", "officieel")
VEREIST = ("app_get", "overslaanknop", "afspelen", "doorlopend_intro", "hervatten", "stoppen", "hervatpunt_bewaard",
           "favoriet_bewaard")


# Upstream "Skip"/"Overslaan" en de forkteksten per type (JLC-0008).
SKIPTEKSTEN = {"skip", "overslaan", "skip intro", "skip recap", "skip credits", "skip preview", "skip commercial",
               "sla intro over", "sla samenvatting over", "sla aftiteling over", "sla vooruitblik over",
               "sla reclame over"}


def app_statussen(log: Path, vanaf: int, item: str) -> list[int]:
    """De log bevat uitsluitend afgeronde GET's via de netwerkalias van deze emulator."""
    if not log.is_file():
        return []
    statussen = []
    with log.open("rb") as bestand:
        bestand.seek(vanaf)
        for regel in bestand:
            m = re.fullmatch(rb"GET /MediaSegments/([^\s/]+) (\d{3})", regel.strip())
            if m and m[1].decode().lower() in (str(UUID(item)), UUID(item).hex):
                statussen.append(int(m[2]))
    return statussen


def beoordeel_scherm(schermen: list[tuple[float, bool]], aan: bool) -> dict:
    # De tv-app verbergt de vraag na acht seconden. Eis dekking aan beide kanten en tijdens dat venster.
    posities = sorted({p for p, _ in schermen if INTRO_S - 5 <= p <= INTRO_S + 13})
    gedekt = (bool(posities) and posities[0] <= INTRO_S and posities[-1] >= INTRO_S + 8
              and all(b - a <= 5 for a, b in zip(posities, posities[1:], strict=False)))
    knoppen = [p for p, knop in schermen if knop]
    verwacht = any(INTRO_S - 2 <= p <= INTRO_S + 9 for p in knoppen) if aan else not knoppen
    return android.stap_uit(gedekt and verwacht, schermposities_s=posities, overslaanknop_op_s=knoppen)


def beoordeel_doorlopend_intro(monsters: list[sc.Monster], item: str) -> dict:
    rij = sc.van_item(monsters, item)
    staart = sc.spelende_staart(rij)
    methoden = sorted({m.methode for m in rij if m.methode})
    doorlopend = bool(staart) and staart[0].positie_s <= INTRO_S and staart[-1].positie_s >= EINDE_S + 2
    return android.stap_uit(doorlopend and len(methoden) == 1, afspeelmethoden=methoden,
                            doorlopend_vanaf_s=staart[0].positie_s if staart else None,
                            laatste_positie_s=staart[-1].positie_s if staart else None)


def afspelen(server: HoofdstukServer, emu: Emulator, film: dict, doel: dict, aan: bool) -> dict:
    assert server.jf
    jf, item = server.jf, film["Id"]
    volger = android.Volger(jf, android.CLIENTNAAM["androidtv"])
    sessie = volger.bestuurbaar()
    if not sessie or sessie["ApplicationVersion"] != doel["versionName"]:
        raise Proeffout("De gekozen tv-app heeft geen herkenbare bestuurbare sessie.")
    jf.toon(sessie["Id"], film)
    if not emu.wacht_op(r"^Resume from", timeout=30):
        raise Proeffout("De hervatknop van de proeffilm ontbreekt.")
    log = server.verzoeklog
    vanaf = log.stat().st_size if log.exists() else 0
    if not android.dpad_kies(emu, r"^Resume from"):
        raise Proeffout("De tv-app activeerde de hervatknop niet.")

    begin = time.monotonic()
    monsters, schermen, teksten = [], [], set()
    while time.monotonic() - begin < 65:
        knopen = [k for k in emu.dump() if k.pakket == doel["pakket"]]
        for s in volger.sessies():
            if s["Id"] != sessie["Id"] or s.get("ApplicationVersion") != doel["versionName"]:
                continue
            m = sc.monster(s, time.monotonic() - begin)
            if m.item_id == item and not m.gepauzeerd:
                monsters.append(m)
                if knopen:
                    zichtbaar = {k.label.casefold() for k in knopen} & SKIPTEKSTEN
                    teksten |= zichtbaar
                    knop = bool(zichtbaar)
                    schermen.append((m.positie_s, knop))
        if monsters and monsters[-1].positie_s >= EINDE_S + 2:
            break
        time.sleep(0.3)

    codes = app_statussen(log, vanaf, item)
    gestopt = android.stop(emu, "androidtv", jf, sessie, volger)
    gegevens = jf.userdata(server.kijker_id, item)
    afspeelproef = sc.beoordeel_afspelen(monsters, item)
    stappen = {
        "app_get": android.stap_uit(bool(codes) and all(c == 200 for c in codes), http_statussen=codes),
        "overslaanknop": beoordeel_scherm(schermen, aan),
        "afspelen": afspeelproef,
        "doorlopend_intro": beoordeel_doorlopend_intro(monsters, item),
        "hervatten": sc.beoordeel_hervatten(monsters, item, HERVAT_S),
        "stoppen": android.stap_uit(gestopt),
        "hervatpunt_bewaard": sc.beoordeel_bewaard(gegevens, monsters[-1].positie_s if monsters else 0),
        "favoriet_bewaard": android.stap_uit(gegevens.get("IsFavorite") is True),
    }
    stappen["overslaanknop"]["knoptekst"] = sorted(teksten)
    return stappen


def veilige_reden(fout: Exception) -> str:
    if isinstance(fout, Proeffout):
        return str(fout)
    if isinstance(fout, HttpFout):
        return f"De testserver gaf HTTP {fout.status}."
    return f"De proef is afgebroken ({type(fout).__name__})."


def meet(werk: Path, image: str, stand: str, doel: dict) -> dict:
    uit = {"uitkomst": sc.MISLUKT, "pakket": doel["pakket"], "versie": doel["versionName"]}
    with HoofdstukServer(image, werk=werk, corpus=werk / "media", ruim_verweesd=False) as server:
        server.start()
        film, bib, lezer = server.richt_film_in()
        assert server.jf
        jf, item = server.jf, film["Id"]
        jf.zet_userdata(server.kijker_id, item, {"PlaybackPositionTicks": HERVAT_S * TICKS, "IsFavorite": True})
        voor = jf.userdata(server.kijker_id, item)
        if voor.get("PlaybackPositionTicks") != HERVAT_S * TICKS or voor.get("IsFavorite") is not True:
            raise Proeffout("Het hervatpunt of de favoriet ontbreekt bij aanvang.")
        if stand != "stock":
            publiceer(jf.a, bib, item)
            if stand == "uit":
                publieksantwoord(lezer, item, True)
                schakel(jf.a, False)
        uit["publieksantwoord"] = publieksantwoord(lezer, item, stand == "aan")
        if jf.userdata(server.kijker_id, item) != voor:
            raise Proeffout("De gevulde kijkgegevens veranderden vóór het afspelen.")
        uit["kijkgegevens_gelijk_voor_afspelen"] = True
        pad = Path(doel["pad"])
        emu = Emulator("tv", pad.parent, avd_map=werk / "avd", geheugen_gib=4, netwerk=server.netwerk)
        try:
            emu.start()
            emu.installeer(pad)
            if emu.pakketversie(doel["pakket"]) != doel["versionName"]:
                raise Proeffout("De bedoelde tv-APK is niet geïnstalleerd.")
            login = android.inloggen_tv(emu, doel["pakket"], server.intern_url, server.kijker_ww)
            if login["uitkomst"] != sc.GESLAAGD:
                raise Proeffout("De tv-app heeft de proefkijker niet aangemeld.")
            uit["stappen"] = afspelen(server, emu, film, doel, stand == "aan")
        except Exception as fout:  # noqa: BLE001 - registreer ook een onderbroken emulatorproef
            uit["fout"] = veilige_reden(fout)
        finally:
            try:
                uit["geheugen"] = {k: v for k, v in emu.geheugen().items()
                                   if k in ("limiet_bytes", "piek_bytes", "oom_kill")}
            finally:
                emu.stop()
    if "stappen" in uit and uit["geheugen"].get("oom_kill") == 0:
        uit["oordeel"] = sc.eindoordeel(uit["stappen"], list(VEREIST))
        if uit["oordeel"]["validatie"] == "Sim-geslaagd":
            uit["uitkomst"] = sc.GESLAAGD
    return uit


def vergelijk(rijen: dict) -> dict:
    compleet = all(rijen.get(s, {}).get("uitkomst") == sc.GESLAAGD for s in STANDEN)
    methoden = [rijen.get(s, {}).get("stappen", {}).get("afspelen", {}).get("methode") for s in STANDEN]
    stock, uit = (rijen.get(s, {}).get("publieksantwoord", {}).get("sha256") for s in ("stock", "uit"))
    gelijk = bool(stock) and stock == uit
    afspelen_gelijk = methoden[0] in ("DirectPlay", "DirectStream", "Transcode") and len(set(methoden)) == 1
    return android.stap_uit(compleet and gelijk and afspelen_gelijk, afspeelmethoden=methoden,
                            module_uit_bytegelijk_aan_stock=gelijk)


def run(image: str, stock: str, uitpad: Path, repo: Path, cache: Path) -> int:
    from .cli import image_herkomst

    document = {"schema": "jelly-leon-clients/f6-s1-tv/1", "begin": bewijs.nu(), "emulator": AVDS["tv"]["image"],
                "servers": {s: image_herkomst(i) for s, i in (("jelly-leon", image), ("stock", stock))},
                "resultaten": {rol: {} for rol in ROLLEN}}
    if not all(s["image_id"] for s in document["servers"].values()):
        print("NIET GEDRAAID: een lokale serverimage ontbreekt.")
        return 2
    WERK.mkdir(parents=True, exist_ok=True)
    # De projectwrapper houdt al een stackslot vast. Los aangeroepen neemt het harnas het gewone stackslot.
    stack = nullcontext() if os.environ.get("STACKSLOT") else bewijs.slot("stack.lock", android.log)
    with stack, bewijs.slot("gradle.lock", android.log), TemporaryDirectory(dir=WERK) as mapnaam:
        werk = Path(mapnaam)
        maak_film(werk / "media")
        document["film_sha256"] = apk.sha256(werk / "media" / FILM)
        apks = apk.bereid_voor(repo, werk / "apk", cache, apps=("androidtv",))["androidtv"]
        document["apk_sha256"] = {rol: a["sha256"] for rol, a in apks.items()}
        oom = False
        for rol in ROLLEN:
            for stand in STANDEN:
                if oom:
                    rij = {"uitkomst": "NIET GEDRAAID", "reden": "Een eerdere emulator liep buiten 4 GiB."}
                else:
                    try:
                        rij = meet(werk, stock if stand == "stock" else image, stand, apks[rol])
                    except Exception as fout:  # noqa: BLE001 - ook een fout bij de inrichting telt als mislukte cel
                        rij = {"uitkomst": sc.MISLUKT, "fout": veilige_reden(fout)}
                    oom = bool(rij.get("geheugen", {}).get("oom_kill"))
                document["resultaten"][rol][stand] = rij
                android.log(f"{rol}, {stand}: {rij['uitkomst']}")
    vergelijkingen = {rol: vergelijk(document["resultaten"][rol]) for rol in ROLLEN}
    document["vergelijking"] = vergelijkingen
    goed = all(r["uitkomst"] == sc.GESLAAGD for r in vergelijkingen.values())
    document.update(eind=bewijs.nu(), validatie="Sim-geslaagd" if goed else "Sim-mislukt")
    bewijs.schrijf(uitpad, document, geheimen=run_wachtwoorden())
    print(document["validatie"])
    return 0 if goed else 1
