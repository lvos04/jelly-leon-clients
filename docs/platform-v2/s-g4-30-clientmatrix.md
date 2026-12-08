# Clientmatrix golf 4 (S-G4-30): ondertitels, kwaliteit, apparaten en skipknoppen

Status: **Bezig**. Validatie: **Sim-getest** (deel emulators). Rijen: JLT-25, JLT-38, JLT-42, JLT-46, JLT-55; pakketten
B03-049, B03-058, B03-068, B03-077.

De emulator heeft geen echte decoder; Swiftfin, Safari en tvOS NIET GEVALIDEERD (Mac/Xcode); derden-clients, Chromecast, DLNA en echte apparaten NIET GEVALIDEERD (hardware).

## Bewijsbestanden (`docs/platform-v2/test-evidence/`)

| Bestand | Inhoud |
|---|---|
| `s-g4-30-android-fork-officieel.json` | `android`-matrix met `--bediend fork`: telefoon, tablet, tv tegen Jelly Leon; telefoon, tv tegen stock |
| `s-g4-30-android-officieel.json` | dezelfde matrix met `--bediend officieel` |
| `s-g4-30-tv-segmenten.json` | Android TV, fork en officieel, module Segments stock/aan/uit (skipknop) |
| `s-g4-30-probe-tv.json` | Android TV capabilityrapport en profieladvies (JLT-42, JLT-46) |
| `s-g4-30-hervatproef.json` | harde-eispoort: hervatten 3 keer op tv, Jelly Leon en stock |
| `s-g4-30-negatief-d.json` | negatieve proef (d): emulator die niet start |

Afwijking van de opdracht: de officiële run gebruikt **geen** `--aanvullen` op het fork-rapport. `aanvullen` schrijft
resultaten onder dezelfde sleutel (`jelly-leon/telefoon`) over, waardoor fork-resultaten onder `vervangen` zouden
verdwijnen. Daarom twee eigen rapporten. `--aanvullen` is wel gebruikt om één Android TV-cel van de fork te herhalen.

## Server en omgeving

Server: image `jelly-leon:s-g4-29` (12.4.0-jl.2, revisie `f4b2699d7f`, web `b980c7fec1`), id
`sha256:75663e40cb2a977a1f7b73c2db2bfb58f9f9b84416d0d02cc011edbff192a3b7`. Stock: `jellyfin/jellyfin:12.4` op digest
`sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771`. Emulatorimage
`jelly-leon-clients/emulator-runner:s-g3-32`. Elke cel een eigen wegwerpserver en eigen emulator; stack.lock en gradle.lock,
één emulator tegelijk. De Android-fork is voor deze stap opnieuw gebouwd (`assembleLibreRelease`, onder gradle.lock), de
Android TV-fork was volgens Gradle actueel (geen herbouw nodig).

## Pakketten (versie en sha256)

| Pakket | Versie | sha256 | Rol |
|---|---|---|---|
| Android fork, ongetekend (`org.jellyfin.mobile.jellyleon`) | 2.7.3-jl.1 | af7d592f29645c346e1b47717f2aa5a143334852120cbe9cda61ac20a79e168d | Jelly Leon-web-client |
| Android fork, met wegwerpsleutel, fork-run | 2.7.3-jl.1 | 3e92df76311996a9939fb77e764af2cb538cd00431aa310d2a00084b60df72cf | Jelly Leon-web-client |
| Android fork, met wegwerpsleutel, officiële run | 2.7.3-jl.1 | 70b24cbf624670e964606dff3fc3aa4802c9e23180df6d8fa7f0a07dcf747b31 | Jelly Leon-web-client |
| Android officieel (`org.jellyfin.mobile`) | 2.7.3 | f9f4b3ab46cc9434df811194c2d4351417f4db83a4c1a0facd0a662d69533f7f | stock-client |
| Android TV fork, ongetekend (`org.jellyfin.androidtv.jellyleon`) | 0.19.10-jl.1 | 5400fee7639ead4d433ba86acf5b2d170f6a4c7925c9e2be864c9f1ce4ba414f | stock-client (Jelly Leon-build, native) |
| Android TV fork, wegwerpsleutel, fork-run | 0.19.10-jl.1 | f08e82eac271a545896052bbb74610e0f19ae06537e0d6b46229778e5e99e17a | idem |
| Android TV fork, wegwerpsleutel, officiële run | 0.19.10-jl.1 | cf43aacc8ae3bd54e01946c5e888d7d2be26412b930df290ff07946db9604f36 | idem |
| Android TV fork, wegwerpsleutel, tv-segmenten | 0.19.10-jl.1 | 3a0844dae5fcaecf73879dc05c27b7007f953621883cfd647b9f64b37d67162b | idem |
| Android TV fork, release in de probeproef | 0.19.10-jl.1 | d6dfc5051319523a1faf4ecb752eca1aeb142d17a3b4ef01337120f0e55e1352 | idem |
| Android TV fork, debug (opt-out via run-as) | 0.0.0-dev.1 | 282cc419e79f8598f5b7ade1a0f8c809a7c8dc5fd1b511967879a15b4841bef1 | idem |
| Android fork, wegwerpsleutel, negatief (d) | 2.7.3-jl.1 | 0dc078d6ce833569b7e176c8fe98e4058f85e23a9c4d67a36150f8a97f3390e1 | Jelly Leon-web-client |
| Android TV fork, wegwerpsleutel, negatief (d) | 0.19.10-jl.1 | e6e4e076f627a31daffe39c4fc442cb3a0932754f10e5b312704691d11577132 | idem |
| Android TV officieel (`org.jellyfin.androidtv`) | 0.19.10 | 8510a517c99927076082917f41bf306dd7a2546c59d492dd11bde18d6e2e4628 | stock-client |

