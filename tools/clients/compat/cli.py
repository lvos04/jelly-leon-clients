"""Opdrachtregel van het compatibiliteitsharnas (P4-0, JC3). Alleen ontwikkeling; zie BOUWVERIFICATIE_P4-0.md.

    python3 tools/clients/client_compat.py android --image <jelly-leon-image> [--stock-image <digest>]
        [--soorten telefoon,tv] [--vergelijk-soorten telefoon,tv] [--uit <bewijs.json>]
    python3 tools/clients/client_compat.py desktop --image <jelly-leon-image> --binary <jellyfin-desktop> [--uit …]

Per server (de jelly-leon-image en, als controlegroep, stock 12.x op dezelfde upstream-digest) en per emulator een
verse wegwerpserver met dezelfde testbibliotheek en dezelfde gezaaide kijkgeschiedenis. Emulators onder ``stack.lock``
en ``gradle.lock`` (machinebreed, één tegelijk). Exitcode 0 = bewijs geschreven (ook bij Sim-mislukt: de uitkomst
staat in het bewijs), 2 = ongeldige invoer of omgeving.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path
from typing import Any

from . import android, apk, bewijs
from .emulator import AVDS, VRIJ_EXTRA_GIB
from .scenario import GESLAAGD
from .server import CORPUS, FILMS, SERIES, STOCK_12_4, WERK, TestServer, docker, run_wachtwoorden

REPO = Path(__file__).resolve().parents[3]
APK_CACHE = REPO.parent / ".lokaal" / "jelly-leon-b03-016" / "apk"  # alleen lezen; sha256 wordt gecontroleerd


def log(tekst: str) -> None:
    android.log(tekst)


def stack_slot() -> AbstractContextManager[float]:
    """stack.lock, behalve onder ``stackslot`` (STACKSLOT gezet): dat houdt al een stacklot vast, en slot 1 is
    stack.lock zelf — opnieuw nemen zou op het eigen slot wachten (zelfde regel als segmentproef)."""
    return nullcontext(0.0) if os.environ.get("STACKSLOT") else bewijs.slot("stack.lock", log)


def corpus_herkomst() -> list[dict[str, Any]]:
    sommen: dict[str, str] = {}
    for naam, basis in (
        ("SHA256SUMS.bron.txt", "bron"),
        ("SHA256SUMS.ondertitels.txt", "bron"),
        ("SHA256SUMS.afgeleid.txt", "afgeleid"),
    ):
        pad = CORPUS / naam
        if pad.exists():
            for regel in pad.read_text(encoding="utf-8").splitlines():
                if "  " in regel:
                    som, rel = regel.split("  ", 1)
                    sommen[f"{basis}/{rel.lstrip('./')}"] = som
    uit = []
    for doel, bron in {**FILMS, **SERIES}.items():
        pad = CORPUS / bron
        # Een gekoppelde map (de testserie): elk mediabestand apart, de grondwaarheid-JSON's niet.
        bestanden = sorted(x for x in pad.rglob("*.mkv")) if pad.is_dir() else [pad]
        for b in bestanden:
            rel = str(b.relative_to(CORPUS))
            doel_b = doel + str(b)[len(str(pad)) :]
            uit.append({"in_container": doel_b, "corpus": rel, "sha256": sommen.get(rel, "onbekend")})
    return uit


def image_herkomst(image: str) -> dict[str, Any]:
    """Image-ID en herkomstlabels (versie, revisie van jelly-leon en jelly-leon-web) van de server-image."""
    r = docker("image", "inspect", "--format", "{{.Id}}|{{json .Config.Labels}}", image, check=False).stdout.strip()
    image_id, _, labels_json = r.partition("|")
    try:
        labels = json.loads(labels_json) or {}
    except ValueError:
        labels = {}
    sleutels = (
        "org.opencontainers.image.version",
        "org.opencontainers.image.revision",
        "io.github.lvos04.jelly-leon.web.revision",
        "org.opencontainers.image.base.name",
    )
    return {
        "image": image,
        "image_id": image_id,
        **{k.rsplit(".", 1)[-1] if "web" not in k else "web_revisie": labels[k] for k in sleutels if k in labels},
    }


def een_android_run(
    label: str,
    image: str,
    soort: str,
    apks: dict[str, Any],
    uitmap: Path,
    gib: float,
    migratie_van: str | None = None,
    bediend: str = "fork",
    meet_rol: bool = False,
) -> dict[str, Any]:
    with stack_slot() as w1, bewijs.slot("gradle.lock", log) as w2:
        log(f"== {label} / {soort} ({gib} GiB; wachttijd sloten {w1 + w2} s)")
        server = TestServer(image, log_afspeelprofiel=meet_rol)
        try:
            extra: dict[str, dict[str, Any]] = {}
            if migratie_van:
                # JLT-60, clientdeel: kijkgeschiedenis op de oude server zaaien; de nieuwe image migreert de map.
                inrichting = server.migreer_van(migratie_van)
                extra["kijkgeschiedenis_na_upgrade"] = {
                    "uitkomst": inrichting["uitkomst"],
                    "verschillen": inrichting["verschillen"],
                    "oude_server": inrichting["oude_server"]["versie"],
                    "nieuwe_server": inrichting["nieuwe_server"]["versie"],
                    **({"reden": inrichting["reden"]} if inrichting.get("reden") else {}),
                }
            else:
                server.start()
                inrichting = server.inrichten()
            r = android.run(server, soort, apks, uitmap, label, geheugen_gib=gib, extra_stappen=extra,
                            bediend=bediend, meet_rol=meet_rol)
            r["server"] = {
                "versie": server.info.get("Version"),
                "product": server.info.get("ProductName"),
                "image_id": server.image_id(),
                "inrichting": inrichting,
            }
        except Exception as fout:  # noqa: BLE001 - eerlijk in het bewijs
            r = {
                "fout": f"{type(fout).__name__}: {str(fout)[:600]}",
                "oordeel": {"validatie": "Sim-mislukt"},
                **({} if meet_rol else {"server_log": server.logs(40)[-1500:]}),
            }
        finally:
            server.verwijder()
    return r


def sessie_van(oud: dict[str, Any], label: str, soort: str) -> str | None:
    """Begin van de sessie die het huidige resultaat ``label/soort`` schreef: de laatste aanvulling met dat resultaat,
    anders de eerste sessie van het document."""
    for sessie in reversed(oud.get("sessies", [])):
        if f"{label}/{soort}" in (sessie.get("aangevuld") or []):
            return sessie.get("begin")
    return oud.get("begin")


def aanvullen(oud: dict[str, Any], nieuw: dict[str, Any]) -> dict[str, Any]:
    """Nieuwe resultaten in een bestaand bewijs zetten; een vervangen resultaat blijft met zijn oordeel, fout en alle
    stapgegevens (de gemelde posities) zichtbaar onder ``vervangen`` (nooit stil overschreven of ingekort)."""
    uit = {**oud, "resultaten": {k: dict(v) for k, v in oud.get("resultaten", {}).items()}}
    vervangen = list(oud.get("vervangen", []))
    for label, rr in nieuw["resultaten"].items():
        for soort, r in rr.items():
            vorig = uit["resultaten"].setdefault(label, {}).get(soort)
            if vorig is not None:
                vervangen.append(
                    {
                        "server": label,
                        "emulator": soort,
                        "sessie": sessie_van(oud, label, soort),
                        "oordeel": vorig.get("oordeel"),
                        "fout": vorig.get("fout"),
                        "mislukte_stappen": vorig.get("oordeel", {}).get("mislukte_stappen"),
                        "stappen": vorig.get("stappen"),
                        "geheugen": vorig.get("geheugen"),
                        **{k: vorig[k] for k in ("geheugen_afwijking", "eerdere_poging_4gib") if k in vorig},
                    }
                )
            uit["resultaten"][label][soort] = r
    uit["vervangen"] = vervangen
    uit["sessies"] = [
        *oud.get("sessies", [{"begin": oud.get("begin"), "eind": oud.get("eind")}]),
        {
            "begin": nieuw.get("begin"),
            "aangevuld": sorted(f"{lbl}/{s}" for lbl, rr in nieuw["resultaten"].items() for s in rr),
        },
    ]
    return uit


def vervangen_mislukt(document: dict[str, Any]) -> list[str]:
    """``server/emulator`` van elke vervangen run die niet Sim-geslaagd was (B03-019: elke afwijking telt, een
    uitzondering alleen met een ADR) — zo blijft zo'n run ook in de samenvatting zichtbaar."""
    return sorted(
        {
            f"{v.get('server')}/{v.get('emulator')}"
            for v in document.get("vervangen", [])
            if (v.get("oordeel") or {}).get("validatie") != "Sim-geslaagd"
        }
    )


