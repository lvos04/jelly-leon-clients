# Clientmatrix aanbevelingen (S-G4-29, B03-037, JLT-14)

Status: **Bezig**. Validatie: **Sim-getest** (deel emulators). Bewijs: `s-g4-29-aanbevelingen.json` (matrix, drie standen,
proxytellingen), `s-g4-29-negatief-d.json` (negatieve proef d) en schermafdrukken in `s-g4-29-aanbevelingen/`.

Server: `jelly-leon` 12.4.0-jl.2, schone export van de gecommitte tips van `jelly-leon` (f4b2699d7f) en `jelly-leon-web`
(b980c7fec1), met S-G4-12, S-G4-20 en S-G4-45. Stock: `jellyfin/jellyfin:12.4` op digest (`STOCK_IMAGE` van de CI).
Elke client draait tegen een eigen wegwerpserver; een loggende proxy (`compat/proxy.py`) legt alleen methode, pad zonder
query en status vast.

## Matrix

| Client | Versie | sha256 van het pakket | Rol | Uitkomst |
|---|---|---|---|---|
| android 2.7.3-jl.1 (fork, org.jellyfin.mobile.jellyleon) op tablet-emulator, server jelly-leon | 2.7.3-jl.1 | c0c5b32291829b8cf44a19f68c59ee46c9f1658bd70b4e0bd5db622161bb43a8 | Jelly Leon-web-client | Sim-mislukt |
| android 2.7.3 (officieel, org.jellyfin.mobile) op tablet-emulator, server jelly-leon | 2.7.3 | f9f4b3ab46cc9434df811194c2d4351417f4db83a4c1a0facd0a662d69533f7f | Jelly Leon-web-client | Sim-mislukt |
| android 2.7.3-jl.1 (fork, org.jellyfin.mobile.jellyleon) op telefoon-emulator, server jelly-leon | 2.7.3-jl.1 | a55afc5f2f8a4bfdf1d2c86a4a514aa5e527f1abb632e5e1624272a16d67276e | Jelly Leon-web-client | Sim-mislukt |
| android 2.7.3 (officieel, org.jellyfin.mobile) op telefoon-emulator, server jelly-leon | 2.7.3 | f9f4b3ab46cc9434df811194c2d4351417f4db83a4c1a0facd0a662d69533f7f | Jelly Leon-web-client | Sim-mislukt |
| androidtv 0.19.10-jl.1 (fork, org.jellyfin.androidtv.jellyleon) op tv-emulator, server jelly-leon | 0.19.10-jl.1 | 1e803ee5b2a82045b89ed53f1b257e72125e593cfbac3e5b3663144387ef2926 | stock-client (Jelly Leon-build, native) | Sim-geslaagd |
| androidtv 0.19.10 (officieel, org.jellyfin.androidtv) op tv-emulator, server jelly-leon | 0.19.10 | 8510a517c99927076082917f41bf306dd7a2546c59d492dd11bde18d6e2e4628 | stock-client | Sim-geslaagd |
| androidtv 0.19.10-jl.1 (fork, org.jellyfin.androidtv.jellyleon) op tv-emulator, server stock | 0.19.10-jl.1 | 1e803ee5b2a82045b89ed53f1b257e72125e593cfbac3e5b3663144387ef2926 | stock-client (Jelly Leon-build, native) | Sim-geslaagd |
| androidtv 0.19.10 (officieel, org.jellyfin.androidtv) op tv-emulator, server stock | 0.19.10 | 8510a517c99927076082917f41bf306dd7a2546c59d492dd11bde18d6e2e4628 | stock-client | Sim-geslaagd |
| desktop 2.0.0 (Xvfb + CDP) | 2.0.0 | — | Jelly Leon-web-client | Geblokkeerd (zie reden onder 'Desktop') |
| Swiftfin 1.6.1 (iOS/tvOS) | — | — | stock-client | NIET GEVALIDEERD (Mac/Xcode) |
| Kodi/JellyCon, Findroid, Infuse, Streamyfin, Chromecast, DLNA (derden-clients) | — | — | stock-client | NIET GEVALIDEERD (hardware) |
| echte tv's, telefoons en tablets | — | — | — | NIET GEVALIDEERD (hardware) |

Per Jelly Leon-client drie standen: plugin aan zonder volgorde, aan met volgorde `Jelly Leon`, plugin uit. Stock is twee keer
gemeten. Afspelen (Direct Play van de testfilm) is één keer per client gemeten, in de laatste stand.

