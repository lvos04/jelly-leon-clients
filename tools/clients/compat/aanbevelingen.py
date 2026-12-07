"""S-G4-29 (B03-037, JLT-14): clientmatrix aanbevelingen in de emulators, met een loggende proxy.

Per client één verse wegwerpserver met de proxy onder de alias van de server (``proxy.py``: alleen methode, pad zonder
query en status). Drie standen op de Jelly Leon-server (plugin aan zonder volgorde, aan met volgorde ``Jelly Leon``,
plugin uit) en twee metingen op stock.

- telefoon en tablet (de app toont de web-client van de server): de rij "Aanbevolen voor jou", "Aanbevelingen
  aanpassen" bruikbaar, de proxy ziet ``/media/v1/recommendations/home``;
- tv (native stock-client): detailpagina, "More like this" toont de uitvoer van ``/Items/{id}/Similar`` (proxy en
  ``uiautomator dump``). BG-15: de tv krijgt in de eerste levering geen eigen rij.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

from . import android, apk, bewijs
from . import scenario as sc
from .emulator import AVDS, VRIJ_EXTRA_GIB, Emulator, Knoop, zoek
from .hoofdstukfilm import schakel
from .jfapi import Jellyfin
from .netwerk import SERVER_POORT
from .proxy import ProxyContainer
from .server import KIJKER, WERK, TestServer, run_wachtwoorden

VOLGORDE = ["Jelly Leon"]
VOLGORDE_BIJ_STAND = {"aan_zonder_volgorde": [], "aan_met_volgorde": VOLGORDE, "uit": VOLGORDE}
WACHT_RIJ_S, WACHT_GEEN_RIJ_S = 70, 25


class AanbevelingServer(TestServer):
    gebruiker = "568:568"  # de geheimenopslag van de module opent alleen voor UID 568; stock draait gelijk mee
    server_alias = "jlbron"  # SERVER_ALIAS (testserver) is van de proxy


def zet_volgorde(jf: Jellyfin, volgorde: list[str]) -> None:
    """``SimilarItemProviderOrder`` per type van elke bibliotheek (leeg = het standaardgedrag van stock)."""
    for bib in jf.a.doe("GET", "/Library/VirtualFolders"):
        opties = bib["LibraryOptions"]
        for typeoptie in opties["TypeOptions"]:
            typeoptie["SimilarItemProviderOrder"] = volgorde
            typeoptie["SimilarItemProviders"] = ["Local Genre/Tag"] if volgorde else []
        jf.a.doe("POST", "/Library/VirtualFolders/LibraryOptions", body={"Id": bib["ItemId"], "LibraryOptions": opties})


def zet_stand(jf: Jellyfin, stand: str) -> None:
    """De server in de gevraagde stand: module aan of uit plus de providervolgorde (bij ``uit`` blijft die staan)."""
    schakel(jf.a, stand != "uit", "recommendations")
    zet_volgorde(jf, VOLGORDE_BIJ_STAND[stand])


def titels(kijker: Jellyfin, user_id: str, item_id: str | None = None) -> list[str]:
    """Wat de server de kijker nu geeft: Similar van het item, of de kaarten van de thuisroute (zonder item)."""
    namen = {i["Id"].replace("-", ""): i["Name"] for i in kijker.items(user_id)}
    if item_id is None:
        with suppress(Exception):  # module uit: de thuisroute bestaat niet (404/501): geen titels
            rijen = kijker.a.doe("GET", sc.THUISRIJ_PAD)["rows"]
            return sorted({namen.get(k["item_id"].replace("-", ""), "") for r in rijen for k in r["items"]} - {""})
        return []
    uit = kijker.a.doe("GET", f"/Items/{item_id}/Similar", {"userId": user_id, "limit": 12})
    return sorted(i["Name"] for i in uit["Items"])


# --- UI -----------------------------------------------------------------------------------------------------------


def schermgrootte(emu: Emulator) -> tuple[int, int]:
    m = re.search(r"(\d+)x(\d+)", emu.sh("wm size"))
    return (int(m[1]), int(m[2])) if m else (720, 1600)


def veeg(emu: Emulator, omhoog: bool = True) -> None:
    w, h = schermgrootte(emu)
    a, b = (0.75, 0.30) if omhoog else (0.30, 0.75)
    emu.sh(f"input swipe {w // 2} {int(h * a)} {w // 2} {int(h * b)} 400")
    time.sleep(1.5)


def verzamel(emu: Emulator, knopen: list[Knoop], bekend: list[str]) -> list[str]:
    for t in emu.teksten(knopen):
        if t not in bekend:
            bekend.append(t)
    return bekend


def herstart(emu: Emulator, pakket: str, tv: bool) -> bool:
    emu.sh(f"am force-stop {pakket}")
    cat = "LEANBACK_LAUNCHER" if tv else "LAUNCHER"
    emu.sh(f"monkey -p {pakket} -c android.intent.category.{cat} 1 >/dev/null 2>&1")
    # De tablet toont geen "My Media" maar de zijbalk (Favorites, Films, Series): ook dat is het startscherm.
    patroon = android.THUIS if tv else rf"{android.THUIS}|^Favorites$"
    return emu.wacht_op(patroon, timeout=90) is not None


def web_meting(emu: Emulator, pakket: str, px: ProxyContainer, verwacht_rij: bool, titels_server: list[str],
               schot: Any) -> dict[str, Any]:
    """Telefoon/tablet: app herstarten (de web-client haalt de rij opnieuw), de rij zoeken, tikken op aanpassen."""
    vanaf = px.positie()
    if not herstart(emu, pakket, tv=False):
        return android.stap_uit(False, reden=f"de app kwam na de herstart niet op het startscherm: {emu.teksten()}")
    teksten: list[str] = []
    gebied: list[str] = []
    einde = time.monotonic() + (WACHT_RIJ_S if verwacht_rij else WACHT_GEEN_RIJ_S)
    ronde, knop = 0, None
    while time.monotonic() < einde:
        knopen = emu.dump()
        verzamel(emu, knopen, teksten)
        gebied += [x for x in sc.rij_gebied(knopen) if x not in gebied]
        if verwacht_rij and zoek(knopen, rf"^{sc.RIJ_TITEL}$"):
            knop = zoek(knopen, rf"^{sc.AANPASSEN}$")
            if knop or zoek(knopen, "niets nieuws|voorbereid|pauze|niet beschikbaar"):
                break
        ronde += 1
        if ronde % 6 == 0:
            for _ in range(3):
                veeg(emu, omhoog=False)  # terug naar boven
        else:
            veeg(emu)
    verzamel(emu, emu.dump(), teksten)
    schot("rij" if verwacht_rij else "geen-rij")
    uit = sc.beoordeel_rij(teksten, px.sinds(vanaf), verwacht_rij, titels_server, gebied)
    if verwacht_rij and knop is not None:
        emu.tik(knop, wacht=3)
        na = emu.teksten()
        uit["aanpassen"] = sc.beoordeel_aanpassen(na)
        schot("aanpassen")
        emu.toets("KEYCODE_BACK")
        if uit["aanpassen"]["uitkomst"] != sc.GESLAAGD:
            uit.update(
                uitkomst=sc.MISLUKT, reden="; ".join(filter(None, [uit.get("reden"), "aanpassen onbruikbaar"])))
    elif verwacht_rij:
        uit.update(uitkomst=sc.MISLUKT, aanpassen={"uitkomst": sc.MISLUKT, "reden": "geen knop om op te tikken"})
    return uit


def tv_meting(emu: Emulator, pakket: str, server: TestServer, volger: android.Volger, px: ProxyContainer,
              titels_server: list[str], andere: list[str], schot: Any) -> dict[str, Any]:
    """Tv: app herstarten, de detailpagina van de testfilm openen en omlaag lopen tot "More like this" in beeld is."""
    assert server.jf
    vanaf = px.positie()
    if not herstart(emu, pakket, tv=True):
        return android.stap_uit(False, reden=f"de tv-app kwam na de herstart niet op het startscherm: {emu.teksten()}")
    naam = server.items.direct_play["Name"]
    server.jf.toon(volger.id(), server.items.direct_play)
    if not emu.wacht_op(rf"^{re.escape(naam)}$", timeout=40):
        return android.stap_uit(False, reden=f"de detailpagina van {naam} is niet getoond: {emu.teksten()}")
    teksten: list[str] = []
    for _ in range(8):
        verzamel(emu, emu.dump(), teksten)
        if "More like this" in teksten and (not titels_server or all(t in teksten for t in titels_server)):
            break
        emu.toets("KEYCODE_DPAD_DOWN", wacht=1.2)
    time.sleep(2)
    verzamel(emu, emu.dump(), teksten)
    schot("detail")
    # De hoofdtitel van de detailpagina zelf is geen kaart: alleen titels van andere films tellen.
    return sc.beoordeel_meer_zoals_dit(teksten, px.sinds(vanaf), titels_server, [t for t in andere if t != naam])


def speel(server: TestServer, emu: Emulator, volger: android.Volger, app: str) -> dict[str, Any]:
    assert server.jf
    film = server.items.direct_play
    sessie = volger.bestuurbaar(60)
    if sessie is None:
        return android.stap_uit(False, reden="geen bestuurbare sessie van de app")
    server.jf.speel(volger.id(), film["Id"])
    monsters = volger.volg(film["Id"], 45, minimaal_s=5)
    android.stop(emu, app, server.jf, sessie, volger)
    return sc.beoordeel_afspelen(monsters, film["Id"])


# --- één client ----------------------------------------------------------------------------------------------------


def meet_client(server: TestServer, px: ProxyContainer, soort: str, apks: dict[str, Any], uitmap: Path, label: str,
                bediend: str, gib: float, standen: tuple[str, ...], stock: bool,
                maak_emulator: Any = Emulator) -> dict[str, Any]:
    a = AVDS[soort]
    app = a["app"]
    fork, officieel = apks[app]["fork"], apks[app]["officieel"]
    doel = fork if bediend == "fork" else officieel
    tv = app == "androidtv"
    res: dict[str, Any] = {
        "client": f"{app} {doel['versionName']} ({bediend}, {doel['pakket']})",
        "bediend": bediend,
        "emulator": soort,
        "systeemimage": a["image"],
        "rol": sc.matrix_rol(app, bediend, soort),
        "pakket": {"pakket": doel["pakket"], "versionName": doel["versionName"], "sha256": doel["sha256"]},
        "stappen": {},
    }
    st = res["stappen"]
    emu = maak_emulator(soort, Path(fork["pad"]).parent, geheugen_gib=gib, netwerk=server.netwerk)
    try:
        assert server.jf
        jf = server.jf
        res["boot_s"] = round(emu.start(), 1)  # eerst: een emulator die niet start geeft nooit een geslaagde rij
        kijker = Jellyfin(server.url)
        kijker.login_admin(KIJKER, server.kijker_ww)
        for p in (officieel, fork):
            emu.installeer(Path(p["pad"]))
        st["inloggen"] = (android.inloggen_tv if tv else android.inloggen_telefoon)(
            emu, doel["pakket"], server.intern_url, server.kijker_ww)
        volger = android.Volger(jf, android.CLIENTNAAM[app])
        if st["inloggen"]["uitkomst"] != sc.GESLAAGD or volger.bestuurbaar() is None:
            st["inloggen"] = {**st["inloggen"], "uitkomst": sc.MISLUKT,
                              "reden": st["inloggen"].get("reden", "geen bestuurbare sessie van de app")}
            return res
        schot = lambda n: emu.schermafdruk(uitmap / f"{label}-{soort}-{bediend}-{n}.png")  # noqa: E731
        alle_films = sorted(i["Name"] for i in kijker.items(server.kijker_id) if i.get("Type") == "Movie")
        hero = server.items.direct_play
        for stand in standen:
            if not stock:
                zet_stand(jf, stand)
            if tv:
                verwacht = titels(kijker, server.kijker_id, hero["Id"])
                res["stappen"][stand] = {**tv_meting(emu, doel["pakket"], server, volger, px, verwacht, alle_films,
                                                     lambda n, s=stand: schot(f"{s}-{n}")), "stand": stand}
            else:
                verwacht_rij = not stock and stand != "uit"
                verwacht = titels(kijker, server.kijker_id) if verwacht_rij else []
                res["stappen"][stand] = {**web_meting(emu, doel["pakket"], px, verwacht_rij, verwacht,
                                                      lambda n, s=stand: schot(f"{s}-{n}")), "stand": stand}
            log = f"{soort}/{bediend}/{stand}: {res['stappen'][stand]['uitkomst']}"
            android.log(log)
        # regressie (inloggen, start, detail, afspelen): één keer per client, in de laatste stand
        st["afspelen"] = speel(server, emu, volger, app)
        schot("afspelen")
        res["proxy"] = sc.proxy_samenvatting(px.sinds(0))
    except Exception as fout:  # noqa: BLE001 - elke harnas- of emulatorfout eerlijk in het bewijs, nooit stil
        res["fout"] = f"{type(fout).__name__}: {str(fout)[:600]}"
    finally:
        try:
            res["geheugen"] = emu.geheugen()
        except Exception as fout:  # noqa: BLE001
            res["geheugen"] = {"fout": f"{type(fout).__name__}: {str(fout)[:200]}"}
        with suppress(Exception):
            res["gast"] = emu.gastlog()
        with suppress(Exception):
            emu.stop()
    if res["geheugen"].get("oom_kill"):
        st["geheugen"] = {"uitkomst": sc.MISLUKT, "reden": f"OOM-kill van de emulator binnen {gib} GiB"}
    vereist = ["inloggen", *standen, "afspelen"]
    res["oordeel"] = sc.eindoordeel(st, vereist)  # een stap die ontbreekt (emulator startte niet) telt als mislukt
    if res["geheugen"].get("oom_kill"):
        res["oordeel"] = {**res["oordeel"], "validatie": "Sim-mislukt"}
    return res


def een_run(label: str, image: str, soort: str, apks: dict[str, Any], uitmap: Path, bediend: str, stock: bool,
            gib: float, maak_emulator: Any = Emulator) -> dict[str, Any]:
    server = AanbevelingServer(image)
    px = ProxyContainer(server.netwerk, f"{server.naam}-px", "testserver", server.server_alias, SERVER_POORT,
                        WERK / f"{server.naam}-proxylog")
    standen = ("stock_1", "stock_2") if stock else sc.STANDEN
    try:
        server.start()
        inrichting = server.inrichten()
        px.start()
        time.sleep(3)
        r = meet_client(server, px, soort, apks, uitmap, label, bediend, gib, standen, stock, maak_emulator)
        r["server"] = {"versie": server.info.get("Version"), "image_id": server.image_id(), "inrichting": inrichting}
    except Exception as fout:  # noqa: BLE001
        r = {"fout": f"{type(fout).__name__}: {str(fout)[:600]}", "oordeel": {"validatie": "Sim-mislukt"}}
    finally:
        px.stop()
        server.verwijder()
        shutil.rmtree(px.logmap, ignore_errors=True)
    return r


def beoordeel_document(resultaten: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Vergelijkt de Jelly Leon-metingen met stock (verzameling) en toetst de spreiding van stock."""
    jl, stock = resultaten.get("jelly-leon", {}), resultaten.get("stock", {})
    uit: dict[str, Any] = {}
    for soort, r in stock.items():
        metingen = [r.get("stappen", {}).get(s, {}) for s in ("stock_1", "stock_2")]
        if soort in ("tv", "tv36"):
            uit[f"stock_spreiding/{soort}"] = sc.stock_spreiding(metingen)
            for stand in ("aan_zonder_volgorde", "uit"):
                if stand in jl.get(soort, {}).get("stappen", {}):
                    uit[f"gelijk_aan_stock/{soort}/{stand}"] = sc.gelijk_aan_stock(
                        jl[soort]["stappen"][stand], metingen)
        else:  # web-client: op stock geen rij, nooit
            uit[f"stock_geen_rij/{soort}"] = {"uitkomst": sc.GESLAAGD if all(
                m.get("uitkomst") == sc.GESLAAGD and not m.get("rij_zichtbaar") for m in metingen) else sc.MISLUKT}
    return uit