def android_cmd(a: argparse.Namespace) -> int:
    soorten = [s for s in a.soorten.split(",") if s]
    vergelijk = [s for s in a.vergelijk_soorten.split(",") if s]
    uitmap = a.uit.with_suffix("")
    uitmap.mkdir(parents=True, exist_ok=True)
    apks = apk.bereid_voor(REPO, WERK / "apk", APK_CACHE)
    servers = [("jelly-leon", a.image, soorten), ("stock", a.stock_image, vergelijk)]
    document: dict[str, Any] = {
        "schema": "jelly-leon-clients/p4-0-jc3-android/1",
        "bediend": a.bediend,
        "begin": bewijs.nu(),
        "doel": "JC3 / P4-0: fork-apps android 2.7.3 en androidtv 0.19.10 (eigen applicationId) tegen de Jelly Leon "
        "12.x-server, met stock 12.x op dezelfde upstream-digest als controlegroep",
        "servers": {"jelly-leon": image_herkomst(a.image), "stock": image_herkomst(a.stock_image)},
        **(
            {
                "migratie_van": image_herkomst(a.migratie_van),
                "migratie": "kijkgeschiedenis eerst op de oude server gezaaid; dezelfde datamap gemigreerd (JLT-60)",
            }
            if a.migratie_van
            else {}
        ),
        "corpus": corpus_herkomst(),
        "apks": {
            k: {s: {x: v[s][x] for x in ("bestand", "sha256", "pakket", "versionName")} for s in ("fork", "officieel")}
            for k, v in apks.items()
        },
        "regels": "emulator in een container met --device /dev/kvm, 4 GiB (geheugen = swap), --cap-drop ALL, headless, "
        "onder stack.lock en gradle.lock, één tegelijk; per client een verse wegwerpserver (voor het harnas alleen op "
        "127.0.0.1) met een eigen Docker-netwerk (--internal, bridge zonder IPv4-adres op de host) waaraan alleen de "
        "server en de emulator hangen; testwachtwoorden per server willekeurig",
        "geheugengrens": ("4 GiB hard (--alleen-4gib)" if a.alleen_4gib else "4 GiB; na een OOM-kill één keer 5 GiB")
        + "; tablet: 5,5 GiB (besluit regisseur 2026-11-29) en alleen met 3 GiB extra vrij vóór de start",
        "resultaten": {},
        "niet_hier": bewijs.NIET_HIER,
    }
    for label, image, lijst in servers:
        for soort in lijst:
            # Eerst binnen de plan-limiet van 4 GiB; bij een OOM-kill één keer opnieuw met 5 GiB (afwijking van het
            # plan, beide pogingen in het bewijs — zelfde beleid als jelly-leon B03-016). --alleen-4gib: harde grens.
            pogingen = []
            eigen = AVDS[soort].get("geheugen_gib")  # tablet: besluit regisseur 2026-11-29, zie emulator.AVDS
            for gib in (eigen,) if eigen else (4,) if a.alleen_4gib else (4, 5):
                r = een_android_run(label, image, soort, apks, uitmap, gib, a.migratie_van, a.bediend,
                                    meet_rol=a.rolproef and soort == "telefoon")
                pogingen.append(r)
                if not r.get("geheugen", {}).get("oom_kill"):
                    break
            r = dict(pogingen[-1])
            if len(pogingen) > 1:
                r["geheugen_afwijking"] = (
                    "binnen 4 GiB een OOM-kill van de emulator; herhaald met 5 GiB (afwijking van B03 §10.14)"
                )
                r["eerdere_poging_4gib"] = {k: pogingen[0].get(k) for k in ("oordeel", "geheugen", "fout")}
            if eigen:
                r["geheugen_afwijking"] = (
                    f"{soort}: grens {eigen} GiB in plaats van 4 GiB (besluit regisseur 2026-11-29: het image "
                    f"verhoogt hw.ramSize zelf naar 2560 MiB); start alleen met {eigen + VRIJ_EXTRA_GIB} GiB vrij"
                )
            document["resultaten"].setdefault(label, {})[soort] = r
            log(
                f"== {label} / {soort}: {r.get('oordeel', {}).get('validatie')} "
                f"{r.get('oordeel', {}).get('mislukte_stappen', '')}"
            )
    if a.aanvullen and a.uit.exists():
        document = aanvullen(json.loads(a.uit.read_text(encoding="utf-8")), document)
    jl, st = document["resultaten"].get("jelly-leon", {}), document["resultaten"].get("stock", {})
    document["vergelijking_met_stock"] = {
        s: bewijs.vergelijk(jl[s].get("stappen", {}), st[s].get("stappen", {})) for s in jl if s in st
    }
    document["regressies"] = [
        {"emulator": s, **v} for s, rij in document["vergelijking_met_stock"].items() for v in rij if v["regressie"]
    ]
    document["schermafdrukken"] = sorted(
        set(document.get("schermafdrukken", [])) | set(bewijs.comprimeer_schermafdrukken(uitmap))
    )
    document["eind"] = bewijs.nu()
    document["samenvatting"] = {
        f"{lbl}/{s}": r.get("oordeel", {}).get("validatie")
        for lbl, rr in document["resultaten"].items()
        for s, r in rr.items()
    }
    document["validatie"] = (
        "Sim-geslaagd"
        if all(r.get("oordeel", {}).get("validatie") == "Sim-geslaagd" for r in jl.values())
        and jl
        and not document["regressies"]
        else "Sim-mislukt"
    )
    if a.rolproef:
        document["doel"] += "; F5-S2 (g): rolherkenning van de Android-telefoon"
        if any(document["samenvatting"][f"{label}/telefoon"] != "Sim-geslaagd"
               for label, _, lijst in servers if "telefoon" in lijst):
            document["validatie"] = "Sim-mislukt"
    # B03-019: een afwijking telt als Sim-mislukt, een uitzondering alleen met een ADR. Een vervangen mislukte run
    # blijft daarom ook in de samenvatting zichtbaar; het eindoordeel erover staat in de ADR, niet in dit document.
    document["vervangen_mislukt"] = vervangen_mislukt(document)
    bewijs.schrijf(a.uit, document, geheimen=run_wachtwoorden())
    log(f"bewijs geschreven: {a.uit} — {document['validatie']}"
        + (f" (vervangen mislukte runs: {', '.join(document['vervangen_mislukt'])})"
           if document["vervangen_mislukt"] else ""))
    return 0


