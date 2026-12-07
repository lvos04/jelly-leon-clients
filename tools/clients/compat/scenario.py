"""Beoordelingsregels van de clientscenario's (puur, zonder Docker of emulator; unit-getest).

Alle oordelen gaan over wat de **server** ziet: de sessie die de client zelf meldt (``GET /Sessions``) en de
kijkgegevens die de server bewaart. Een client die niets meldt, geldt als mislukt — nooit als geslaagd.

Uitkomsten per stap: ``geslaagd``, ``mislukt`` of ``niet_aanwezig`` (de server levert de functie niet, bv. geen
mediasegmenten zonder segmentprovider: capability_unavailable). Alleen ``geslaagd``/``mislukt`` tellen mee in het
eindoordeel; ``niet_aanwezig`` staat er met reden bij en is nooit een verkapt "geslaagd".
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any

TICKS = 10_000_000
NL_TALEN = {"dut", "nld", "nl", "nl-nl"}
EN_TALEN = {"eng", "en", "en-us", "en-gb"}

GESLAAGD, MISLUKT, NIET_AANWEZIG = "geslaagd", "mislukt", "niet_aanwezig"


@dataclass(frozen=True)
class Monster:
    """Eén waarneming van een clientsessie aan de serverkant."""

    t: float
    sessie: str
    item_id: str | None
    positie_s: float
    gepauzeerd: bool
    methode: str | None
    ondertitel: int | None
    audio: int | None
    transcode: dict[str, Any] | None
    client: str
    versie: str


def monster(sessie: dict[str, Any], t: float) -> Monster:
    ps = sessie.get("PlayState") or {}
    np = sessie.get("NowPlayingItem") or {}
    ti = sessie.get("TranscodingInfo")
    return Monster(
        t=round(t, 2),
        sessie=str(sessie.get("Id", "")),
        item_id=np.get("Id"),
        positie_s=round((ps.get("PositionTicks") or 0) / TICKS, 2),
        gepauzeerd=bool(ps.get("IsPaused")),
        methode=ps.get("PlayMethod"),
        ondertitel=ps.get("SubtitleStreamIndex"),
        audio=ps.get("AudioStreamIndex"),
        transcode={
            k: ti.get(k)
            for k in (
                "VideoCodec",
                "AudioCodec",
                "Container",
                "IsVideoDirect",
                "IsAudioDirect",
                "TranscodeReasons",
                "HardwareAccelerationType",
            )
        }
        if ti
        else None,
        client=str(sessie.get("Client") or ""),
        versie=str(sessie.get("ApplicationVersion") or ""),
    )


def van_item(monsters: list[Monster], item_id: str) -> list[Monster]:
    return [m for m in monsters if m.item_id == item_id]


def _loopt(rij: list[Monster], minimaal_s: float) -> tuple[bool, float]:
    """Loopt de positie echt op? (niet gepauzeerd, monotoon, in totaal ≥ minimaal_s)."""
    spelend = [m for m in rij if not m.gepauzeerd]
    if len(spelend) < 2:
        return False, 0.0
    opgelopen = spelend[-1].positie_s - spelend[0].positie_s
    stijgend = all(b.positie_s >= a.positie_s for a, b in zip(spelend, spelend[1:], strict=False))
    return stijgend and opgelopen >= minimaal_s and spelend[-1].positie_s > spelend[-2].positie_s, round(opgelopen, 2)


def spelende_staart(rij: list[Monster], speling_s: float = 5.0) -> list[Monster]:
    """Het laatste aaneengesloten stuk waarin de positie echt speelt: niet gepauzeerd en per stap
    0 ≤ Δpositie ≤ Δt + speling (geen sprong). Een sprong — bv. eerst een melding op 0 en een seconde later op het
    hervatpunt — breekt de staart, zodat die sprong nooit als 'opgelopen' telt."""
    spelend: list[Monster] = []
    for m in rij:  # gelijke opeenvolgende posities samenvoegen (vroegste melding): een client die maar elke paar
        if m.gepauzeerd:  # seconden zijn positie bijwerkt, springt dan niet schijnbaar
            continue
        if not spelend or spelend[-1].positie_s != m.positie_s:
            spelend.append(m)
    if not spelend:
        return []
    staart = [spelend[-1]]
    for vorige in reversed(spelend[:-1]):
        na = staart[0]
        if 0 <= na.positie_s - vorige.positie_s <= (na.t - vorige.t) + speling_s:
            staart.insert(0, vorige)
        else:
            break
    return staart


def genoeg_opgelopen(rij: list[Monster], minimaal_s: float) -> bool:
    """Stopcriterium bij het volgen: ≥ 3 meldingen in de spelende staart en ≥ minimaal_s echt opgelopen (review P4-0:
    eerder telde de sprong van een 0-melding naar het hervatpunt als opgelopen en stopte het volgen na 2 s)."""
    staart = spelende_staart(rij)
    return len(staart) >= 3 and staart[-1].positie_s - staart[0].positie_s >= minimaal_s


def meest_voorkomend(waarden: list[Any]) -> Any:
    waarden = [w for w in waarden if w is not None]
    return Counter(waarden).most_common(1)[0][0] if waarden else None


def beoordeel_afspelen(
    monsters: list[Monster], item_id: str, *, verwachte_methode: str | None = None, minimaal_s: float = 2.0
) -> dict[str, Any]:
    """Afspelen geslaagd = de client meldt dit item, de positie loopt ≥ minimaal_s op en (optioneel) met de verwachte
    afspeelmethode (``DirectPlay`` of ``Transcode``; DirectStream telt niet als transcode)."""
    rij = van_item(monsters, item_id)
    loopt, opgelopen = _loopt(rij, minimaal_s)
    methode = meest_voorkomend([m.methode for m in rij])
    transcode = next((m.transcode for m in reversed(rij) if m.transcode), None)
    redenen = []
    if not rij:
        redenen.append("de client meldde dit item niet aan de server")
    elif not loopt:
        redenen.append(f"positie liep niet ≥ {minimaal_s:g} s op (opgelopen {opgelopen} s)")
    if verwachte_methode and rij and methode != verwachte_methode:
        redenen.append(f"afspeelmethode {methode!r}, verwacht {verwachte_methode!r}")
    return {
        "uitkomst": MISLUKT if redenen else GESLAAGD,
        "methode": methode,
        "opgelopen_s": opgelopen,
        "posities_s": [m.positie_s for m in rij][-8:],
        "transcode": transcode,
        "client": rij[-1].client if rij else None,
        "versie": rij[-1].versie if rij else None,
        **({"reden": "; ".join(redenen)} if redenen else {}),
    }


def beoordeel_hervatten(
    monsters: list[Monster], item_id: str, hervat_s: float, *, marge_s: float = 10.0
) -> dict[str, Any]:
    """Hervatten op het juiste punt: de geschatte startpositie ligt binnen ± marge_s van het hervatpunt en loopt op.

    De monsters beginnen (t = 0) op het moment van de startactie (knop of opdracht). Een client meldt zijn positie pas
    na enkele seconden; de startpositie wordt daarom geschat als ``eerste gemelde positie − t van die melding`` (een
    trage start maakt de schatting lager, nooit hoger). Begint de client bij 0, dan is dat altijd mislukt.
    """
    alle = van_item(monsters, item_id)
    rij = [m for m in alle if m.positie_s > 0] or alle
    if not rij:
        return {"uitkomst": MISLUKT, "reden": "de client meldde het item niet", "hervatpunt_s": hervat_s}
    eerste = rij[0]
    geschat = round(eerste.positie_s - eerste.t, 2)
    loopt, opgelopen = _loopt(rij, 2.0)
    redenen = []
    if not hervat_s - marge_s <= geschat <= hervat_s + marge_s:
        redenen.append(f"geschatte startpositie {geschat} s ligt buiten {hervat_s:g} ± {marge_s:g} s")
    if not loopt:
        redenen.append(f"positie liep niet op (opgelopen {opgelopen} s)")
    return {
        "uitkomst": MISLUKT if redenen else GESLAAGD,
        "hervatpunt_s": hervat_s,
        "eerste_positie_s": eerste.positie_s,
        "eerste_melding_na_s": eerste.t,
        "geschatte_startpositie_s": geschat,
        "afwijking_s": round(geschat - hervat_s, 2),
        "opgelopen_s": opgelopen,
        "posities_s": [m.positie_s for m in rij][-8:],
        # Voor diagnose alle meldingen, ook die op 0 (welke sessie meldde wat, en wanneer).
        "meldingen": [[m.t, m.positie_s, m.sessie[:8]] for m in alle][:12],
        "eerst_een_melding_op_0": bool(alle) and alle[0].positie_s == 0 and any(m.positie_s > 0 for m in alle),
        **({"reden": "; ".join(redenen)} if redenen else {}),
    }


def beoordeel_bewaard(
    userdata: dict[str, Any], laatste_positie_s: float, *, tolerantie_s: float = 15.0
) -> dict[str, Any]:
    """Na stoppen bewaart de server het hervatpunt dat de client meldde (± tolerantie)."""
    bewaard = (userdata.get("PlaybackPositionTicks") or 0) / TICKS
    ok = abs(bewaard - laatste_positie_s) <= tolerantie_s and bewaard > 0
    uit = {
        "uitkomst": GESLAAGD if ok else MISLUKT,
        "bewaard_s": round(bewaard, 2),
        "laatste_gemelde_positie_s": laatste_positie_s,
        "tolerantie_s": tolerantie_s,
    }
    if not ok:
        uit["reden"] = "bewaard hervatpunt wijkt af van de laatst gemelde positie"
    return uit


def beoordeel_ondertitel(
    monsters: list[Monster], item_id: str, verwacht: int | None, *, vanaf_t: float = 0.0
) -> dict[str, Any]:
    """De client meldt (vanaf ``vanaf_t``) het verwachte ondertitelspoor voor dit item."""
    rij = [m for m in van_item(monsters, item_id) if m.t >= vanaf_t]
    gemeld = [m.ondertitel for m in rij]
    if verwacht is None:
        return {"uitkomst": MISLUKT, "reden": "geen verwacht ondertitelspoor bepaald", "gemeld": gemeld[-6:]}
    ok = bool(rij) and verwacht in gemeld
    uit = {"uitkomst": GESLAAGD if ok else MISLUKT, "verwacht_index": verwacht, "gemeld": gemeld[-6:]}
    if ok:
        uit["eerst_gemeld_na_s"] = next(m.t for m in rij if m.ondertitel == verwacht)
    if not ok:
        uit["reden"] = "client meldde het verwachte ondertitelspoor niet" if rij else "de client meldde het item niet"
    return uit


def beoordeel_segmenten(per_item: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Skipknoppen kunnen alleen beproefd worden als de server segmenten levert (12.x: alleen via een provider)."""
    aantallen = {naam: len(lijst) for naam, lijst in per_item.items()}
    if not any(aantallen.values()):
        return {
            "uitkomst": NIET_AANWEZIG,
            "aantallen": aantallen,
            "reden": "capability_unavailable: de server levert geen mediasegmenten (Jellyfin 12.4 heeft geen "
            "ingebouwde segmentprovider en de Jelly Leon-plugin 12.4.0-jl.0 implementeert er geen; F6 volgt "
            "in P4) — skipknoppen niet beproefd",
        }
    return {"uitkomst": GESLAAGD, "aantallen": aantallen}