De sha256 van een ondertekende fork verschilt per run omdat de wegwerpsleutel per run nieuw is; de ongetekende sha256
is stabiel. De herhaalde Android TV-fork-cel (zie onder) is met een nieuwe wegwerpsleutel getekend; die sha256 staat niet
apart in het rapport (het rapport bewaart de pakketten van de eerste sessie). Desktop: zie onder.

## Uitkomsten per cel

Alle cellen: inloggen, bladeren, hervatten, hervatpunt bewaard, Direct Play, transcode, ondertitelvoorkeur en externe
ondertitel. De uitkomst is OK tenzij anders vermeld.

| Client / emulator | Server | fork | officieel |
|---|---|---|---|
| Android-telefoon | Jelly Leon | OK | OK |
| Android-tablet | Jelly Leon | OK | OK |
| Android TV | Jelly Leon | OK na herhaling (eerste poging Sim-mislukt: `hervatten`, zie onder) | OK |
| Android-telefoon | stock | OK | OK |
| Android TV | stock | OK | OK |
| Desktop 2.0.0 | n.v.t. | Geblokkeerd (desktop-build ontbreekt lokaal) | Geblokkeerd (desktop-build ontbreekt lokaal) |

De eerste poging op de tv-fork is Sim-mislukt (`hervatten`): de positie viel terug naar 0 s, de Jelly Leon-build speelde
~3 s vanaf het begin en sprong daarna naar het hervatpunt (meldingen 300, 0, 1, 2, 302,58 s). Het bewaarde hervatpunt bleef
310 s, er is dus geen verlies gemeten. Alleen deze eerste poging staat in het rapport onder `vervangen`; de herhaling (zelfde
pakket, zelfde image) staat in de resultaten (`vervangen_mislukt: jelly-leon/tv`) en was OK, net als de officiële tv-cel en de
stock-cellen. De oorzaak is niet vastgesteld; onderzoek staat op de vervolglijst (terugval naar het begin raakt de harde eis).

De informatieve stap `ondertitel_wisselen_op_afstand` is in alle telefoon- en tabletcellen mislukt (fork en officieel, Jelly
Leon en stock), gelijk aan stock; hij telt niet mee voor de uitkomst.

## Per onderwerp

### 1. Ondertitels (JLT-25)

- **Gemeten:** de ondertitelvoorkeur van de server (NL-spoor, index 2) en een extern NL-spoor (index 1) worden in alle
  telefoon-, tablet- en tv-cellen, fork en officieel, door de client gemeld. Afspeelmethode Direct Play in alle cellen.
- **NIET gemeten, en dat levert dit harnas/deze testserver niet:** het gemarkeerde spoor "Gesynchroniseerd". De testserver
  publiceert geen gesynchroniseerde kopie en `compat/scenario.py` kent geen scenario ervoor (een hoofdlettergevoelige zoekopdracht in
  `tools/` geeft 0 treffers; hoofdletterongevoelig staan er 3 in `upstream_sync.py`, niet relevant). Dus ook niet gemeten: afspeelmethode en omzetredenen met en zonder het spoor, en dat de kopie nooit de
  standaard is. Het serverdeel hiervan is de taak van S-G4-13 in `jelly-leon`. JLT-25 blijft daarom Bezig voor het
  clientdeel van het gemarkeerde spoor. Het spoor "Machinevertaling" bestaat pas in P5.

### 2. Kwaliteit (JLT-38)

Android TV (fork en officieel) en de officiële Android-app loggen in, bladeren en spelen af tegen de Jelly Leon-server
(OK in alle cellen). Er is geen kwaliteitslabel in de stock-clients gezocht in beeld; het harnas controleert dat niet
tekstueel, alleen dat inloggen en afspelen werken. Schermafdrukken staan naast de rapporten.

### 3. Apparaten (JLT-46, JLT-42)

- Android TV, `s-g4-30-probe-tv.json` (alle onderdelen OK): de Jelly Leon-build meldt zich met een rapport (E1 GET 200,
  E2 PUT 202) en wordt als `jelly_leon_app` herkend; tegen stock (404 op het rapport) valt de app terug op het
  upstreamprofiel en speelt af; de opt-out via run-as stuurt geen rapport (alleen E1 GET, geen E2 PUT); verruimend en beperkend advies werken; de officiële app
  0.19.10 stuurt niets naar E1/E2 en speelt af (Direct Play). Het profiel (sha256 `82046347…81e8e7`) is bij de Jelly
  Leon-build tegen stock en tegen Jelly Leon gelijk.