def overname_cmd(a: argparse.Namespace) -> int:
    """JLT-70, emulatordeel: beide telefoon-apps (fork en officieel), elk op een verse werkkopie van de overdracht."""
    from . import overname

    try:
        overdracht = overname.lees_overdracht(a.overname_overdracht, a.image, REPO)
    except (OSError, ValueError) as fout:
        print(f"overdracht geweigerd: {fout}", file=sys.stderr)
        return 2
    geheimen = [g["wachtwoord"] for g in overdracht["gebruikers"]]
    apks = apk.bereid_voor(REPO, WERK / "apk", APK_CACHE)
    document: dict[str, Any] = {
        "schema": "jelly-leon-clients/p4-0-jlt70-overname/1",
        "begin": bewijs.nu(),
        "doel": "JLT-70 emulatordeel: een overgenomen gebruiker hervat in de telefoon-app op het punt uit de overname",
        "server": image_herkomst(a.image),
        "overdracht": {"schema": overname.SCHEMA, "gebruikers": [g["naam"] for g in overdracht["gebruikers"]]},
        "marge_s": 10.0,
        "resultaten": {},
        "niet_hier": bewijs.NIET_HIER,
    }
    for bediend in ("fork", "officieel"):
        with stack_slot(), bewijs.slot("gradle.lock", log):
            r = overname.run(a.image, overdracht, apks, bediend)
        document["resultaten"][bediend] = r
        log(f"overname {bediend}: {r['oordeel']['validatie']} {r['oordeel']['mislukte_stappen']}")
    document["eind"] = bewijs.nu()
    document["validatie"] = (
        "Sim-geslaagd"
        if all(r["oordeel"]["validatie"] == "Sim-geslaagd" for r in document["resultaten"].values())
        else "Sim-mislukt"
    )
    bewijs.schrijf(a.uit, document, geheimen=run_wachtwoorden() + geheimen)
    log(f"bewijs geschreven: {a.uit} — {document['validatie']}")
    return 0