def beoordeel_migratie(
    voor: dict[str, Any], na: dict[str, Any], gezaaid: dict[str, Any]
) -> dict[str, Any]:
    """JLT-60, clientdeel: kijkgegevens vóór (oude server) = na (gemigreerde server), per veld.

    Een vergelijking van twee lege of niet-gezaaide momentopnamen is géén bewijs: eerst moet ``voor`` de gezaaide
    kijkgeschiedenis echt bevatten (hervatpunt in ticks, gezien met aantal, favoriet, het item in de hervatlijst);
    anders is de uitkomst mislukt — nooit een verkapt "0 verschillen = geslaagd".
    ``gezaaid``: ``{"hervat": (naam, ticks), "gezien": (naam, aantal), "favoriet": naam}``.
    """
    items = voor.get("items") or {}
    hervat_naam, hervat_ticks = gezaaid["hervat"]
    gezien_naam, gezien_aantal = gezaaid["gezien"]
    ontbreekt = []
    if (items.get(hervat_naam) or {}).get("PlaybackPositionTicks") != hervat_ticks:
        ontbreekt.append(f"hervatpunt {hervat_naam}")
    if hervat_naam not in (voor.get("hervatlijst") or []):
        ontbreekt.append(f"{hervat_naam} in de hervatlijst")
    g = items.get(gezien_naam) or {}
    if not (g.get("Played") is True and g.get("PlayCount") == gezien_aantal):
        ontbreekt.append(f"gezien {gezien_naam} ({gezien_aantal}×)")
    if (items.get(gezaaid["favoriet"]) or {}).get("IsFavorite") is not True:
        ontbreekt.append(f"favoriet {gezaaid['favoriet']}")
    verschillen = [
        {"waar": f"{item}.{veld}", "voor": waarde, "na": (na.get("items") or {}).get(item, {}).get(veld)}
        for item, rij in items.items()
        for veld, waarde in rij.items()
        if (na.get("items") or {}).get(item, {}).get(veld) != waarde
    ]
    verschillen += [
        {"waar": k, "voor": voor.get(k), "na": na.get(k)}
        for k in ("hervatlijst", "voorkeuren")
        if voor.get(k) != na.get(k)
    ]
    uit: dict[str, Any] = {
        "uitkomst": MISLUKT if ontbreekt or verschillen else GESLAAGD,
        "verschillen": verschillen,
    }
    if ontbreekt:
        uit["reden"] = "de gezaaide kijkgeschiedenis staat niet op de oude server: " + ", ".join(ontbreekt)
    elif verschillen:
        uit["reden"] = f"{len(verschillen)} verschil(len) in de kijkgegevens na de migratie"
    return uit


