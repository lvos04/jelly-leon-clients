"""JLC-0010 (B03-011): een blijvend geweigerde download wordt ERROR en niet eindeloos opnieuw geprobeerd."""

import re

from clients_common import DEFAULT_REPO_ROOT

DL = DEFAULT_REPO_ROOT / "android/app/src/main/java/org/jellyfin/mobile/downloads"


def tekst(naam):
    return (DL / naam).read_text(encoding="utf-8")


def test_geweigerd_is_geen_ioexception():
    bron = tekst("FileDownloader.kt")
    assert re.search(r"class DownloadRefusedException\([^)]*\) : Exception\(", bron)
    assert "IOException(\"Unexpected response" in bron  # overige fouten blijven upstream


def test_alleen_401_403_404_zijn_blijvend():
    bron = tekst("FileDownloader.kt")
    assert re.search(r"code == 401 \|\| code == 403 \|\| code == 404", bron)
    assert bron.index("isBlijvendGeweigerd(response.code)") < bron.index("Unexpected response")


def test_wachtrij_zet_andere_fouten_op_error():
    bron = tekst("DownloadQueue.kt")
    # ongewijzigd upstream: IOException = QUEUED (opnieuw), overige Exception = ERROR
    assert bron.index("catch (e: IOException)") < bron.index("catch (e: Exception)")
    assert "DownloadStatus.ERROR" in bron
