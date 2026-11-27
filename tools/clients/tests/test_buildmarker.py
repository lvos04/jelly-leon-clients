"""B03-069: de twee NativeShells geven de bouwmarker door en behouden de upstream-identiteit."""

import json
import re
import subprocess
from pathlib import Path

import pytest
from clients_common import DEFAULT_REPO_ROOT, load_baseline_data, read_text_at

BRUG = "android/app/src/main/java/org/jellyfin/mobile/bridge/NativeInterface.kt"
SHELLS = ("android/app/src/main/assets/native/nativeshell.js", "desktop/native/nativeshell.js")


def upstream(pad: str) -> str:
    client, relatief = pad.split("/", 1)
    boom = load_baseline_data(DEFAULT_REPO_ROOT)["clients"][client]["upstream_tree"]
    tekst = read_text_at(DEFAULT_REPO_ROOT, boom, relatief)
    assert tekst is not None, f"{relatief} ontbreekt in de upstream-basis van {client}"
    return tekst


def test_android_brug_geeft_booleaanse_marker_en_upstream_appnaam():
    def apparaatgegevens(bron: str) -> str:
        return bron.split("fun getDeviceInformation()", 1)[1].split("} catch", 1)[0]

    eigen = apparaatgegevens((DEFAULT_REPO_ROOT / BRUG).read_text(encoding="utf-8"))
    assert re.search(r'^\s*put\("jellyLeonBuild",\s*true\)\s*$', eigen, re.MULTILINE)
    naamveld = r'^\s*put\("appName",\s*(.+)\)\s*$'
    officieel = re.findall(naamveld, apparaatgegevens(upstream(BRUG)), re.MULTILINE)
    assert officieel and re.findall(naamveld, eigen, re.MULTILINE) == officieel


@pytest.mark.parametrize("pad", SHELLS, ids=["android", "desktop"])
def test_nativeshell_marker_en_upstream_identiteit(pad):
    proef = Path(__file__).with_name("buildmarker.mjs")
    bronnen = {"upstream": upstream(pad), "fork": (DEFAULT_REPO_ROOT / pad).read_text(encoding="utf-8")}
    resultaat = subprocess.run(
        ["node", str(proef), pad.split("/")[0]], input=json.dumps(bronnen),
        capture_output=True, text=True, timeout=15, check=False,
    )
    assert resultaat.returncode == 0, resultaat.stderr