def serie_seizoenen(teksten: list[str], serie: str, aantal: int) -> dict[str, Any]:
    """Seriepagina: de naam staat er en de seizoenen zijn zichtbaar ('Season 1'… in de web-client, 'SEASONS' + het
    aantal in de tv-app)."""
    seizoenen = [t for t in teksten if re.fullmatch(r"(?i)season \d+", t.strip())]
    tv_vorm = any(t.strip().upper() == "SEASONS" for t in teksten) and str(aantal) in [t.strip() for t in teksten]
    ok = serie in teksten and (len(seizoenen) >= aantal or tv_vorm)
    return {"ok": ok, "seizoenen": seizoenen, "tv_telling": tv_vorm}


def spoor_index(media_streams: list[dict[str, Any]], talen: set[str], soort: str = "Subtitle") -> int | None:
    for s in media_streams:
        if s.get("Type") == soort and str(s.get("Language") or "").lower() in talen:
            return s.get("Index")
    return None


# --- aanbevelingen (S-G4-29, B03-037 / JLT-14) ---------------------------------------------------------------------

RIJ_TITEL = "Aanbevolen voor jou"
AANPASSEN = "Aanbevelingen aanpassen"
# Teksten die alleen in de geopende instellingendialoog staan (strings.ts van jelly-leon-web), niet in de rij zelf.
DIALOOG_TEKENS = ("Plaats van de rij", "Verrassingsniveau", "Geschiedenis pauzeren", "Redenen tonen")
THUISRIJ_PAD = "/media/v1/recommendations/home"
SIMILAR_PAD = r"/(?:Items|Movies|Shows)/[0-9a-fA-F-]{32,36}/Similar"
STANDEN = ("aan_zonder_volgorde", "aan_met_volgorde", "uit")