def hervatproef_cmd(a: argparse.Namespace) -> int:
    from . import hervatproef

    apks = apk.bereid_voor(REPO, WERK / "apk", APK_CACHE)
    document: dict[str, Any] = {
        "schema": "jelly-leon-clients/p4-0-jc3-hervatproef/1",
        "begin": bewijs.nu(),
        "doel": "hervatten op het juiste punt n keer herhaald, op Jelly Leon en stock (wie veroorzaakt een afwijking?)",
        "servers": {"jelly-leon": image_herkomst(a.image), "stock": image_herkomst(a.stock_image)},
        "resultaten": {},
    }
    for label, image in (("jelly-leon", a.image), ("stock", a.stock_image)):
        with stack_slot(), bewijs.slot("gradle.lock", log):
            server = TestServer(image).start()
            try:
                server.inrichten()
                document["resultaten"][label] = hervatproef.herhaal(server, a.soort, apks, a.bediend, a.n)
            finally:
                server.verwijder()
        r = document["resultaten"][label]
        log(f"hervatproef {label}: {r.get('geslaagd')}/{r.get('n')}")
    document["eind"] = bewijs.nu()
    document["afwijkingen"] = hervat_afwijkingen(document["resultaten"])
    document["validatie"] = "Sim-mislukt" if document["afwijkingen"] else "Sim-geslaagd"
    bewijs.schrijf(a.uit, document, geheimen=run_wachtwoorden())
    log(f"bewijs geschreven: {a.uit} — {document['validatie']}")
    return 0


