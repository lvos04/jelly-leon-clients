"""JLC-0009 (B03-077, BG-31): Android-speler toont de skiptekst per segmenttype en vraagt standaard voor Recap."""

import re
import xml.etree.ElementTree as ET

from clients_common import DEFAULT_REPO_ROOT

APP = DEFAULT_REPO_ROOT / "android/app/src/main"
JAVA = APP / "java/org/jellyfin/mobile"

NL = {
    "jellyleon_skip_intro": "Sla intro over",
    "jellyleon_skip_recap": "Sla samenvatting over",
    "jellyleon_skip_outro": "Sla aftiteling over",
    "jellyleon_skip_preview": "Sla vooruitblik over",
    "jellyleon_skip_commercial": "Sla reclame over",
}


def tekst(pad):
    return pad.read_text(encoding="utf-8")


def strings(pad):
    return {e.get("name"): e.text for e in ET.parse(pad).getroot().iter("string")}


def test_nederlandse_teksten_exact():
    nl = strings(APP / "res/values-nl/jellyleon_strings.xml")
    assert {k: nl[k] for k in NL} == NL
    assert set(strings(APP / "res/values/jellyleon_strings.xml")) >= set(NL)


def test_upstream_sleutel_blijft():
    assert strings(APP / "res/values/strings.xml")["skip_media_segment"] == "Skip"
    assert "@string/skip_media_segment" in tekst(APP / "res/layout/fragment_player.xml")


def test_knop_gebruikt_het_type_en_valt_terug_op_upstream():
    bron = tekst(JAVA / "player/ui/playermenuhelper/SkipMediaSegmentButton.kt")
    assert re.search(r"skipMediaSegmentTekst\(\s*mediaSegmentDto\.type,", bron)
    assert "else -> R.string.skip_media_segment" in bron
    # Configuration.locales vereist API 24, minSdk is 21
    assert "configuration.locales" not in bron
    assert "ConfigurationCompat.getLocales(" in bron


def test_standaard_vragen_nooit_automatisch_overslaan():
    bron = tekst(JAVA / "app/AppPreferences.kt")
    blok = bron.split("val DEFAULT_MEDIA_SEGMENT_ACTIONS", 1)[1].split(")\n", 1)[0]
    acties = re.findall(r"MediaSegmentType\.(\w+) to MediaSegmentAction\.(\w+)", blok)
    assert sorted(acties) == [("INTRO", "ASK_TO_SKIP"), ("OUTRO", "ASK_TO_SKIP"), ("RECAP", "ASK_TO_SKIP")]
    assert "DEFAULT_MEDIA_SEGMENT_ACTIONS.toMediaSegmentActionsString()" in bron


def test_junit_platform_voor_de_kotest_tests():
    assert "useJUnitPlatform()" in tekst(APP.parent.parent / "build.gradle.kts")