def _gezien(teksten: list[str], tekst: str) -> bool:
    return any(t.strip() == tekst for t in teksten)


def rij_gebied(knopen: list[Any]) -> list[str]:
    """De teksten tussen de rijkop en de volgende startschermrij (op hoogte): alleen wat de rij zelf toont, niet de
    kaarten van "Recently Added" daaronder (die kunnen dezelfde titels hebben)."""
    kop = next((k for k in knopen if k.label.strip() == RIJ_TITEL), None)
    if kop is None:
        return []
    volgende = [k.bounds[1] for k in knopen if k.bounds[1] > kop.bounds[3]
                and re.match(r"(?i)^(recently added|continue watching|next up|my media|latest)", k.label.strip())]
    grens = min(volgende, default=10**9)
    return [k.label for k in knopen if k.label and kop.bounds[1] <= k.bounds[1] < grens]


def beoordeel_rij(
    teksten: list[str], log: list[tuple[str, str, int]], verwacht_rij: bool, verwachte_titels: list[str],
    rij_teksten: list[str] | None = None,
) -> dict[str, Any]:
    """Webclient (telefoon/tablet): de rij staat er precies als verwacht, de kaarten tonen de titels van de server en
    de proxy zag de thuisroute. Verwacht ``verwacht_rij`` onwaar (plugin uit, stock): geen rij en geen aanroep met
    status 200 van de thuisroute."""
    rij = _gezien(teksten, RIJ_TITEL)
    knop = _gezien(teksten, AANPASSEN)
    thuis = [s for m, p, s in log if m == "GET" and p == THUISRIJ_PAD]
    rij_teksten = teksten if rij_teksten is None else rij_teksten
    titels = sorted({t for t in verwachte_titels if _gezien(rij_teksten, t)})
    redenen = []
    if verwacht_rij:
        if not rij:
            redenen.append(f"de rij '{RIJ_TITEL}' is niet zichtbaar")
        if not knop:
            redenen.append(f"'{AANPASSEN}' is niet zichtbaar")
        if 200 not in thuis:
            redenen.append(f"de proxy zag {THUISRIJ_PAD} niet met status 200 (gezien: {thuis})")
        if verwachte_titels and not titels:
            redenen.append("geen enkele titel van de thuisroute staat in de rij zelf (UI-dump)")
    else:
        if rij:
            redenen.append(f"de rij '{RIJ_TITEL}' is zichtbaar terwijl die er niet hoort te zijn")
        if 200 in thuis:
            redenen.append(f"{THUISRIJ_PAD} gaf 200 terwijl dat niet hoort")
    return {
        "uitkomst": MISLUKT if redenen else GESLAAGD,
        "verwacht_rij": verwacht_rij,
        "rij_zichtbaar": rij,
        "aanpassen_zichtbaar": knop,
        "thuisroute_statussen": thuis,
        "titels_in_ui": titels,
        "verwachte_titels": sorted(verwachte_titels),
        "melding_in_rij": [t for t in rij_teksten if t.strip() and t.strip() != RIJ_TITEL][:6],
        **({"reden": "; ".join(redenen)} if redenen else {}),
    }


