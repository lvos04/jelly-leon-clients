# Clientmatrix machinevertaling (S-P5-130): JLT-25 en B03-049

Status: **Bezig**. Validatie: **Sim-getest**, uitkomst van deze matrix `Sim-geslaagd` (deel emulators en desktop). Rijen:
JLT-25 (ondertitels), pakket B03-049 (clientmatrix).

**MOCK, GEEN ECHTE MOTOR.** De machinevertaling komt van de nagebootste mt-app uit S-P5-115 (vast woordenboek).
NIET GEVALIDEERD: echte telefoons, tablets, televisies, Swiftfin (Mac/Xcode), Kodi, echte mt-motor en echte NAS.

## Bewijs

- `s-p5-130-clientmatrix-machinevertaling.json`: alle metingen, per client de referentierun en de
  machinevertalingsrun, het oordeel per stap, geheugen en netwerkafscherming, en onder `vervangen` elke eerdere
  uitkomst van een herhaalde cel.
- `s-p5-130-clientmatrix-machinevertaling/`: 35 schermafdrukken (5 per client). Ze tonen dat er afgespeeld wordt; op
  het moment van de opname staat niet altijd een ondertitelregel in beeld. Het oordeel steunt op wat de server van de
  sessie ziet (ondertitelspoor, afspeelmethode, omzetredenen), niet op de tekst in beeld of in een menu.

## Server en opzet

- Server: image `jelly-leon:poort` (12.4.0-jl.2, revisie `787dde77dc`, web `6bca2f7ab4`), id
  `sha256:6bf0393ff9203a05a1537f5e0fa7b9782138f6fa43d094773bc38d2d49932dfc`. Deze image is niet verwijderd.
- Opzet: `b03h/machinevertaling.py` uit jelly-leon @ 1b64cff5f5 (S-P5-115, sha256
  `ad26c2c12872f0e549660ecb0fb2cbd86ffeb4a3ae4f2cad5192ebf6d0f09ea9`). Die levert het corpus, de nagebootste mt-app en
  `publiceer` (vertalen, goedkeuren, publiceren via de plugin-API). Corpus `hero`: EN plus menselijk NL; `zonder`: alleen
  EN; alleen-lezen gekoppeld op `/media/movies`. Alle modules staan aan, zoals S-P5-115.
- Kijker: `SubtitleMode=Always`, `SubtitleLanguagePreference=nld`, `RememberSubtitleSelections=false`.
- Per client twee verse servers met dezelfde image:
  - een **referentie** zonder publicatie (`hero` en `zonder` afspelen zonder spoorkeuze);
  - een **machinevertalingsrun** die eerst publiceert en daarna `hero` en `zonder` afspeelt zonder spoorkeuze, plus `hero`
    met de machinevertaling gekozen.

  Eén server voor beide kan niet. Na afspelen gaat een publicatie die een onthouden spoorindex zou verschuiven terecht
  naar `wacht_op_beheerder` (SelectionGuard). In een eerste proef met één server verscheen het spoor daardoor niet.
- Sporen na publicatie: `hero` 0 EN, 1 menselijk NL, 2 machinevertaling (`Machinevertaling - Dutch - SUBRIP - External`);
  `zonder` 0 EN, 1 machinevertaling.
- Emulatorimage `jelly-leon-clients/emulator-runner:s-g3-32`. Elke run heeft een eigen wegwerpserver en een eigen
  emulator, onder stack.lock en gradle.lock (één emulator tegelijk). Tablet heeft een grens van 5,5 GiB, telefoon en tv
  4 GiB. Er was geen OOM-kill en de netwerkafscherming is in elke run geslaagd.
- Desktop: build `jellyfin-desktop` 2.0.0 uit de forkbron (binary sha256
  `2bb2a91e74f95c024c1139d6d68e6e7f3cca995acb0457e3539a11e164a3f0fe`, dezelfde als in de spike), onder Xvfb.
