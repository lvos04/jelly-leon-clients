# F5-S2 (g) — rolherkenning op de Android-telefoon

**28 november 2026 · Unit-getest. Telefoonemulator toen NIET GEDRAAID (geen KVM); later wel gedraaid, zie de aanvulling van 30 november 2026 hieronder.**
De officiële Android-app en de fork melden dezelfde clientnaam. Bij de bronproef gaf alleen de fork de booleaanse
bouwmarker door. Daarmee kan de serverweb de onderzochte webweergaven onderscheiden. Voor de server zelf en voor
ongemarkeerde builds met dezelfde versie blijft de herkomst onzeker. [Herkenningsvoorstel in ADR-0011](../../adr/ADR-0011-clientcompatibiliteit-12x.md#voorstel-f5-s2-g--rolherkenning-op-de-android-telefoon)

| Waarneming | Officiële Android-app | Fork met JLC-0005 | Herkomst |
|---|---|---|---|
| `Client` en `ApplicationVersion` | `Jellyfin for Android`, `2.7.3` | `Jellyfin for Android`, `2.7.3-jl.1` | Opnieuw uitgelezen uit het telefoonbewijs van 10 november, op Jelly Leon én stock. [Officieel](p4-0-jc3-android-officieel.json) · [Fork](p4-0-jc3-android-emulator.json) |
| `NativeShell.jellyLeonBuild` | Eigenschap ontbreekt | Booleaanse waarde `true` | JavaScript uit de gepinde officiële release-APK en uit de forkbron, met lokale testgegevens voor de Android-brug |
| `AppHost.getDeviceProfile` | Eén aanroep van de profielbouwer, hetzelfde proefobject terug | Eén aanroep van de profielbouwer, hetzelfde proefobject terug | Dezelfde bronproef |
| `DeviceProfile` in de sessie en bij afspelen | Open | Open | Nul emulatorpogingen gestart |

De negatieve unittest geeft beide apps zelfs dezelfde naam, versie en afspeelprofielen. De gemarkeerde fork krijgt
de rol `Jelly Leon-app`. De verwachting ‘officiële app’ faalt voor die invoer. Een ontbrekende webmeting, een
ongeldige marker en een ongemarkeerde forkversie geven `onbekend`. De aparte ExoPlayer-sessie telt voor JLT-63
als `stock-native` zodra de server het native profiel én de afspeelsessie voor het proefitem ziet.

## Metingen herhalen

De bronproef gebruikt de APK die `compat/apk.py` op SHA-256 vastzet. Zet `APK` op het lokale pad van die release.
De Android-brug levert synthetische gegevens aan de twee NativeShell-scripts.

```bash
PYTHONPATH=tools/clients python3 -B - "$APK" <<'PY'
import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile
from compat.apk import OFFICIEEL, sha256

apk = Path(sys.argv[1])
assert sha256(apk) == OFFICIEEL["android"]["sha256"]
with ZipFile(apk) as release:
    officieel = release.read("assets/native/nativeshell.js").decode()
fork = Path("android/app/src/main/assets/native/nativeshell.js").read_text()
subprocess.run(["node", "tools/clients/tests/buildmarker.mjs", "android"],
               input=json.dumps({"upstream": officieel, "fork": fork}), text=True, check=True)
print("Officiële APK geverifieerd. NativeShell van officiële app en fork onderscheiden.")
PY
```

Gebruik voor de emulator de lokale compat-opstelling uit ADR-0011 met release-APK's, testcorpus, gedeelde sloten
en een lokale testserverimage in `JL_IMAGE`. De rolproef bedient per run één app op de telefoon. Stock 12.4 op de
vastgezette digest is de controle. De twee opdrachten schrijven elk een eigen bewijsbestand.

```bash
python3 tools/clients/client_compat.py android --image "$JL_IMAGE" --rolproef --bediend officieel
python3 tools/clients/client_compat.py android --image "$JL_IMAGE" --rolproef --bediend fork
```

Lees per server `resultaten.<server>.telefoon.stappen.rolherkenning`. De webpagina van de wegwerpserver leest de
NativeShell uit de bediende app. Het harnas leest de meetregel uit dat app-proces, de bestuurbare sessie uit
`GET /Sessions` en de profielnamen uit `PlaybackInfo` tijdens de start van het Direct Play-proefitem.
Het harnas zet het logniveau van de afspeelcontroller vóór de start in de eigen `logging.json` van de wegwerpserver.
Het meldt afzonderlijk of een niet-bestuurbare sessie van dezelfde appversie dat item afspeelt. De verwachte rol komt van de
bediende APK. Een ontbrekende meting maakt de proef onvolledig.

| Controle op 28 november | Exitcode | Slotregel |
|---|---:|---|
| APK-bronproef hierboven | 0 | `Officiële APK geverifieerd. NativeShell van officiële app en fork onderscheiden.` |
| `python -m pytest -q tools/clients/tests/test_compat_rolproef.py tools/clients/tests/test_buildmarker.py` | 0 | `20 passed in 0.24s` |
| `make test` met de contractbron beschikbaar | 0 | `573 passed in 69.44s (0:01:09)` |
| Beide emulatorcommando’s hierboven | 2 per opdracht | `geen /dev/kvm: de emulator heeft KVM nodig` |

**NIET GEVALIDEERD (hardware): echte telefoons.** De live koppeling tussen NativeShell, serversessie en het
geposte afspeelprofiel wacht op de telefoonemulator. Gate golf 1 en de review van S-P40-70 staan nog open.

## Aanvulling 30 november 2026

De review van S-G2-38 draaide de telefoonemulator wel (KVM): officiële app en fork, elk op Jelly Leon en op stock 12.4, geven de verwachte webrol en de native rol `stock-native`; de sessie meldt geen `DeviceProfile`. Sim-getest. Echte telefoons: NIET GEVALIDEERD (hardware). De tabelrij `DeviceProfile` hierboven beschrijft de stand van 28 november. Besluit: ADR-0011.