def beoordeel_aanpassen(teksten_na_tik: list[str]) -> dict[str, Any]:
    """"Aanbevelingen aanpassen" is bruikbaar: na de tik staat de instellingendialoog er (eigen instellingsteksten)."""
    tekens = [x for x in DIALOOG_TEKENS if _gezien(teksten_na_tik, x)]
    ok = bool(tekens)
    return {
        "uitkomst": GESLAAGD if ok else MISLUKT,
        "dialooggedeelten": tekens,
        **({} if ok else {"reden": "na de tik verscheen de instellingendialoog niet"}),
    }


def beoordeel_meer_zoals_dit(
    teksten: list[str], log: list[tuple[str, str, int]], server_titels: list[str], andere_titels: list[str]
) -> dict[str, Any]:
    """Android TV (native): de proxy zag ``/Items/{id}/Similar`` met 200 en de UI-dump toont precies de titels die de
    server als Similar teruggeeft: alle verwachte titels, en bij een lege uitkomst geen enkele andere filmtitel."""
    statussen = [s for m, p, s in log if m == "GET" and re.fullmatch(SIMILAR_PAD, p)]
    zichtbaar = sorted({t for t in {*server_titels, *andere_titels} if _gezien(teksten, t)})
    redenen = []
    if 200 not in statussen:
        redenen.append(f"de proxy zag geen /Items/{{id}}/Similar met status 200 (gezien: {statussen})")
    ontbreekt = sorted(set(server_titels) - set(zichtbaar))
    teveel = sorted(set(zichtbaar) - set(server_titels))
    if ontbreekt:
        redenen.append(f"titels uit de server ontbreken in de UI-dump: {ontbreekt}")
    if teveel:
        redenen.append(f"de UI-dump toont titels die de server niet teruggaf: {teveel}")
    return {
        "uitkomst": MISLUKT if redenen else GESLAAGD,
        "similar_statussen": statussen,
        "server_titels": sorted(server_titels),
        "titels_in_ui": zichtbaar,
        "meer_zoals_dit_zichtbaar": _gezien(teksten, "More like this"),
        **({"reden": "; ".join(redenen)} if redenen else {}),
    }