## Uitkomst per client

| Client | zonder volgorde | met volgorde | plugin uit | stock (2×) | afspelen |
|---|---|---|---|---|---|
| Android-telefoon, officiële app | mislukt | mislukt | geslaagd (geen rij, 404) | niet gemeten (niet gevraagd) | geslaagd |
| Android-telefoon, Jelly Leon-app | mislukt | mislukt | geslaagd | niet gemeten | geslaagd |
| Android-tablet, officiële app | mislukt | mislukt | geslaagd | niet gemeten | geslaagd |
| Android-tablet, Jelly Leon-app | mislukt | mislukt | geslaagd | niet gemeten | geslaagd |
| Android TV, officiële app | geslaagd (gelijk aan stock: leeg) | geslaagd (4 titels in de UI-dump) | geslaagd (gelijk aan stock) | geslaagd, spreiding nul | geslaagd |
| Android TV, Jelly Leon-build | idem | idem | idem | idem | geslaagd |

- **Android TV:** de proxy ziet `GET /Items/{id}/Similar` met 200 en de UI-dump (`uiautomator dump`) bevat bij volgorde gezet de
  vier andere films onder "More like this"; zonder volgorde en met de plugin uit is de verzameling leeg, gelijk aan stock (negatief a).
  Op stock zijn inloggen, startscherm, detailpagina en afspelen gewoon gelukt (negatief b). Geen eigen rij op de tv (BG-15).
- **Telefoon en tablet, bevinding (blokkerend voor deze rijen):** de thuisroute geeft 200 en de proxy ziet
  `/media/v1/recommendations/home`, maar de rij "Aanbevolen voor jou" toont "Er is niets nieuws binnen je profielinstellingen."
  en geen kaarten; dus ook geen knop "Aanbevelingen aanpassen". Vermoedelijke oorzaak (uit de metingen afgeleid, in
  `jelly-leon-web` niet aangepast): de thuisroute levert `item_id` met streepjes, `loadItems` in
  `src/jelly-leon/recommendations/api.ts` indexeert op `item.Id` zonder streepjes, waardoor geen kaart aan een aanbeveling
  gekoppeld wordt; de unit-tests gebruiken overal dezelfde schrijfwijze en zien dit niet. Met de plugin uit is er geen rij,
  zoals bedoeld. Herstel hoort bij `jelly-leon-web` (S-G4-20) en is hier niet gedaan.
- **Desktop 2.0.0:** **Geblokkeerd.** De desktopproef met CDP bestaat (`compat/desktop.py`, p4-s-g3-32), maar een scenario voor
  de aanbevelingenrij is in deze stap niet gebouwd of gemeten, en dezelfde webclient-rij heeft de hierboven beschreven fout.
  Rij en "Waarom aanbevolen?" zijn dus niet aangetoond.
- Geheugen: telefoon 4 GiB (bij een OOM-kill één herhaling met 5 GiB, beide in het bewijs), tablet 5,5 GiB (besluit regisseur
  2026-11-29).

## Negatieve proeven

- (a) plugin uit of geen volgorde: Android TV "Meer zoals dit" gelijk aan stock als verzameling; uitkomst positief (`gelijk_aan_stock/tv/*`).
- (b) stock-server: geen rij; inloggen, startscherm, detailpagina en afspelen werken (stock_1, stock_2, afspelen); uitkomst positief op tv.
- (c) proxylog zonder token: unit-test `test_log_bevat_geen_token_en_geen_api_key` (testtoken in header, body en `api_key=`: 0
  treffers in het log). In de emulatorruns is het ruwe log niet bewaard, alleen tellingen per methode, pad en status.
- (d) emulator die niet start: `s-g4-29-negatief-d.json` en unit-test geven `Sim-mislukt`.

## NIET GEVALIDEERD

- Swiftfin 1.6.1: NIET GEVALIDEERD (Mac/Xcode).
- Derden-clients (Kodi/JellyCon, Findroid, Infuse, Streamyfin, Chromecast, DLNA): NIET GEVALIDEERD (hardware).
- Echte tv's, telefoons en tablets: NIET GEVALIDEERD (hardware).
- De webrijen (drie browsers, UA-simulatie, stock-web) komen uit S-G4-39.
