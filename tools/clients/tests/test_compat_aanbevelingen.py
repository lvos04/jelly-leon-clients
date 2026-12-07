"""S-G4-29: beoordelingsregels van de aanbevelingenmatrix (puur) en de negatieve proef d (emulator start niet)."""

from pathlib import Path
from types import SimpleNamespace

from compat import aanbevelingen as ab
from compat import scenario as sc

FILMS = ["hero", "sintel-60s-referentie", "tears_of_steel"]
UI_RIJ = ["My Media", sc.RIJ_TITEL, sc.AANPASSEN, "hero", "tears_of_steel"]
HOME = ("GET", sc.THUISRIJ_PAD, 200)
ID = "0123456789abcdef0123456789abcdef"


def test_rij_zichtbaar_met_proxy_en_titels():
    r = sc.beoordeel_rij(UI_RIJ, [HOME], True, ["hero", "tears_of_steel"])
    assert r["uitkomst"] == sc.GESLAAGD and r["titels_in_ui"] == ["hero", "tears_of_steel"]


def test_rij_mislukt_zonder_proxytreffer_of_zonder_knop():
    assert sc.beoordeel_rij(UI_RIJ, [], True, ["hero"])["uitkomst"] == sc.MISLUKT
    assert sc.beoordeel_rij([sc.RIJ_TITEL, "hero"], [HOME], True, ["hero"])["uitkomst"] == sc.MISLUKT
    assert sc.beoordeel_rij(["My Media"], [HOME], True, ["hero"])["uitkomst"] == sc.MISLUKT


def test_geen_rij_op_stock_of_plugin_uit():
    assert sc.beoordeel_rij(["My Media"], [], False, [])["uitkomst"] == sc.GESLAAGD
    assert sc.beoordeel_rij(UI_RIJ, [], False, [])["uitkomst"] == sc.MISLUKT  # rij waar die niet hoort
    assert sc.beoordeel_rij(["My Media"], [HOME], False, [])["uitkomst"] == sc.MISLUKT


def test_aanpassen_bruikbaar_alleen_met_dialoog():
    assert sc.beoordeel_aanpassen([sc.AANPASSEN, "Verrassingsniveau"])["uitkomst"] == sc.GESLAAGD
    assert sc.beoordeel_aanpassen([sc.RIJ_TITEL, sc.AANPASSEN])["uitkomst"] == sc.MISLUKT


def test_meer_zoals_dit_met_en_zonder_provideruitvoer():
    log = [("GET", f"/Items/{ID}/Similar", 200)]
    ui = ["hero", "More like this", "tears_of_steel", "sintel-60s-referentie"]
    ok = sc.beoordeel_meer_zoals_dit(ui, log, ["tears_of_steel", "sintel-60s-referentie"], FILMS[1:])
    assert ok["uitkomst"] == sc.GESLAAGD
    # de server geeft titels, maar de UI toont ze niet
    assert sc.beoordeel_meer_zoals_dit(["hero"], log, ["tears_of_steel"], FILMS)["uitkomst"] == sc.MISLUKT
    # lege uitkomst (plugin uit): een filmtitel in de rij is dan fout; geen Similar-verzoek ook
    assert sc.beoordeel_meer_zoals_dit(["hero"], log, [], FILMS[1:])["uitkomst"] == sc.GESLAAGD
    assert sc.beoordeel_meer_zoals_dit(["tears_of_steel"], log, [], FILMS)["uitkomst"] == sc.MISLUKT
    assert sc.beoordeel_meer_zoals_dit(["hero"], [], [], FILMS)["uitkomst"] == sc.MISLUKT