- **De stand-voor-stand-proef voor de officiële apps (plugin uit, aan, aan met opt-in voor een ander apparaat) is niet
  gemeten.** Het harnas heeft geen scenario waarin de plugin per stand wordt omgezet en de afspeelbeslissing van een
  officiële Android-telefoon of -tv wordt vergeleken. Wel gemeten: de officiële tv-app en officiële telefoon-app spelen
  Direct Play af tegen Jelly Leon en tegen stock (zelfde methode), en in `tv-segmenten` is het Segments-publieksantwoord met de
  module uit byte-gelijk aan stock (`module_uit_bytegelijk_aan_stock`); dat gaat over Segments, niet over de apparaat- of
  profielbeslissing en is dus geen bewijs voor de drie standen. Er is **geen** stock-client gevonden die
  met de plugin aan anders beslist dan met de plugin uit (de STOP-voorwaarde is niet bereikt), maar de volledige drie-standenproef
  ontbreekt. Het rolherkenningsdeel in de webclient is S-G4-21.

### 4. Skipknoppen (JLT-55)

- **Android TV** (`s-g4-30-tv-segmenten.json`, OK in alle zes cellen): met de module aan en één Intro-segment toont de
  fork "skip intro" (de emulatortaal is Engels) op 72,6 s tot 78,6 s, de officiële app toont "skip" (stock-gedrag);
  met de module uit en tegen stock is er geen overslaanknop; de speler loopt door voorbij het segment; geen automatisch overslaan.
- **Telefoon en tablet:** de testserver van de `android`-run levert geen segmenten (stap `skip_segmenten`: niet aanwezig,
  "de server levert geen mediasegmenten"). De knoptekst per type is daar niet in de emulator getoond; die is alleen
  bewaakt door unit-test en resource-controle (S-G4-28). Tablet is nu wel als emulator gedraaid (alle verplichte stappen
  OK), maar zonder skipknop-meting. Native speler en Recap-segment zijn niet gemeten.
- Alleen het segmenttype Intro is in de emulator gemeten; teksten voor Recap, Outro, Preview en Commercial niet.
- Desktop: Geblokkeerd (desktop-build ontbreekt lokaal).

## Harde-eispoort: hervatproef

`s-g4-30-hervatproef.json`: Android TV, fork, n = 3, op Jelly Leon en op stock. Resultaat: 3 van 3 op beide servers, geen
afwijkingen, geen OOM-kill, netwerkafscherming aangetoond; de afwijking van de eerste meldpositie ten opzichte van het
hervatpunt is -0,01 s in alle zes pogingen. De proef zet een hervatpunt van 300 s en controleert dat de speler daar
hervat. Eerlijke beperking: de proef draait met de fork-tv-app (niet met de officiële app) en vergelijkt hervatpunten; een aparte voor/na-vergelijking van de spoorkeuzes van de
testgebruiker zit er niet in (alleen de stappen ondertitelvoorkeur en externe ondertitel in de matrix). Alle runs gebruiken
een wegwerpserver met gezaaide testgegevens; er is niets tegen de echte NAS, Emby of een account gedaan.

## Negatieve controles

- (a) Tegen de stock-server: fork en officiële app tonen geen gemarkeerd spoor, geen label en geen eigen skiptekst; in
  `tv-segmenten` (stand stock) is het publieksantwoord leeg, er is geen knop. Het spoor "Gesynchroniseerd" bestaat in deze
  testserver niet, dus alleen het deel skipteksten en probe is gemeten.
- (b) Afspeelbeslissing van een niet-gekozen apparaat: niet als aparte proef gemeten (zie onderwerp 3).
- (c) Officiële native speler op een Recap-segment: **niet gemeten**; de testserver levert geen Recap-segment en het
  harnas bedient de webspeler, niet de native speler. Er is niets veranderd.
- (d) Emulator die niet start: `s-g4-30-negatief-d.json` bevat een leeg Sim-mislukt-rapport (geen resultaten, ander schema, geen oorzaakveld); het toont dus niet dat de emulator niet startte. Het telt niet als gehaald.

## Vervolglijst

- Oorzaak van de terugval naar 0 s in de eerste tv-fork-poging (hervatten) onderzoeken.
- Spoorkeuzes van de testgebruiker voor en na vergelijken (niet gemeten).
- Geheugenpiek in de probe ligt net boven de grens (zonder OOM-kill): ter info.

## NIET GEVALIDEERD

- Swiftfin, Safari, tvOS: NIET GEVALIDEERD (Mac/Xcode).
- Derden-clients, Chromecast, DLNA en echte telefoons, tablets en tv's: NIET GEVALIDEERD (hardware).
- Desktop: Geblokkeerd (desktop-build ontbreekt lokaal).