def gelijk_aan_stock(stand: dict[str, Any], stock: list[dict[str, Any]]) -> dict[str, Any]:
    """Plugin uit of zonder volgorde: de titelverzameling in de UI is gelijk aan die van stock (alle stockmetingen)."""
    verzameling = sorted(stand.get("titels_in_ui") or [])
    stock_sets = [sorted(m.get("titels_in_ui") or []) for m in stock]
    ok = bool(stock_sets) and all(s == verzameling for s in stock_sets)
    return {
        "uitkomst": GESLAAGD if ok else MISLUKT,
        "titels": verzameling,
        "stock": stock_sets,
        **({} if ok else {"reden": "de verzameling wijkt af van stock (of er is geen stockmeting)"}),
    }


def stock_spreiding(metingen: list[dict[str, Any]]) -> dict[str, Any]:
    """Stock twee keer gemeten: beide metingen geslaagd en als verzameling gelijk (de spreiding is nul)."""
    sets = [sorted(m.get("titels_in_ui") or []) for m in metingen]
    ok = len(metingen) >= 2 and all(m.get("uitkomst") == GESLAAGD for m in metingen) and all(s == sets[0] for s in sets)
    return {
        "uitkomst": GESLAAGD if ok else MISLUKT,
        "metingen": len(metingen),
        "titelverzamelingen": sets,
        **({} if ok else {"reden": "minder dan twee geslaagde metingen of de verzamelingen verschillen"}),
    }


def matrix_rol(app: str, bediend: str, soort: str) -> str:
    """Rol per client (BOUWPLAN F2.9.5): telefoon en tablet tonen de web-client van de server; de tv-app is native."""
    if soort in ("telefoon", "tablet"):
        return "Jelly Leon-web-client"
    return "stock-client" if bediend == "officieel" else "stock-client (Jelly Leon-build, native)"


def proxy_samenvatting(log: list[tuple[str, str, int]]) -> dict[str, int]:
    """Het proxylog als tellingen per methode, pad (id's vervangen door {id}) en status; geen ruwe regels."""
    tellingen = Counter(
        f"{m} {re.sub(r'[0-9a-fA-F-]{32,36}', '{id}', p)} {s}" for m, p, s in log
    )
    return dict(sorted(tellingen.items()))


def eindoordeel(stappen: dict[str, dict[str, Any]], vereist: list[str]) -> dict[str, Any]:
    """Sim-geslaagd alleen als elke vereiste stap geslaagd is; een ontbrekende stap telt als mislukt."""
    mislukt = [s for s in vereist if stappen.get(s, {}).get("uitkomst") != GESLAAGD]
    niet_aanwezig = [s for s, v in stappen.items() if v.get("uitkomst") == NIET_AANWEZIG]
    return {
        "validatie": "Sim-mislukt" if mislukt else "Sim-geslaagd",
        "mislukte_stappen": mislukt,
        "niet_aanwezig": niet_aanwezig,
    }


def als_dict(monsters: list[Monster]) -> list[dict[str, Any]]:
    return [asdict(m) for m in monsters]