- Commando (vanuit de werkmap, via `.lokaal/stackslot nice -n 10`): `client_compat.py machinevertaling --image
  jelly-leon:poort --bediend fork|officieel --soorten telefoon,tablet,tv [--aanvullen]` en `--soorten desktop --build
  <bouwmap> --aanvullen`.

## Pakketten

| Client | sha256 | Rol |
|---|---|---|
| Android fork 2.7.3-jl.1 (`org.jellyfin.mobile.jellyleon`, met wegwerpsleutel) | 984f8e44b45542af4e7641a308f5fa4b5776f80e5a5b81fe87d92392148a9aa5 | Jelly Leon-web-client |
| Android officieel 2.7.3 (`org.jellyfin.mobile`) | f9f4b3ab46cc9434df811194c2d4351417f4db83a4c1a0facd0a662d69533f7f | Jelly Leon-web-client |
| Android TV fork 0.19.10-jl.1 (`org.jellyfin.androidtv.jellyleon`) | f75e015be7757ba9b08dbf66d1def2d236bf326f31f6a84ce537c55bd3c2ef4e | stock-client (Jelly Leon-build, native) |
| Android TV officieel 0.19.10 (`org.jellyfin.androidtv`) | 8510a517c99927076082917f41bf306dd7a2546c59d492dd11bde18d6e2e4628 | stock-client |
| Desktop 2.0.0 (forkbron `desktop/`) | 2bb2a91e74f95c024c1139d6d68e6e7f3cca995acb0457e3539a11e164a3f0fe (binary) | Jelly Leon-web-client |

## Matrix

| Soort | App | Client | Spoor te kiezen | Naam 'Machinevertaling' | Standaard hero (zonder → met) | Standaard zonder NL (zonder → met) | Methode [redenen] hero zonder / met / gekozen | Methode gelijk | Offline download | Validatie |
|---|---|---|---|---|---|---|---|---|---|---|
| telefoon | fork | android 2.7.3-jl.1 (fork, org.jellyfin.mobile.jellyleon) | geslaagd | geslaagd | menselijk_nl → menselijk_nl | geen → machine | DirectPlay [geen] / DirectPlay [geen] / DirectPlay [geen] | geslaagd | niet_aanwezig | Sim-geslaagd |
| telefoon | officieel | android 2.7.3 (officieel, org.jellyfin.mobile) | geslaagd | geslaagd | menselijk_nl → menselijk_nl | geen → machine | DirectPlay [geen] / DirectPlay [geen] / DirectPlay [geen] | geslaagd | niet_aanwezig | Sim-geslaagd |
| tablet | fork | android 2.7.3-jl.1 (fork, org.jellyfin.mobile.jellyleon) | geslaagd | geslaagd | menselijk_nl → menselijk_nl | geen → machine | DirectPlay [geen] / DirectPlay [geen] / DirectPlay [geen] | geslaagd | niet_aanwezig | Sim-geslaagd |
| tablet | officieel | android 2.7.3 (officieel, org.jellyfin.mobile) | geslaagd | geslaagd | menselijk_nl → menselijk_nl | geen → machine | DirectPlay [geen] / DirectPlay [geen] / DirectPlay [geen] | geslaagd | niet_aanwezig | Sim-geslaagd |
| tv | fork | androidtv 0.19.10-jl.1 (fork, org.jellyfin.androidtv.jellyleon) | geslaagd | geslaagd | menselijk_nl → menselijk_nl | geen → machine | DirectPlay [geen] / DirectPlay [geen] / DirectPlay [geen] | geslaagd | niet_aanwezig | Sim-geslaagd |
| tv | officieel | androidtv 0.19.10 (officieel, org.jellyfin.androidtv) | geslaagd | geslaagd | menselijk_nl → menselijk_nl | geen → machine | DirectPlay [geen] / DirectPlay [geen] / DirectPlay [geen] | geslaagd | niet_aanwezig | Sim-geslaagd |
| desktop | desktop | jellyfin-desktop 2.0.0 (forkbron desktop/) | geslaagd | geslaagd | menselijk_nl → menselijk_nl | geen → machine | DirectPlay [geen] / DirectPlay [geen] / DirectPlay [geen] | geslaagd | niet_aanwezig | Sim-geslaagd |

