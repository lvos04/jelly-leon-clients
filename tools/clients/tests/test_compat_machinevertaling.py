"""S-P5-130: beoordeling van de machinevertaling per client (puur), inclusief de negatieve proeven a, b en c."""

from compat import machinevertaling as mv
from compat import scenario as sc

SPOREN = [
    {"Index": 0, "Language": "eng", "DisplayTitle": "English - SUBRIP - External"},
    {"Index": 1, "Language": "nld", "DisplayTitle": "Dutch - SUBRIP - External"},
    {"Index": 2, "Language": "nld", "Title": "Machinevertaling", "DisplayTitle": "Machinevertaling - Dutch - SUBRIP"},
]
TITEL = "Machinevertaling - Dutch - SUBRIP - External"


def w(ondertitel: str, methoden=("DirectPlay",), redenen=(), afspelen=sc.GESLAAGD) -> dict:
    return {"afspelen": afspelen, "ondertitel": ondertitel, "methoden": list(methoden), "omzetredenen": list(redenen)}


def goed() -> tuple[dict, dict, dict]:
    return ({"hero": w("menselijk_nl"), "zonder": w("ander:eng")},
            {"hero": w("menselijk_nl"), "zonder": w("machine")}, w("machine"))


def test_spoorsoort():
    assert [mv.spoorsoort(SPOREN, i) for i in (0, 1, 2, -1, None, 9)] == [
        "ander:eng", "menselijk_nl", "machine", "geen", "geen", "onbekend:9"]


def test_alles_goed_is_geslaagd():
    st = mv.beoordeel(*goed(), TITEL)
    assert all(st[s]["uitkomst"] == sc.GESLAAGD for s in mv.VEREIST if s not in ("inloggen", "publicatie"))
    assert st["standaard_zonder_menselijk_nl"]["met_spoor"] == "machine"  # toegestaan, informatief


def test_negatief_a_machinevertaling_standaard_naast_menselijk_nl():
    voor, na, kies = goed()
    na["hero"] = w("machine")
    st = mv.beoordeel(voor, na, kies, TITEL)
    assert st["standaard_menselijk_nl"]["uitkomst"] == sc.MISLUKT
    stappen = {**st, "inloggen": {"uitkomst": sc.GESLAAGD}, "publicatie": {"uitkomst": sc.GESLAAGD}}
    assert mv.eindoordeel(stappen, {"oom_kill": False}, 4, mv.VEREIST)["validatie"] == "Sim-mislukt"


def test_negatief_b_andere_afspeelmethode_of_redenen_met_het_spoor():
    voor, na, _ = goed()
    st = mv.beoordeel(voor, na, w("machine", ("Transcode",), ("SubtitleCodecNotSupported",)), TITEL)
    assert st["methode_gelijk"]["uitkomst"] == sc.MISLUKT
    assert "hero/zonder_spoor→machinevertaling_gekozen" in st["methode_gelijk"]["verschil"]
    voor, na, kies = goed()
    na["zonder"] = w("machine", redenen=("ContainerNotSupported",))
    assert mv.beoordeel(voor, na, kies, TITEL)["methode_gelijk"]["uitkomst"] == sc.MISLUKT


def test_niet_kiesbaar_niet_afgespeeld_of_zonder_markering():
    voor, na, _ = goed()
    assert mv.beoordeel(voor, na, w("menselijk_nl"), TITEL)["spoor_te_kiezen"]["uitkomst"] == sc.MISLUKT
    voor, na, kies = goed()
    voor["zonder"] = w("ander:eng", afspelen=sc.MISLUKT)
    assert mv.beoordeel(voor, na, kies, TITEL)["methode_gelijk"]["uitkomst"] == sc.MISLUKT
    assert mv.beoordeel(*goed(), "Dutch - SUBRIP")["naam_machinevertaling"]["uitkomst"] == sc.MISLUKT


def test_negatief_c_oom_kill_of_geen_meting_is_sim_mislukt_met_reden():
    stappen = {s: {"uitkomst": sc.GESLAAGD} for s in mv.VEREIST}
    assert mv.eindoordeel(dict(stappen), {"oom_kill": False}, 4, mv.VEREIST)["validatie"] == "Sim-geslaagd"
    st = dict(stappen)
    oordeel = mv.eindoordeel(st, {"oom_kill": True}, 4, mv.VEREIST)
    assert oordeel["validatie"] == "Sim-mislukt" and "OOM-kill" in st["geheugen"]["reden"]
    assert mv.eindoordeel(dict(stappen), {"fout": "x"}, 4, mv.VEREIST)["validatie"] == "Sim-mislukt"


def test_waarneming_kiest_laatst_gemeld_spoor_en_verzamelt_redenen():
    def m(t, idx, methode="DirectPlay", redenen=None):
        return sc.Monster(t=t, sessie="s", item_id="i", positie_s=4 + t, gepauzeerd=False, methode=methode,
                          ondertitel=idx, audio=None, client="c", versie="v",
                          transcode={"TranscodeReasons": redenen} if redenen else None)

    rij = [m(0, 1), m(3, 1), m(6, 2, "Transcode", ["SubtitleCodecNotSupported"])]
    gekozen = mv.waarneming(rij, "i", SPOREN, gekozen=True)
    assert gekozen["ondertitel"] == "machine" and gekozen["methoden"] == ["DirectPlay", "Transcode"]
    assert gekozen["omzetredenen"] == ["SubtitleCodecNotSupported"]
    assert mv.waarneming(rij, "i", SPOREN, gekozen=False)["ondertitel"] == "menselijk_nl"


def runs(oom_ref: bool = False) -> tuple[dict, dict]:
    voor, na, kies = goed()
    ok = {"uitkomst": sc.GESLAAGD}
    ref = {"stappen": {"inloggen": ok, "afspelen_zonder_spoor": ok, "metingen": {"zonder_spoor": voor}},
           "geheugen": {"oom_kill": oom_ref}}
    mt = {"stappen": {"inloggen": ok, "publicatie": ok,
                      "metingen": {"met_spoor": na, "machinevertaling_gekozen": kies, "machine_titel": TITEL}},
          "geheugen": {"oom_kill": False}}
    return ref, mt


def test_combineer_referentie_en_machinevertalingsrun():
    uit = mv.combineer(*runs(), 4)
    assert uit["oordeel"]["validatie"] == "Sim-geslaagd"
    assert uit["referentie_zonder_spoor"]["oordeel"]["validatie"] == "Sim-geslaagd"
    # een OOM-kill in de referentierun telt mee: de vergelijking is dan niet te vertrouwen
    uit = mv.combineer(*runs(oom_ref=True), 4)
    assert uit["oordeel"]["mislukte_stappen"] == ["referentie_zonder_spoor"]
    # zonder meting in de referentie: de JLT-25-stappen ontbreken en tellen als mislukt
    ref, mt = runs()
    ref["stappen"]["metingen"] = {}
    assert "methode_gelijk" in mv.combineer(ref, mt, 4)["oordeel"]["mislukte_stappen"]
    # desktop: geen geheugengrens
    ref, mt = runs()
    ref.pop("geheugen"), mt.pop("geheugen")
    assert mv.combineer(ref, mt, None)["oordeel"]["validatie"] == "Sim-geslaagd"