def hervat_afwijkingen(resultaten: dict[str, Any]) -> list[str]:
    """Wat de hervatproef op Sim-mislukt zet: per server niet elke gevraagde poging geslaagd, geen gemeten
    geheugen of een OOM-kill, of de netwerkafscherming niet aangetoond (fail-closed, zoals android.run)."""
    uit = []
    for label in ("jelly-leon", "stock"):
        r = resultaten.get(label) or {}
        if not r.get("n") or r.get("geslaagd") != r.get("n"):
            uit.append(f"{label}: {r.get('geslaagd')}/{r.get('n')} pogingen geslaagd")
        if (r.get("geheugen") or {}).get("oom_kill", 1):
            uit.append(f"{label}: OOM-kill of geen geheugenmeting")
        if (r.get("netwerkafscherming") or {}).get("uitkomst") != GESLAAGD:
            uit.append(f"{label}: netwerkafscherming niet aangetoond")
    return uit


def swiftfin_cmd(a: argparse.Namespace) -> int:
    from . import swiftfin

    document: dict[str, Any] = {
        "schema": "jelly-leon-clients/p4-0-jc3-swiftfin-protocol/1",
        "begin": bewijs.nu(),
        "doel": "ADR-0009 herbeoordeeld: serverkant van Swiftfin 1.6.1 tegen de Jelly Leon 12.x-server en stock 12.x",
        "servers": {"jelly-leon": image_herkomst(a.image), "stock": image_herkomst(a.stock_image)},
        "resultaten": {},
        "niet_hier": bewijs.NIET_HIER,
    }
    for label, image in (("jelly-leon", a.image), ("stock", a.stock_image)):
        server = TestServer(image).start()
        try:
            server.inrichten()
            document["resultaten"][label] = {**swiftfin.run(server), "server_versie": server.info.get("Version")}
        finally:
            server.verwijder()
        log(f"swiftfin-protocol {label}: {document['resultaten'][label]['oordeel']['validatie']}")
    jl, st = document["resultaten"]["jelly-leon"], document["resultaten"]["stock"]
    document["vergelijking_met_stock"] = bewijs.vergelijk(jl["stappen"], st["stappen"])
    document["regressies"] = [v for v in document["vergelijking_met_stock"] if v["regressie"]]
    document["validatie"] = (
        "Sim-geslaagd" if jl["oordeel"]["validatie"] == "Sim-geslaagd" and not document["regressies"] else "Sim-mislukt"
    )
    document["eind"] = bewijs.nu()
    bewijs.schrijf(a.uit, document, geheimen=run_wachtwoorden())
    log(f"bewijs geschreven: {a.uit} — {document['validatie']} (app zelf: NIET GEVALIDEERD (Mac/Xcode))")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="client_compat", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="opdracht", required=True)
    pa = sub.add_parser("android", help="fork-apps in de emulator tegen de jelly-leon-image (en stock als controle)")
    pa.add_argument("--image", required=True, help="jelly-leon-image (lokaal gebouwd of uit CI)")
    pa.add_argument("--stock-image", default=STOCK_12_4)
    pa.add_argument("--soorten", help="emulators tegen de jelly-leon-image")
    pa.add_argument(
        "--vergelijk-soorten", help="emulators tegen stock (controlegroep); leeg = geen"
    )
    pa.add_argument("--uit", type=Path)
    pa.add_argument(
        "--bediend",
        choices=["fork", "officieel"],
        default="fork",
        help="welke van de twee geïnstalleerde apps bediend wordt (officieel = rol stock-native, JLT-63)",
    )
    pa.add_argument(
        "--rolproef",
        action="store_true",
        help="meet NativeShell en DeviceProfile (F5-S2 g); standaard alleen de telefoon op beide servers",
    )
    pa.add_argument(
        "--aanvullen",
        action="store_true",
        help="resultaten toevoegen aan een bestaand bewijs (een vervangen resultaat blijft zichtbaar)",
    )
    pa.add_argument(
        "--alleen-4gib",
        action="store_true",
        help="harde geheugengrens van 4 GiB: na een OOM-kill geen herhaling met 5 GiB (de run blijft Sim-mislukt)",
    )
    pa.add_argument(
        "--migratie-van",
        default=None,
        metavar="OUDE_IMAGE",
        help="eerst de kijkgeschiedenis op deze oude server (bv. stock 10.11.11 op digest) zaaien en dezelfde "
        "datamap met de nieuwe image migreren (JLT-60, clientdeel)",
    )
    pa.add_argument(
        "--overname-overdracht",
        type=Path,
        metavar="CLIENTPROEF_JSON",
        help="JLT-70: start de testserver op een werkkopie van de overgedragen datamap (clientproef.json van "
        "proefrun.py --clientproef) en laat een overgenomen gebruiker in de telefoon hervatten, met de fork- en de "
        "officiële app; --soorten, --vergelijk-soorten en --bediend gelden dan niet",
    )
    pb = sub.add_parser("aanbevelingen", help="S-G4-29: clientmatrix aanbevelingen in de emulators, met loggende proxy")
    pb.add_argument("--image", required=True, help="jelly-leon-image met aanbevelingen (S-G4-12, S-G4-20, S-G4-45)")
    pb.add_argument("--stock-image", default=STOCK_12_4)
    pb.add_argument("--soorten", help="emulators tegen de jelly-leon-image (drie standen per client)")
    pb.add_argument("--vergelijk-soorten", help="emulators tegen stock (twee metingen); leeg = geen")
    pb.add_argument("--bediend", choices=["fork", "officieel"], default="officieel")
    pb.add_argument("--aanvullen", action="store_true", help="resultaten toevoegen aan een bestaand bewijs (--uit)")
    pb.add_argument("--alleen-4gib", action="store_true", help="geen herhaling met 5 GiB na een OOM-kill")
    pb.add_argument("--negatief-d", action="store_true", help="negatieve proef (d): de emulator start niet")
    pb.add_argument("--uit", type=Path, required=True)
    pd = sub.add_parser("desktop", help="jellyfin-desktop 2.0.0 onder Xvfb tegen de jelly-leon-image")
    pd.add_argument("--image", required=True)
    pd.add_argument("--stock-image", default=STOCK_12_4)
    pd.add_argument("--build", type=Path, required=True, help="map met de gebouwde app (build/src/jellyfin-desktop)")
    pd.add_argument("--met-stock", action="store_true", help="ook tegen stock als controlegroep")
    pd.add_argument("--uit", type=Path, default=REPO / "docs/platform-v2/test-evidence/p4-0-jc3-desktop.json")
    ps = sub.add_parser("swiftfin", help="serverkant van het Swiftfin 1.6.1-protocol (de app zelf: Mac/Xcode nodig)")
    ps.add_argument("--image", required=True)
    ps.add_argument("--stock-image", default=STOCK_12_4)
    ps.add_argument("--uit", type=Path, default=REPO / "docs/platform-v2/test-evidence/p4-0-jc3-swiftfin-protocol.json")
    ph = sub.add_parser(
        "hervatproef", help="hervatten n keer herhalen op Jelly Leon en stock (één emulator per server)"
    )
    ph.add_argument("--image", required=True)
    ph.add_argument("--stock-image", default=STOCK_12_4)
    ph.add_argument("--soort", default="tv", choices=["telefoon", "tablet", "tv", "tv36"])
    ph.add_argument("--bediend", choices=["fork", "officieel"], default="fork")
    ph.add_argument("-n", type=int, default=5)
    ph.add_argument("--uit", type=Path, default=REPO / "docs/platform-v2/test-evidence/p4-0-jc3-hervatproef.json")
    pt = sub.add_parser("tv-segmenten", help="F6-S1 en JLT-63 op beide tv-apps, met de module aan, uit en op stock")
    pt.add_argument("--image", required=True, help="lokale Jelly Leon-image met de module Segments")
    pt.add_argument("--stock-image", default=STOCK_12_4)
    pt.add_argument("--uit", type=Path, default=REPO / "docs/platform-v2/test-evidence/f6-s1-tv-segmenten.json")
    pp = sub.add_parser("probeproef", help="S-G4-26: capabilityrapport en profieladvies op Android TV (a-d)")
    pp.add_argument("--image", required=True, help="lokale Jelly Leon-image met de module Devices")
    pp.add_argument("--stock-image", default=STOCK_12_4)
    pp.add_argument("--debug-apk", type=Path, required=True, help="debug-APK van androidtv (opt-out via run-as)")
    pp.add_argument("--apk-cache", type=Path, default=APK_CACHE)
    pp.add_argument("--uit", type=Path, default=REPO / "docs/platform-v2/test-evidence/s-g4-26-probe-tv.json")
    pm = sub.add_parser("machinevertaling", help="S-P5-130: gepubliceerde machinevertaling (JLT-25) per client")
    pm.add_argument("--image", required=True, help="jelly-leon-image met de module subtitles (S-P5-115)")
    pm.add_argument("--soorten", default="telefoon,tablet,tv", help="emulators en/of 'desktop'")
    pm.add_argument("--bediend", choices=["fork", "officieel"], default="fork")
    pm.add_argument("--build", type=Path, help="map met de desktop-build (alleen met desktop in --soorten)")
    pm.add_argument("--aanvullen", action="store_true", help="resultaten toevoegen aan een bestaand bewijs (--uit)")
    pm.add_argument("--uit", type=Path, required=True)
    sub.add_parser("bronnen", help="server-tag en SDK-versies voor de statische controle ($GITHUB_OUTPUT-regels)")
    a = p.parse_args(argv)
    if a.opdracht == "bronnen":
        from . import bronnen

        print(bronnen.github_output(REPO), end="")
        return 0
    if a.opdracht == "tv-segmenten":
        from . import segmentproef

        if not Path("/dev/kvm").exists():
            print("NIET GEDRAAID: /dev/kvm ontbreekt.", file=sys.stderr)
            return 2
        return segmentproef.run(a.image, a.stock_image, a.uit.resolve(), REPO, APK_CACHE)
    if a.opdracht == "probeproef":
        from . import probeproef

        if not Path("/dev/kvm").exists():
            print("NIET GEDRAAID: /dev/kvm ontbreekt.", file=sys.stderr)
            return 2
        return probeproef.run(a.image, a.stock_image, a.debug_apk.resolve(), a.uit.resolve(), REPO, a.apk_cache)
    if a.opdracht == "aanbevelingen":
        from . import aanbevelingen

        if not Path("/dev/kvm").exists():
            print("NIET GEDRAAID: /dev/kvm ontbreekt.", file=sys.stderr)
            return 2
        a.uit = a.uit.resolve()
        return aanbevelingen.cmd(a)
    if a.opdracht == "machinevertaling":
        from . import machinevertaling

        soorten = a.soorten.split(",")
        if any(s != "desktop" for s in soorten) and not Path("/dev/kvm").exists():
            print("NIET GEDRAAID: /dev/kvm ontbreekt.", file=sys.stderr)
            return 2
        if "desktop" in soorten and not (a.build and (a.build / "build/src/jellyfin-desktop").exists()):
            print("NIET GEDRAAID: --build zonder build/src/jellyfin-desktop.", file=sys.stderr)
            return 2
        a.uit = a.uit.resolve()
        return machinevertaling.cmd(a)
    if a.opdracht == "android":
        standaard = "telefoon" if a.rolproef else "telefoon,tv"
        a.soorten = standaard if a.soorten is None else a.soorten
        a.vergelijk_soorten = standaard if a.vergelijk_soorten is None else a.vergelijk_soorten
        if a.uit is None:
            naam = f"f5-s2-g-telefoon-{a.bediend}" if a.rolproef else "p4-0-jc3-android-emulator"
            naam = "p4-0-s-p40-70-jlt70-overname" if a.overname_overdracht else naam
            a.uit = REPO / "docs/platform-v2/test-evidence" / f"{naam}.json"
        if a.rolproef and "telefoon" not in (a.soorten + "," + a.vergelijk_soorten).split(","):
            p.error("--rolproef vraagt een telefoonrun")
        if not Path("/dev/kvm").exists():
            print("geen /dev/kvm: de emulator heeft KVM nodig", file=sys.stderr)
            return 2
    a.uit = a.uit.resolve()
    if a.opdracht == "android":
        return overname_cmd(a) if a.overname_overdracht else android_cmd(a)
    if a.opdracht == "swiftfin":
        return swiftfin_cmd(a)
    if a.opdracht == "hervatproef":
        return hervatproef_cmd(a)
    from . import desktop  # alleen nodig voor de desktopproef

    return desktop.main(a)


if __name__ == "__main__":
    raise SystemExit(main())