def cmd(a: Any) -> int:
    """``client_compat.py aanbevelingen``: zie cli.py."""
    from .cli import APK_CACHE, REPO, image_herkomst, stack_slot

    soorten = [s for s in (a.soorten or "").split(",") if s]
    vergelijk = [s for s in (a.vergelijk_soorten or "").split(",") if s]
    uitmap = a.uit.with_suffix("")
    uitmap.mkdir(parents=True, exist_ok=True)
    apks = apk.bereid_voor(REPO, WERK / "apk", APK_CACHE)
    oud = json.loads(a.uit.read_text(encoding="utf-8")) if a.aanvullen and a.uit.exists() else {}
    document: dict[str, Any] = {
        "schema": "jelly-leon-clients/s-g4-29-aanbevelingen/1",
        "begin": bewijs.nu(),
        "bediend": a.bediend,
        "servers": {"jelly-leon": image_herkomst(a.image), "stock": image_herkomst(a.stock_image)},
        "proxy": "loggende proxy (compat/proxy.py): per verzoek alleen methode, pad zonder query en status",
        "resultaten": {"jelly-leon": {}, "stock": {}},
        "apks": {k: {s: {x: v[s][x] for x in ("bestand", "sha256", "pakket", "versionName")}
                     for s in ("fork", "officieel")} for k, v in apks.items()},
        "niet_hier": bewijs.NIET_HIER,
    }
    maak: Any = Emulator
    if a.negatief_d:
        class Stuk(Emulator):  # negatief (d): een emulator die niet start mag nooit een geslaagde rij geven
            def start(self) -> float:
                raise RuntimeError("emulator niet opgestart (negatieve proef d)")

        maak = Stuk
    for label, image, lijst in (("jelly-leon", a.image, soorten), ("stock", a.stock_image, vergelijk)):
        for soort in lijst:
            eigen = AVDS[soort].get("geheugen_gib")
            pogingen = []
            for gib in (eigen,) if eigen else (4,) if a.alleen_4gib else (4, 5):
                with stack_slot(), bewijs.slot("gradle.lock", android.log):
                    r = een_run(label, image, soort, apks, uitmap, a.bediend, label == "stock", gib, maak)
                pogingen.append(r)
                if not r.get("geheugen", {}).get("oom_kill"):
                    break
            r = dict(pogingen[-1])
            if len(pogingen) > 1:
                r["geheugen_afwijking"] = "binnen 4 GiB een OOM-kill; herhaald met 5 GiB (beide in het bewijs)"
                r["eerdere_poging_4gib"] = {k: pogingen[0].get(k) for k in ("oordeel", "geheugen", "fout")}
            if eigen:
                r["geheugen_afwijking"] = (f"{soort}: grens {eigen} GiB (besluit regisseur 2026-11-29); start alleen "
                                           f"met {eigen + VRIJ_EXTRA_GIB} GiB vrij")
            document["resultaten"][label].setdefault(soort, {})[a.bediend] = r
            android.log(f"== {label}/{soort}/{a.bediend}: {r.get('oordeel', {}).get('validatie')}")
    if oud:
        for label, rr in oud.get("resultaten", {}).items():
            for soort, per in rr.items():
                document["resultaten"][label].setdefault(soort, {})
                for b, r in per.items():
                    document["resultaten"][label][soort].setdefault(b, r)
        document["begin"] = oud.get("begin", document["begin"])
        document["bediend"] = sorted({*str(oud.get("bediend", "")).split("+"), a.bediend} - {""})
        document["bediend"] = "+".join(document["bediend"])
    # Per soort en bediende app de vergelijking met stock (stock is per soort gemeten, met de bediende app van die run).
    vlak = {lbl: {s: per for s, per in rr.items()} for lbl, rr in document["resultaten"].items()}
    document["vergelijking_met_stock"] = {}
    for soort in vlak["stock"]:
        for b, stock_r in vlak["stock"][soort].items():
            jl_r = vlak["jelly-leon"].get(soort, {}).get(b)
            if jl_r:
                document["vergelijking_met_stock"][f"{soort}/{b}"] = beoordeel_document(
                    {"jelly-leon": {soort: jl_r}, "stock": {soort: stock_r}})
    alle = [r for rr in document["resultaten"].values() for per in rr.values() for r in per.values()]
    vergelijkingen = [v for vs in document["vergelijking_met_stock"].values() for v in vs.values()]
    goed = bool(alle) and all(r.get("oordeel", {}).get("validatie") == "Sim-geslaagd" for r in alle) and all(
        v["uitkomst"] == sc.GESLAAGD for v in vergelijkingen)
    document["validatie"] = "Sim-geslaagd" if goed else "Sim-mislukt"
    document["eind"] = bewijs.nu()
    document["schermafdrukken"] = sorted(bewijs.comprimeer_schermafdrukken(uitmap))
    bewijs.schrijf(a.uit, document, geheimen=run_wachtwoorden())
    android.log(f"bewijs geschreven: {a.uit} — {document['validatie']}")
    return 0



