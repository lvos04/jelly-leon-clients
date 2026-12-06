"""JLC-0007 (B03-069): de Android TV-haken voor capabilityrapport en profieladvies blijven bestaan en beperkend."""

import re

from clients_common import DEFAULT_REPO_ROOT

APP = DEFAULT_REPO_ROOT / "androidtv/app/src/main/java/org/jellyfin/androidtv"
ADVIES = APP / "util/profile/jellyLeonAdvies.kt"


def lees(pad):
    return pad.read_text(encoding="utf-8")


def test_profiel_loopt_door_de_beperkende_samenvoeging():
    bron = lees(APP / "util/profile/deviceProfile.kt")
    wrapper = bron.split("fun createDeviceProfile(\n\tcontext: Context,", 1)[1].split("\nfun ", 1)[0]
    assert "JellyLeonAdvies.voegSamen(createDeviceProfile(" in wrapper


def test_sessiestart_en_opt_out_zijn_gekoppeld():
    assert "JellyLeonAdvies.bijSessieStart(" in lees(APP / "JellyfinApplication.kt")
    scherm = lees(APP / "ui/preference/screen/PlaybackAdvancedPreferencesScreen.kt")
    assert "JellyLeonVoorkeuren.automatischRapport" in scherm
    # BG-30: standaard automatisch.
    assert re.search(r'automatischRapport = booleanPreference\("automatisch_rapport", true\)', lees(ADVIES))


def test_alleen_beperkend_en_eenmaal_per_versie():
    bron = lees(ADVIES)
    assert 'tekst(regel["kind"]) == "restrict"' in bron
    assert 'if (tekst(it) != "deny") return false' in bron
    assert "automatisch && gestuurdeVersie != versie && gevraagd" in bron
    # Het samengevoegde top-level `options` van het advies (kan verruimen) wordt nooit gelezen.
    assert 'advies["options"]' not in bron


def test_rapport_zonder_apparaatgegevens():
    rapport = lees(ADVIES).split("fun maakRapport(context: Context)", 1)[1].split("private val leveringStaten", 1)[0]
    for verboden in ("Build.MODEL", "Build.BRAND", "Build.MANUFACTURER", "Build.SOC", "packageName", "Build.DEVICE"):
        assert verboden not in rapport