def test_gelijk_aan_stock_en_spreiding():
    leeg = {"uitkomst": sc.GESLAAGD, "titels_in_ui": []}
    assert sc.gelijk_aan_stock(leeg, [leeg, leeg])["uitkomst"] == sc.GESLAAGD
    assert sc.gelijk_aan_stock({"titels_in_ui": ["hero"]}, [leeg, leeg])["uitkomst"] == sc.MISLUKT
    assert sc.gelijk_aan_stock(leeg, [])["uitkomst"] == sc.MISLUKT
    assert sc.stock_spreiding([leeg, leeg])["uitkomst"] == sc.GESLAAGD
    assert sc.stock_spreiding([leeg])["uitkomst"] == sc.MISLUKT
    assert sc.stock_spreiding([leeg, {**leeg, "titels_in_ui": ["x"]}])["uitkomst"] == sc.MISLUKT


def test_rollen_en_proxysamenvatting():
    assert sc.matrix_rol("android", "officieel", "tablet") == "Jelly Leon-web-client"
    assert sc.matrix_rol("androidtv", "officieel", "tv") == "stock-client"
    samen = sc.proxy_samenvatting([("GET", f"/Items/{ID}/Similar", 200)] * 2)
    assert samen == {"GET /Items/{id}/Similar 200": 2}


class Stuk:
    """Een emulator die niet start (negatieve proef d)."""

    def __init__(self, *_, **__):
        pass

    def start(self):
        raise RuntimeError("emulator niet opgestart")

    def geheugen(self):
        return {}

    def gastlog(self):
        return {}

    def stop(self):
        pass


def test_negatief_d_emulator_start_niet_geeft_sim_mislukt(tmp_path: Path):
    apk = {"fork": {"pad": str(tmp_path / "f.apk"), "versionName": "1", "pakket": "p.f", "sha256": "a"},
           "officieel": {"pad": str(tmp_path / "o.apk"), "versionName": "1", "pakket": "p.o", "sha256": "b"}}
    server = SimpleNamespace(netwerk=None, jf=object())
    r = ab.meet_client(server, None, "tv", {"androidtv": apk}, tmp_path, "t", "officieel", 4,
                       sc.STANDEN, False, Stuk)
    assert r["oordeel"]["validatie"] == "Sim-mislukt" and "emulator niet opgestart" in r["fout"]
    assert set(r["oordeel"]["mislukte_stappen"]) >= set(sc.STANDEN)


def test_matrix_bevat_versie_sha_rol_en_niet_gevalideerd():
    doc = {"resultaten": {"jelly-leon": {"tv": {"officieel": {
        "client": "androidtv 0.19.10 (officieel, org.jellyfin.androidtv)", "rol": "stock-client",
        "pakket": {"versionName": "0.19.10", "sha256": "ab" * 32}, "oordeel": {"validatie": "Sim-geslaagd"}}}}}}
    rijen = ab.matrix_rijen(doc, {"versie": "2.0.0", "sha256": "—", "uitkomst": "Geblokkeerd"})
    assert rijen[0]["versie"] == "0.19.10" and rijen[0]["sha256"] == "ab" * 32 and rijen[0]["rol"] == "stock-client"
    tekst = ab.matrix_markdown(doc, rijen)
    assert "Geblokkeerd" in tekst and "NIET GEVALIDEERD (Mac/Xcode)" in tekst and "NIET GEVALIDEERD (hardware)" in tekst


def test_rij_gebied_telt_geen_kaarten_van_recently_added():
    from compat.emulator import Knoop

    def k(tekst, y):
        return Knoop(tekst, "", "android.view.View", "", (0, y, 100, y + 40), False, False)

    knopen = [k(sc.RIJ_TITEL, 100), k("Er is niets nieuws binnen je profielinstellingen.", 160),
              k("Recently Added in Films", 300), k("hero", 360)]
    gebied = sc.rij_gebied(knopen)
    assert "hero" not in gebied and sc.RIJ_TITEL in gebied
    # de titel staat alleen onder "Recently Added": de rij zelf toont hem niet, dus mislukt
    r = sc.beoordeel_rij(["hero", sc.RIJ_TITEL], [HOME], True, ["hero"], gebied)
    assert r["uitkomst"] == sc.MISLUKT and r["titels_in_ui"] == []
    assert sc.rij_gebied([k("hero", 10)]) == []