NIET_GEVALIDEERD = [
    ("Swiftfin 1.6.1 (iOS/tvOS)", "stock-client", "NIET GEVALIDEERD (Mac/Xcode)"),
    ("Kodi/JellyCon, Findroid, Infuse, Streamyfin, Chromecast, DLNA (derden-clients)", "stock-client",
     "NIET GEVALIDEERD (hardware)"),
    ("echte tv's, telefoons en tablets", "—", "NIET GEVALIDEERD (hardware)"),
]


def matrix_rijen(document: dict[str, Any], desktop: dict[str, str]) -> list[dict[str, str]]:
    """Per client: versie, sha256 van het pakket, rol en uitkomst, uit het bewijsdocument (pure functie, getest)."""
    rijen = []
    for label in ("jelly-leon", "stock"):
        for soort, per in document.get("resultaten", {}).get(label, {}).items():
            for bediend, r in per.items():
                pk = r.get("pakket") or {}
                rijen.append({
                    "client": f"{r.get('client', f'{soort} ({bediend})')} op {soort}-emulator, server {label}",
                    "versie": pk.get("versionName", "onbekend"),
                    "sha256": pk.get("sha256", "onbekend"),
                    "rol": r.get("rol", "onbekend"),
                    "uitkomst": r.get("oordeel", {}).get("validatie", "Sim-mislukt"),
                })
    rijen.append({"client": "desktop 2.0.0 (Xvfb + CDP)", "versie": desktop["versie"], "sha256": desktop["sha256"],
                  "rol": "Jelly Leon-web-client", "uitkomst": desktop["uitkomst"]})
    rijen += [{"client": c, "versie": "—", "sha256": "—", "rol": rol, "uitkomst": u} for c, rol, u in NIET_GEVALIDEERD]
    return rijen


def matrix_markdown(document: dict[str, Any], rijen: list[dict[str, str]]) -> str:
    kop = "| Client | Versie | sha256 van het pakket | Rol | Uitkomst |\n|---|---|---|---|---|\n"
    return kop + "\n".join(
        f"| {r['client']} | {r['versie']} | {r['sha256']} | {r['rol']} | {r['uitkomst']} |" for r in rijen) + "\n"
