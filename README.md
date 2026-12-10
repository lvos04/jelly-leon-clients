# Jelly Leon clients

Apparaat-apps voor het universele mediaplatform van **TrueNAS Home Platform V2** (bouwplan B03): forks van de officiële
Jellyfin-clients, bijgehouden met upstream en later met de zichtbare naam **"Jelly Leon"**. De technische identiteit en
het protocol blijven "Jellyfin", zodat alles blijft werken met de server [`jelly-leon`](https://git.medialeon.nl/leon/jelly-leon)
(Jellyfin 12.4 sinds P4-0) en met gewone Jellyfin-servers.

> **Stand P4-0 (2026-11-10, JC3):** de fork-apps zijn tegen de Jelly Leon 12.x-server (12.4.0-jl.0) getest:
> release-builds van android en androidtv met de eigen applicationId (`org.jellyfin.mobile.jellyleon`,
> `org.jellyfin.androidtv.jellyleon`), naast de officiële apps, op telefoon- en twee Android TV-emulators, en
> desktop 2.0.0 onder Xvfb: inloggen, bladeren met de kijkgeschiedenis, hervatten op het juiste punt, Direct Play,
> transcode en ondertitels; stock 12.4 als controlegroep, 0 regressies; de tablet-emulator is niet stabiel
> (**Sim-mislukt**) (`docs/platform-v2/BOUWVERIFICATIE_P4-0.md`,
> ADR-0011). Swiftfin 1.6.1 is herbeoordeeld (ADR-0009). Alles **Sim-getest**; niets op een echt apparaat
> (**NIET GEVALIDEERD (hardware)**), Swiftfin **NIET GEVALIDEERD (Mac/Xcode)**. Zichtbare naam, pictogram, protocol en
> Kotlin-/Swift-code zijn ongewijzigd.

## Inhoud

| Map | Upstream | Versie | Platform | Licentie |
|---|---|---|---|---|
| [`android/`](android/) | [jellyfin-android](https://github.com/jellyfin/jellyfin-android) | v2.7.3 | Android-telefoon/tablet (Android 5.0+) | GPL-2.0 |
| [`androidtv/`](androidtv/) | [jellyfin-androidtv](https://github.com/jellyfin/jellyfin-androidtv) | v0.19.10 | Android TV / Google TV / Fire TV | GPL-2.0 |
| [`desktop/`](desktop/) | [jellyfin-desktop](https://github.com/jellyfin/jellyfin-desktop) | v2.0.0 | Windows, macOS, Linux | GPL-2.0 |
| [`swiftfin/`](swiftfin/) | [Swiftfin](https://github.com/jellyfin/Swiftfin) | 1.6.1 | iPhone/iPad (iOS 18.6+), Apple TV (tvOS 26.1+) | MPL-2.0 |

Elke map is een `git subtree` (squash) van exact de upstream-tag; `desktop/external/mpvqt/` is de door upstream als
submodule gepinde KDE MpvQt-bron (LGPL), als geneste subtree toegevoegd. Alles daarbuiten is van deze fork:

- [`docs/platform-v2/FORK_STRATEGIE.md`](docs/platform-v2/FORK_STRATEGIE.md) — samenvatting van de aanpak
- [`docs/platform-v2/INVENTARIS.md`](docs/platform-v2/INVENTARIS.md) — per client: taal, build, toolchain, minimale
  SDK/OS, tests, servercompatibiliteit, delta-matrix
- [`docs/platform-v2/PATCHES.md`](docs/platform-v2/PATCHES.md) — patchregister (elke afwijking van upstream)
- [`docs/platform-v2/BOUWVERIFICATIE_P0.md`](docs/platform-v2/BOUWVERIFICATIE_P0.md) — wat echt gebouwd/getest is
- [`docs/platform-v2/EVIDENCE.json`](docs/platform-v2/EVIDENCE.json) — status per Excel-taak
- [`docs/platform-v2/PLATFORM_CONTRACTEN.md`](docs/platform-v2/PLATFORM_CONTRACTEN.md) — kopie van `contracts 1.4`
  (met `CONTRACT_1.4_CONFORMITEIT.md` en `CONTRACT_1.3_CONFORMITEIT.md`, en `CONTRACT_1.2_CONFORMITEIT.md` als historie; drifttest
  `tools/clients/tests/test_contract_kopie.py`)
- [`docs/adr/`](docs/adr/) — architectuurbesluiten
- [`tools/clients/`](tools/clients/) — basislijn, forkregels, upstream-sync, bouwverificatie, tests
- [`.forgejo/workflows/`](.forgejo/workflows/) — eigen CI (`clients-*.yml`) van [jelly-leon-clients](https://git.medialeon.nl/leon/jelly-leon-clients)

## Bouwen

De officiële bouwinstructies staan in de README van elke client. De actuele runs staan in [Forgejo Actions](https://git.medialeon.nl/leon/jelly-leon-clients/actions).

| Client | Workflow | Wat |
|---|---|---|
| android | `Clients / Android` | JDK 21, `./gradlew --max-workers=2 assembleDebug test` + release-resources, `aapt2`-controle app-identiteit, vergelijking met de officiële upstream-APK's (contract 1.3), debug-APK's als artefact |
| androidtv | `Clients / Android TV` | JDK 21, idem (ook `app_id`, accounttype en zoek-authority), debug-APK als artefact |
| desktop | `Clients / Desktop` | Ubuntu 24.04, afhankelijkheden uit `debian/control`, `-DUSE_STATIC_MPVQT=ON`, `ctest` |
| swiftfin | `Clients / Compat 12.x (statisch)` | Swift-routes op Linux. De iOS- en tvOS-simulatorbuild met Xcode is gepauzeerd. |

Lokaal voor ontwikkelaars (Linux): `make help`. `make android-bouw` / `make androidtv-bouw` (JDK 21 en `ANDROID_HOME`
met platform 36) bouwen de debug-APK's, draaien de unit-tests en controleren met `aapt2` de eigen app-identiteit
(debug en release), ook tegen de officiële upstream-APK's van dezelfde versie (SHA-256-gepind in
`tools/clients/app_identiteit.json`; eenmalig gedownload naar `.bouw/officiele-apks`); `make check` controleert die
ook in de bron; de desktop-client is in een container te bouwen met `make desktop-bouw` (alleen ontwikkeling; geen
installatiemethode). Op een gedeelde machine: `GRADLE_LOCK=<bestand>` en `DOCKER_LOCK=<bestand>` serialiseren de
zware stappen met `flock`. Debug-APK's houden de upstream-suffix `.debug` (`org.jellyfin.*.jellyleon.debug`) en zijn
alleen bedoeld om te testen.

**Bouwbewijs P0.** De lokale verificatie omvatte android (upstream heeft geen unit-tests, `NO-SOURCE`), androidtv
(15/15 unit-tests per variant) en desktop-Linux (ctest 1/1). De toenmalige CI bouwde Swiftfin voor de simulator.
Swiftfin blijft **NIET GEVALIDEERD (Mac/Xcode)**. Alle clients hebben de status **NIET GEVALIDEERD (hardware)**.
Zie [Bouwverificatie P0](docs/platform-v2/BOUWVERIFICATIE_P0.md).

## Compatibiliteit met de server testen (alleen ontwikkeling)

```
make release-apks emulator-image desktop-test-image GRADLE_LOCK=… DOCKER_LOCK=…
make compat-android  JL_IMAGE=<jelly-leon-image>      # emulators (KVM), stock 12.4 als controlegroep
make compat-desktop  JL_IMAGE=<jelly-leon-image> DESKTOP_BUILD=<map met build/src/jellyfin-desktop>
make compat-swiftfin JL_IMAGE=<jelly-leon-image>      # serverkant van het Swiftfin-protocol
```

Het harnas staat in `tools/clients/compat/`; het mediacorpus komt uit `.lokaal/media-corpus` en nooit in de repo. De
statische routecontrole draait in CI (*Clients / Compat 12.x (statisch)*).

## Upstream bijhouden

```
make sync-status                                   # per client: actueel | update_beschikbaar | unknown
python3 tools/clients/upstream_sync.py sync android
```

Een sync is `git subtree pull --prefix <map> --squash <upstream> <tag>` in een eigen branch `sync/<client>-<tag>`;
bij een conflict of overtreding wordt alles teruggedraaid. De workflow `Clients / Upstream-sync` doet dit wekelijks,
pusht alleen een nieuwe syncbranch en controleert ook branches die al op review wachten. Android, Android TV en
desktop krijgen de forkregels en hun Linux-build. Voor Swiftfin draaien de forkregels. Overnemen in de hoofdbranch
is altijd een menselijke stap.

## Installeren op apparaten

Nog niet: deze clients zijn geen TrueNAS-apps en er worden nog geen eigen APK's of iOS-builds verspreid. Gebruik tot
de pilot de officiële Jellyfin-apps. De eigen app-ID's staan er nu (naast de officiële apps te installeren); eigen
builds wachten nog op een besluit over ondertekening en verspreidingskanaal (ADR-0008).

## Besluiten van de gebruiker (2026-11-09)

1. **App-identiteit:** eigen `applicationId` voor Android en Android TV (naast de officiële app), eigen bundle-id voor
   iOS; concreet `org.jellyfin.mobile.jellyleon` en `org.jellyfin.androidtv.jellyleon` (keuzemenu). Uitgevoerd als
   JLC-0002/0003; Swiftfin volgt hetzelfde patroon (JLC-0004). De drie ID's, ook de Swiftfin-bundle-id
   `org.jellyfin.swiftfin.jellyleon`, zijn door de gebruiker **bevestigd op 2026-11-10**. (ADR-0004, ADR-0010,
   ADR-0012)
2. **Swiftfin 1.6.1 blijft**; de server gaat vóór P4 naar de nieuwste stabiele Jellyfin 12.x (.NET 10), in een aparte
   fase in `jelly-leon`/`jelly-leon-web`; de Android-clients worden dan op 12.x gecontroleerd. (ADR-0009)
3. **Zichtbaarheid:** repos en images worden publiek na een scan van de volledige historie op geheimen en
   privégegevens (bevindingen eerst aan de gebruiker). (ADR-0007)

## Open vragen voor de gebruiker

1. Een **Apple-account** (Apple Developer) voor ondertekenen, registratie van de bundle-id en builds op echte
   apparaten. De bundle-id zelf is bevestigd (besluit 1 hierboven); Swiftfin blijft tot dan NIET GEVALIDEERD
   (Mac/Xcode) en NIET GEVALIDEERD (account).
2. **Welke apparaten** (D15): tv-modellen, telefoons, Android TV/Apple TV — nodig voor de echte testmatrix.
3. **Verspreidingskanaal** voor eigen APK's/IPA's/installers (ADR-0008).

## Licentie en credits

Elke client valt onder zijn eigen upstream-licentie (zie de tabel en de licentiebestanden in de mappen, die
ongewijzigd blijven). Jellyfin, Jellyfin Android, Jellyfin Android TV, Jellyfin Desktop en Swiftfin zijn projecten van
de [Jellyfin-gemeenschap](https://jellyfin.org); MpvQt is van KDE. Dit is geen officiële Jellyfin-release. Voor de
fork-eigen bestanden is (nog) geen aparte licentie gekozen.