Ruwe validatieregels:

- `telefoon/fork`: validatie Sim-geslaagd; mislukte stappen []; referentie Sim-geslaagd []
- `telefoon/officieel`: validatie Sim-geslaagd; mislukte stappen []; referentie Sim-geslaagd []
- `tablet/fork`: validatie Sim-geslaagd; mislukte stappen []; referentie Sim-geslaagd []
- `tablet/officieel`: validatie Sim-geslaagd; mislukte stappen []; referentie Sim-geslaagd []
- `tv/fork`: validatie Sim-geslaagd; mislukte stappen []; referentie Sim-geslaagd []
- `tv/officieel`: validatie Sim-geslaagd; mislukte stappen []; referentie Sim-geslaagd []
- `desktop/desktop`: validatie Sim-geslaagd; mislukte stappen []; referentie Sim-geslaagd []

Totaal: `validatie` Sim-geslaagd


Wat de kolommen betekenen:

- **Spoor te kiezen**: de client meldt de gekozen machinevertaling aan de server.
- **Naam**: de DisplayTitle bevat "Machinevertaling".
- **Standaard hero**: menselijk NL blijft de standaard, zonder en met het spoor. Machinevertaling als standaard naast
  menselijk NL zou mislukt zijn.
- **Standaard zonder NL**: alleen ter informatie. Zonder menselijk NL kiest de server met voorkeur `nld` de
  machinevertaling; zonder het spoor geen ondertitel.
- **Methode gelijk**: afspeelmethode en omzetredenen zijn gelijk zonder spoor, met spoor en met de machinevertaling
  gekozen, en elke keer is er afgespeeld.

Offline downloaden is `niet_aanwezig`:

- de Android-app downloadt alleen het bronbestand en de hoofdafbeelding (`DownloadFileType` ITEM en IMAGE_PRIMARY), geen
  externe ondertitels;
- Android TV en desktop hebben geen downloadbeheer.

Een gesynchroniseerde kopie is `niet_aanwezig`, omdat de opzet van S-P5-115 die niet publiceert.

## Herhaalde cellen (onder `vervangen`)

- **tv/officieel 1 en 2: `Sim-mislukt`.**
  - Fout in run 1: de positie van `hero` liep niet genoeg op, in de referentie (`afspelen_zonder_spoor`).
  - Fout in run 2: hetzelfde, in de machinevertalingsrun (`methode_gelijk`: niet elke keer afgespeeld).
  - Methode en ondertitelspoor waren wel gelijk: DirectPlay, geen omzetredenen.
  - Oorzaak: de officiële tv-app meldt zich onder geheugendruk (piek gelijk aan de grens van 4 GiB) laat, en het
    observatievenster was 30 s.
  - Herstel: het venster is nu 45 s, gelijk aan de Direct Play-scenario's van `android.py`. Daarna is de cel
    `Sim-geslaagd`.
- **Alle andere Android-cellen**: eerst gedraaid met de eerste harnasversie, allemaal `Sim-geslaagd`. Die versie had een
  venster van 30 s, geen afspeelreden in het bewijs, en de schermafdrukken vielen weg door een ontbrekend voorvoegsel.
  Ze zijn opnieuw gedraaid met de definitieve versie, zodat elke cel dezelfde harnasversie heeft.

## NIET GEVALIDEERD

- echte telefoons, tablets en televisies (hardware);
- Swiftfin (Mac/Xcode);
- Kodi;
- echte mt-motor (hier MOCK, GEEN ECHTE MOTOR);
- echte NAS.

De emulator heeft geen echte decoder.
