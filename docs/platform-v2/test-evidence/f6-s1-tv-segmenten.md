# Hoofdstuksegmenten en hervatten op Android TV

**S-G2-46 · B03-071 / JLT-63 · 28 november 2026 · Sim-getest, status Bezig.** De emulatorproef met KVM gaf
`Sim-geslaagd` in alle zes cellen (A-HERSTEL). Server: een lokale image `jelly-leon:lokaal-efed1748a`, gebouwd met
de productie-Dockerfile op jelly-leon `efed1748a`. Stock: `jellyfin/jellyfin:12.4` op de gepinde digest. De image
op de huidige jelly-leon-kop bouwt hier lokaal niet: de SBOM-stap van syft stopt met `unable to find user 0`.
**NIET GEVALIDEERD (hardware): echte tv's.** G2-10 blijft open tot de review.

| Client | Stock 12.4 | Jelly Leon, module aan | Jelly Leon, na uitschakelen |
|---|---|---|---|
| Android TV, fork-app | Sim-getest | Sim-getest | Sim-getest |
| Android TV, officiële app | Sim-getest | Sim-getest | Sim-getest |

In alle cellen: HTTP 200 op de eigen `GET /MediaSegments/{itemId}` van de app, DirectPlay, hervatten op 60 s,
ononderbroken tot voorbij 94 s, hervatpunt en favoriet bewaard. De overslaanknop verscheen alleen met de module
aan. Na uitschakelen was het antwoord bytegelijk aan stock. De geheugenpiek van de emulator lag op de grens van
4 GiB. Er was geen OOM-kill.

Twee harnasfouten zijn hersteld. `includeSegmentTypes` gaat nu als herhaalde parameter mee, want één kommastring gaf
HTTP 400 op stock en op Jelly Leon. De wegwerpserver van deze proef draait nu als UID 568 met mapmodus 0755,
los van de umask. Als andere gebruiker gaf de module 503 `geheim_niet_beschikbaar`, omdat de geheimenopslag alleen
voor 568 opengaat.

Het serverbewijs van S-G2-40 bevat de controles op publicatie en intrekking. Een browsermeting met stock
jellyfin-web ontbreekt daarin. Voor S-G2-50 blijft het webdeel van B03-071 open. [Serverbewijs op efed1748a](https://git.medialeon.nl/leon/jelly-leon/src/commit/efed1748a0e21f9aea8b4c7110e9612b7e681405/docs/platform-v2/test-evidence/b03-071-jlt56.json)

## Wat het harnas meet

Elke cel gebruikt dezelfde synthetische film van 360 seconden op een alleen-lezen bibliotheekmount, een verse
wegwerpserver en één tv-app. De proefkijker heeft een favoriet en een hervatpunt op 60 seconden. De module moet
het hoofdstuk `Intro` van 72 tot 92 seconden eerst in schaduwmodus herkennen en daarna via haar publicatieroute
vrijgeven. Ook voor de uit-proef moet de kijker dit segment hebben kunnen lezen vóór de module wordt uitgezet.
Het harnas vergelijkt de gevulde kijkgegevens vóór en na deze handelingen.

De app hervat via haar eigen knop. Het harnas telt de voltooide `GET /MediaSegments/{itemId}` van de emulator op
het eigen testnetwerk en vereist HTTP 200. Een tweede verzoek met dezelfde kijkrechten controleert type, item en
grenzen. Rond het intro leest het harnas verse schermen van het bediende pakket. De overslaanknop moet op de
actieve publicatie verschijnen en bij deze film op stock en na uitschakelen wegblijven. De schermmetingen moeten
het venster van acht seconden bestrijken. Een gat van meer dan vijf afspeelseconden laat de controle falen.

De vergelijking per app vereist dezelfde afspeelmethode in alle drie de standen. De sessie moet op 60 seconden
hervatten en het hele intro zonder sprong of methodewissel doorspelen tot minstens 94 seconden. Na stoppen moet
de opgeslagen positie overeenkomen met de laatst gemelde afspeelpositie. Het
volledige antwoord op de segmentroute moet na uitschakelen bytegelijk zijn aan stock. De tv-emulator draait
binnen 4 GiB. Na een OOM-kill vervallen de resterende pogingen.

## Lokale controles

| Commando | Exitcode | Slotregel |
|---|---:|---|
| `python -m pytest -q tools/clients/tests/test_compat_hoofdstukfilm.py tools/clients/tests/test_compat_segmentproef.py` | 0 | `31 passed in 0.86s` |
| `make test` met de lokale contractbron | 0 | `604 passed in 73.09s (0:01:13)` |
| `python3 tools/clients/client_compat.py tv-segmenten --image jelly-leon:lokaal-efed1748a` (bouw, zonder KVM) | 2 | `NIET GEDRAAID: /dev/kvm ontbreekt.` |
| `stackslot nice -n 10 python3 tools/clients/client_compat.py tv-segmenten --image jelly-leon:lokaal-efed1748a` (herstel, KVM) | 0 | `Sim-geslaagd` |

`ffprobe` las de drie hoofdstukken uit de aangemaakte MP4. De unittests verwierpen onder meer HTTP 403, een
ontbrekend appverzoek, verkeerde segmentgrenzen, onvolledige schermdekking, een achtergebleven overslaanknop,
een sprong na het verdwijnen van de knop en een afwijkend stockantwoord.

## Herhalen met de productie-image

Gebruik de lokale Jelly Leon-image met Segments, de gepinde stockimage, de Android TV-releasebuild uit deze repo,
de emulator-runner met het tv-systeemimage en KVM. Zet `JL_IMAGE` op de lokale productietag, `KETENMAP` op de
eigen ketenmap en `WERKMAP` op de ontwikkelwerkmap. Voer vanuit de clientrepo uit.

```bash
export JLC_WERK="$KETENMAP/segmentproef" JLC_SLOTMAP="$WERKMAP/.lokaal"
export TMPDIR="$JLC_WERK/tmp" ANDROID_USER_HOME="$JLC_WERK/android"
mkdir -p "$TMPDIR" "$ANDROID_USER_HOME"
"$JLC_SLOTMAP/stackslot" nice -n 10 make compat-tv-segmenten JL_IMAGE="$JL_IMAGE"
```

Het verslag komt in `docs/platform-v2/test-evidence/f6-s1-tv-segmenten.json` met de image-ID’s,
APK- en filmhashes en de uitkomst per cel. S-G2-50 neemt dit clientbewijs over bij B03-071 in `jelly-leon`.
**NIET GEVALIDEERD (hardware): echte tv's.**
