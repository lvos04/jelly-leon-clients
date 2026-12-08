"""JLC-0008 (B03-077, BG-31): Android TV toont de skiptekst per segmenttype en vraagt standaard voor Recap."""

import re
import xml.etree.ElementTree as ET

from clients_common import DEFAULT_REPO_ROOT

TV = DEFAULT_REPO_ROOT / "androidtv/app/src/main"
APP = TV / "java/org/jellyfin/androidtv"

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
    nl = strings(TV / "res/values-nl/jellyleon_strings.xml")
    assert {k: nl[k] for k in NL} == NL
    assert set(strings(TV / "res/values/jellyleon_strings.xml")) >= set(NL)


def test_upstream_sleutel_blijft():
    assert "segment_action_skip" in strings(TV / "res/values/strings.xml")
    assert "segment_action_skip" in strings(TV / "res/values-nl/strings.xml")


def test_overlay_gebruikt_het_type_en_valt_terug_op_upstream():
    bron = tekst(APP / "ui/playback/overlay/SkipOverlayView.kt")
    assert "skipOverlayTekst(type," in bron
    assert "else -> R.string.segment_action_skip" in bron
    assert "askToSkip(mediaSegment.end, mediaSegment.type)" in tekst(APP / "ui/playback/PlaybackControllerHelper.kt")
    assert "skipOverlay.targetType = type" in tekst(APP / "ui/playback/CustomPlaybackOverlayFragmentHelper.kt")


def test_standaard_vragen_nooit_automatisch_overslaan():
    bron = tekst(APP / "preference/UserPreferences.kt")
    blok = bron.split("var mediaSegmentActions", 1)[1].split("toMediaSegmentActionsString()", 1)[0]
    acties = re.findall(r"MediaSegmentType\.(\w+) to MediaSegmentAction\.(\w+)", blok)
    assert sorted(acties) == [("INTRO", "ASK_TO_SKIP"), ("OUTRO", "ASK_TO_SKIP"), ("RECAP", "ASK_TO_SKIP")]
