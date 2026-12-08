# Patchregister Jelly Leon clients (afwijkingen van upstream in `android/`, `androidtv/`, `desktop/`, `swiftfin/`)

Elke afwijking van de upstream-basis **binnen een clientmap** — gewijzigd, toegevoegd of verwijderd bestand, ook een
vervangen submodule-gitlink — is een patch en moet hier staan (ADR-0003). De basis per client is de jongste
subtree-squashcommit, die exact de upstream-tag uit `tools/clients/baseline.json` bevat.
`tools/clients/check_clients.py` controleert dat in CI (workflow *Clients / Forkregels*):

- een niet-geregistreerde afwijking → CI faalt;
- een geregistreerd bestand dat niet (meer) afwijkt → CI faalt (register verouderd, bv. na upstream-acceptatie);
- beschermde bestanden (licenties en credits: `android/LICENSE.md`, `androidtv/LICENSE`, `desktop/LICENSE`,
  `swiftfin/LICENSE.md`, de LGPL-teksten van mpvqt) mogen **nooit** afwijken of ontbreken; `androidtv/CONTRIBUTORS.md`
  is sinds 2026-11-17 niet meer beschermd, omdat upstream hem heeft verwijderd (zie *Basislijnwijzigingen* onderaan);
- het register en de basislijn worden gelezen uit de gecontroleerde commit (een niet-gecommitte registratie telt niet);
- geen gitlinks/submodules: die zou `git subtree` leeg laten (ADR-0005).

Alles **buiten** de vier clientmappen (`README.md`, `docs/`, `tools/`, `.github/`, `Makefile`) is fork-eigen en
hoort niet in dit register.

**Vorm per patch** (de checker leest deze tabelvelden): `Status` ∈ `actief` | `upstream-aangeboden` | `vervallen`;
`Client` = sleutel uit de basislijn; `Bestanden` met elk pad (vanaf de repo-root) tussen backticks — een pad dat op
`/` eindigt dekt een hele map; verplicht ook `Doel`, `Waarom nodig`, `Upstream-PR-kans` en `Test`.

**Volgorde vóór een patch:** configuratie of build-optie → serverkant (Jelly Leon-plugin of web-client) → pas dan
een patch in de client. Branding is in P0 bewust **niet** gewijzigd (ADR-0004).

| ID | Titel | Client | Soort | Status |
|---|---|---|---|---|
| JLC-0001 | Submodule `external/mpvqt` als geneste subtree | desktop | bronvolledigheid (geen codewijziging) | actief |
| JLC-0002 | Eigen applicationId `org.jellyfin.mobile.jellyleon` | android | app-identiteit (build-configuratie + back-upregels) | actief |
| JLC-0003 | Eigen applicationId `org.jellyfin.androidtv.jellyleon` met `app_id` en zoek-authority | androidtv | app-identiteit (build-configuratie + back-upregels) | actief |
| JLC-0004 | Eigen bundle-id `org.jellyfin.swiftfin.jellyleon` | swiftfin | app-identiteit (build-instellingen) | actief |
| JLC-0005 | Bouwmarker in de Android-brug en NativeShell | android | apparaatgegevens | actief |
| JLC-0006 | Bouwmarker in de desktop-NativeShell | desktop | apparaatgegevens | actief |
| JLC-0007 | Capabilityrapport en beperkend profieladvies van Jelly Leon | androidtv | apparaatprofiel + capabilityrapport | actief |
| JLC-0008 | Skip-overlaytekst per segmenttype en Recap standaard vragen | androidtv | UI-tekst + standaardvoorkeur | actief |
| JLC-0009 | Skipknoptekst per segmenttype en Recap standaard vragen (native speler) | android | UI-tekst + standaardvoorkeur | actief |
| JLC-0010 | Blijvend geweigerde download wordt ERROR, geen eindeloze herhaling | android | downloadgedrag (foutafhandeling) | actief |

JLC-0002 t/m JLC-0004 regelen de app-identiteit via build-configuratie en XML-resources
(contract §1.1 besluit 1 en §2.3 regel 6, ADR-0004 en ADR-0012).
JLC-0005 en JLC-0006 maken de eigen builds voor de webclient herkenbaar aan `window.NativeShell.jellyLeonBuild === true`.
JLC-0007 stuurt het capabilityrapport naar een Jelly Leon-server en voegt alleen beperkende adviesregels in het
apparaatprofiel van Android TV; zonder Devices-module blijft dat profiel exact upstream.
Kotlin-`namespace`/pakketten, de clientnaam in de `Authorization`-header, apparaatprofielen, API-gedrag, zichtbare
naam en pictogrammen zijn ongewijzigd.
De verwachte ID's staan centraal in `tools/clients/app_identiteit.json`; `tools/clients/app_identiteit.py bron`
(workflow *Clients / Forkregels*) en `… bouwmap` met `aapt2` (workflows *Clients / Android* en *Clients / Android TV*)
controleren ze. Sinds contract 1.3 meet `… vergelijk` in dezelfde twee workflows ook de officiële upstream-APK's van
dezelfde versie (SHA-256 gepind) en faalt bij elke gelijke pakketnaam, authority, permissie, accounttype,
`app_search_suggest_*`-waarde of sharedpref-naam; `bouwmap` leest daarvoor elke xml-resource van het artefact, bij
elke client (ADR-0012). Swiftfin: de workflow leest de effectieve build-instelling — NIET GEVALIDEERD (Mac/Xcode).

## JLC-0001 — Submodule `external/mpvqt` als geneste subtree

| Veld | Waarde |
|---|---|
| Status | actief |
| Client | desktop |
| Soort | bronvolledigheid: lege submodule-gitlink vervangen door de broncode van exact de gepinde commit; geen wijziging aan code van jellyfin-desktop of mpvqt |
| Sinds | 2026-11-09 (forkversie 2.0.0-jl.0) |
| Doel | jellyfin-desktop v2.0.0 pint `external/mpvqt` als git-submodule op `2ebbd38bf65d01be9c55d673ecd43c8bb9a6fc8e` (KDE MpvQt, `v1.1.1-1-g2ebbd38`). Bij de subtree-import bleef alleen een lege gitlink over: broncode ontbrak, `-DUSE_STATIC_MPVQT=ON` kon niet bouwen en de LGPL-bron van een meegeleverde bibliotheek was niet in de fork aanwezig. |
| Bestanden | `desktop/external/mpvqt` |
| Wijziging | gitlink (mode 160000) verwijderd; `git subtree add --squash --prefix desktop/external/mpvqt https://github.com/KDE/mpvqt.git 2ebbd38…` (officiële GitHub-spiegel van `invent.kde.org/libraries/mpvqt`, dezelfde commit-hash). `desktop/.gitmodules` blijft byte-gelijk aan upstream (in een submap heeft het geen effect). |
| Waarom nodig | Zonder deze bron is de desktop-client niet reproduceerbaar te bouwen op systemen zonder `libmpvqt-dev` en is de fork niet bronvolledig (GPL-2.0/LGPL). Een git-submodule in de root zou de subtree-indeling (ADR-0001) doorbreken. |
| Upstream-PR-kans | n.v.t. — upstream gebruikt bewust een submodule. |
| Test | `tools/clients/check_clients.py`: upstream-gitlink == geneste basislijn-commit, geneste squashcommit == dezelfde commit en dezelfde inhoud (`upstream_tree` `7d1a4c1bcc95…`, in de review tegen de bron nagemeten); `tools/clients/tests/test_check_clients.py` en `test_upstream_sync.py` (gitlink-pin gelijk/gewijzigd/nieuw); lokale container-build met `-DUSE_STATIC_MPVQT=ON` (zie `BOUWVERIFICATIE_P0.md`). |
| Bij upstream-sync | Ongewijzigde pin → schone merge. Gewijzigde pin → `upstream_sync.py` lost het gitlink-conflict op en zet de geneste subtree op de nieuwe pin. Nieuwe submodule → sync faalt bewust (handmatig beoordelen). |

## JLC-0002 — Eigen applicationId `org.jellyfin.mobile.jellyleon`

| Veld | Waarde |
|---|---|
| Status | actief |
| Client | android |
| Soort | app-identiteit: build-configuratie en back-upregels; geen Kotlin-code |
| Sinds | 2026-11-09 (forkversie 2.7.3-jl.1) |
| Doel | De Jelly Leon-build naast de officiële Jellyfin-app kunnen installeren (eigen gegevens, eigen updates, terugvallen op de officiële app blijft mogelijk). Release `org.jellyfin.mobile.jellyleon`, debug `org.jellyfin.mobile.jellyleon.debug` (upstream-suffix `.debug` blijft). |
| Bestanden | `android/app/build.gradle.kts`, `android/app/src/main/res/xml/backup_content.xml` |
| Wijziging | `defaultConfig`: `applicationId = "org.jellyfin.mobile.jellyleon"` (stond er upstream niet: impliciet gelijk aan `namespace`); `namespace = "org.jellyfin.mobile"` blijft. Back-upregels: sharedpref `org.jellyfin.mobile[.debug]_preferences` → `org.jellyfin.mobile.jellyleon[.debug]_preferences` (de app schrijft `${packageName}_preferences`, `AppPreferences.kt`); vorm verder gelijk aan upstream. |
| Waarom nodig | Zonder eigen ID vervangt de build de officiële app (zelfde pakketnaam, andere ondertekening → installatie faalt of de officiële app moet eerst weg). Zonder aangepaste back-upregels vallen de instellingen stil buiten de Android-back-up. Authorities (`${applicationId}.image-provider`, `.androidx-startup`) en `BuildConfig.APPLICATION_ID` volgen vanzelf. Een build-optie zonder bestandswijziging bestaat niet (de Gradle-configuratie zelf is de plek). |
| Upstream-PR-kans | Laag — upstream heeft geen reden voor een andere ID; een optionele Gradle-property zou kunnen, maar niet nodig. |
| Test | `tools/clients/app_identiteit.py bron` en `tools/clients/tests/test_app_identiteit.py` (bron + aapt2-uitvoer met een nep-aapt2, Sim-getest); `app_identiteit.py bouwmap android android/app/build` met de echte `aapt2` op de debug-APK's (libre + proprietary) en de release-`.ap_` in CI en lokaal (pakketnaam, authorities en eigen permissies met de pakketnaam als prefix, sharedpref-namen, verschil met `org.jellyfin.mobile[.debug]`). Naast de officiële app installeren en Chromecast (*proprietary*) met de andere pakketnaam: NIET GEVALIDEERD (hardware). |
| Bij upstream-sync | Wijzigt upstream `defaultConfig` of de back-upregels, dan conflicteert de sync bewust (exitcode 2, ADR-0002) en wordt de patch met de hand opnieuw toegepast; de bron-controle in *Forkregels* faalt als de ID verdwijnt. Proef met `upstream_sync.py` op de upstream-hoofdbranch (156 commits na v2.7.3, 2026-11-09, `test-evidence/contract-1.2-review-qa.json`): schone sync, patch intact, forkregels en bron-controle in orde; daarna gebouwd (debug + release-resources) en met `aapt2` 0 overtredingen. |

## JLC-0003 — Eigen applicationId `org.jellyfin.androidtv.jellyleon` met `app_id` en zoek-authority

| Veld | Waarde |
|---|---|
| Status | actief |
| Client | androidtv |
| Soort | app-identiteit: build-configuratie en back-upregels; geen Kotlin-code |
| Sinds | 2026-11-09 (forkversie 0.19.10-jl.1) |
| Doel | De Jelly Leon-build naast de officiële Jellyfin-app voor Android TV kunnen installeren, met een eigen accounttype en eigen zoeksuggesties. Release `org.jellyfin.androidtv.jellyleon`, debug `org.jellyfin.androidtv.jellyleon.debug`. |
| Bestanden | `androidtv/app/build.gradle.kts`, `androidtv/app/src/main/res/xml/backup_content.xml`, `androidtv/app/src/main/res/xml/backup_rules.xml` |
| Wijziging | `applicationId = namespace` → `applicationId = "org.jellyfin.androidtv.jellyleon"`; de `resValue`'s `app_id`, `app_search_suggest_authority` en `app_search_suggest_intent_data` (release en debug) worden afgeleid van `defaultConfig.applicationId` (+ `applicationIdSuffix`) in plaats van `namespace`. Back-upregels (`backup_content.xml` 2 regels, `backup_rules.xml` 4 regels): sharedpref `org.jellyfin.androidtv[.debug]_preferences` → `org.jellyfin.androidtv.jellyleon[.debug]_preferences` (`PreferenceManager.getDefaultSharedPreferences` = `${packageName}_preferences`). `namespace = "org.jellyfin.androidtv"` blijft. |
| Waarom nodig | Upstream leidt `app_id` (accounttype van de authenticator, `res/xml/authenticator.xml`) en de zoek-authority/-data (`res/xml/searchable.xml`) af van `namespace`, terwijl de code `BuildConfig.APPLICATION_ID` gebruikt (`AccountManagerMigration.ACCOUNT_TYPE`, `MediaContentProvider.AUTHORITY`) en het manifest `${applicationId}.content`. Alleen de applicationId wijzigen zou het accounttype van de officiële app delen (Android houdt één authenticator per accounttype) en zoeksuggesties naar een niet-bestaande provider laten wijzen. |
| Upstream-PR-kans | Middel — afleiden van `applicationId` in plaats van `namespace` is ook upstream correcter (geldt voor elke afgeleide build); de vaste eigen ID zelf blijft fork-eigen. |
| Test | `tools/clients/app_identiteit.py bron` en `tools/clients/tests/test_app_identiteit.py` (Sim-getest); `app_identiteit.py bouwmap androidtv androidtv/app/build` met de echte `aapt2` op de debug-APK en de release-`.ap_` in CI (lokaal ook op de release-APK): pakketnaam, `string/app_id` = pakketnaam, zoek-authority = pakketnaam + `.content` en bestaat als provider, accounttype in `xml/authenticator` en authority/data in `xml/searchable` verwijzen naar die waarden, alle authorities en eigen permissies met de pakketnaam als prefix, sharedpref-namen; unit-tests van upstream (15 per variant). Naast de officiële app installeren, accounts en zoeken op een tv: NIET GEVALIDEERD (hardware). |
| Bij upstream-sync | Zoals JLC-0002: conflict → sync faalt bewust; de bron-controle faalt als een `resValue` weer `namespace` gebruikt. Proef op de upstream-hoofdbranch (2026-11-09, `test-evidence/contract-1.2-review-qa.json`): de patch merget schoon en de bron-controle blijft in orde, maar upstream heeft daar `res/xml/authenticator.xml` verwijderd en `CONTRIBUTORS.md` (beschermd) weggehaald — de sync faalt dan bewust (exitcode 2) en de `aapt2`-controle meldt `xml/authenticator ontbreekt`; een mens past dan de controle en de basislijn aan. |

## JLC-0004 — Eigen bundle-id `org.jellyfin.swiftfin.jellyleon`

| Veld | Waarde |
|---|---|
| Status | actief |
| Client | swiftfin |
| Soort | app-identiteit: build-instellingen (xcconfig + één doelinstelling in het project); geen Swift-code |
| Sinds | 2026-11-09 (forkversie 1.6.1-jl.1) |
| Doel | Eigen bundle-id voor iOS en tvOS naast de officiële Swiftfin-app (zelfde patroon als JLC-0002/0003). |
| Bestanden | `swiftfin/XcodeConfig/Shared.xcconfig`, `swiftfin/Swiftfin.xcodeproj/project.pbxproj` |
| Wijziging | `Shared.xcconfig`: `PRODUCT_BUNDLE_IDENTIFIER = org.jellyfin.swiftfin.jellyleon`. `project.pbxproj`: de doelinstelling `PRODUCT_BUNDLE_IDENTIFIER` van *Swiftfin iOS* / Release (de enige configuratie zonder `Shared.xcconfig` als basis; een doelinstelling wint van de xcconfig) krijgt dezelfde waarde. Alleen de xcconfig wijzigen (zoals `CONTRACT_1.2_CONFORMITEIT.md` JC2 noemt) zou iOS-Release op `org.jellyfin.swiftfin` laten. |
| Waarom nodig | Twee apps met dezelfde bundle-id kunnen niet naast elkaar op één apparaat; de eigen build zou de officiële app vervangen. Keychain-items (KeychainSwift), Spotlight-items en caches zijn per app en volgen zonder codewijziging. `fastlane/Fastfile.swift` (upstream-publicatiepad, door onze CI nooit gebruikt) noemt nog de officiële ID en blijft ongewijzigd. |
| Upstream-PR-kans | Geen — fork-eigen identiteit. |
| Test | `tools/clients/app_identiteit.py bron` (elke `PRODUCT_BUNDLE_IDENTIFIER` in xcconfig en project = de eigen ID) en `tools/clients/tests/test_app_identiteit.py`; workflow *Clients / Swiftfin*: `xcodebuild -showBuildSettings` voor beide schema's en beide configuraties + `CFBundleIdentifier` in de gebouwde simulator-app. Ondertekenen, registratie van de bundle-id bij Apple en installeren op een apparaat: **NIET GEVALIDEERD (Mac/Xcode)** en **NIET GEVALIDEERD (account)** (Apple Developer-account van de gebruiker nodig). |
| Bij upstream-sync | Zoals JLC-0002; een nieuwe doelinstelling met de officiële ID laat de bron-controle falen. Proef op de upstream-hoofdbranch (2026-11-09): conflict in `project.pbxproj` (upstream wijzigt de regel naast de patch), sync faalt bewust en draait alles terug; daar staat ook een nieuw doel met bundle-id `org.jellyfin.swiftfin.screenshots`, dat de bron-controle als "andere waarde" afkeurt tot een mens beslist (fail-closed). **1.6.1 → 1.7.1 (2026-11-17, KLEIN-100):** hetzelfde conflict (upstream zet op die regel ook `PRODUCT_NAME = Swiftfin`), met de hand opgelost in `sync/swiftfin-1.7.1` volgens `FORK_STRATEGIE.md` §2: eigen bundle-id + upstream-`PRODUCT_NAME`; de patch blijft 1 regel in `project.pbxproj` en 1 in `Shared.xcconfig` (xcconfig merget schoon). De vier configuraties met `org.jellyfin.swiftfin.screenshots` horen bij UI-testdoelen (*Swiftfin iOS/tvOS Screenshots*, `.xctest`, geen app): de bron-controle slaat configuraties over die alleen bij een testbundel-doel horen, maar blijft een officiële ID daar en elke andere waarde bij een app-doel afkeuren (`app_identiteit.py`, `pbx_testbundel_bereiken`; `xcode` keek al alleen naar app-doelen). Ongepatcht gelaten: geen officiële app-ID, geen installatie naast de officiële app. |

## JLC-0005 — Bouwmarker in Android

| Veld | Waarde |
|---|---|
| Status | actief |
| Client | android |
| Bestanden | `android/app/src/main/java/org/jellyfin/mobile/bridge/NativeInterface.kt`, `android/app/src/main/assets/native/nativeshell.js` |
| Doel | De webclient kan de Android-build herkennen voor de clientrol van B03-069. |
| Waarom nodig | De officiële app en de fork hebben dezelfde technische clientnaam. Alleen de native brug kent de herkomst van de build. |
| Wijziging | `getDeviceInformation()` voegt de JSON-boolean `jellyLeonBuild` toe. De NativeShell geeft de marker door als de brug exact `true` levert. |
| Upstream-PR-kans | Laag. De marker beschrijft deze fork. |
| Test | `tools/clients/tests/test_buildmarker.py` controleert de Kotlin-brug, voert de NativeShell uit met en zonder geldige marker en vergelijkt de identiteitsvelden met de upstream-basis. |

## JLC-0006 — Bouwmarker in desktop

| Veld | Waarde |
|---|---|
| Status | actief |
| Client | desktop |
| Bestanden | `desktop/native/nativeshell.js` |
| Doel | De webclient kan de desktopbuild via hetzelfde NativeShell-veld herkennen als de Android-build. |
| Waarom nodig | Zowel de officiële desktopapp als de fork geeft de clientnaam `Jellyfin Desktop` door. De desktop-NativeShell kent de herkomst van de build. |
| Wijziging | De NativeShell zet `jellyLeonBuild` op `true`. Ook `AppHost.init()` geeft die waarde terug bij de apparaatgegevens. |
| Upstream-PR-kans | Laag. De marker beschrijft deze fork. |
| Test | `tools/clients/tests/test_buildmarker.py` voert de desktop-NativeShell uit, leest de marker en vergelijkt de identiteitsvelden en het resultaat van `AppHost.init()` met de upstream-basis. |

## JLC-0007 — Capabilityrapport en beperkend profieladvies (Android TV)

| Veld | Waarde |
|---|---|
| Status | actief |
| Client | androidtv |
| Sinds | 2026-12-06 (S-G4-26, B03-069, BG-30) |
| Bestanden | `androidtv/app/src/main/java/org/jellyfin/androidtv/util/profile/jellyLeonAdvies.kt`, `androidtv/app/src/main/java/org/jellyfin/androidtv/util/profile/deviceProfile.kt`, `androidtv/app/src/main/java/org/jellyfin/androidtv/JellyfinApplication.kt`, `androidtv/app/src/main/java/org/jellyfin/androidtv/ui/preference/screen/PlaybackAdvancedPreferencesScreen.kt`, `androidtv/app/src/main/res/values/jellyleon_strings.xml`, `androidtv/app/src/test/kotlin/util/profile/JellyLeonAdviesTests.kt` |
| Doel | Bij elke sessiestart één keer het profieladvies ophalen (`GET /media/v1/devices/self/advice`, rol `jelly_leon_app`). Vraagt de server om een rapport (`probe_requested`) en is er voor deze appversie nog niets gestuurd, dan gaat er één capabilityrapport naar `PUT /media/v1/devices/self/probe` (Idempotency-Key). Dat gebeurt dus bij de eerste start en na een app-update. Daarna voegt `createDeviceProfile` alleen beperkende regels samen. Met de opt-out aan wordt er geen rapport gestuurd, maar het profieladvies (de GET, zonder apparaatgegevens) wordt wel opgehaald en toegepast; de tekst in de instellingen zegt dat. |
| Wijziging | Nieuw fork-eigen bestand `jellyLeonAdvies.kt`. Een haak in `createDeviceProfile(context, …)`, één `launch` in `onSessionStart` op een eigen applicatiescope (`SupervisorJob` + `Dispatchers.IO`), zodat de start van de app niet op de server wacht en een opt-out-vinkje onder *Probleemoplossing* (standaard aan, BG-30). Samenvoegen gebeurt alleen bij `advice_active: true`, soort `restrict`, staat actief of bevestigd en een effect zonder `allow`, zonder optie `true` en zonder onbekend veld. Het samengevoegde `options` van het advies wordt nooit gelezen. Een regel kan alleen dit doen: een codecprofiel met een voorwaarde toevoegen (alleen een Condition die upstream `ConditionProcessor` voor die eigenschap kent: getallen `LessThanEqual`/`GreaterThanEqual`/`Equals`/`NotEquals`/`EqualsAny`, tekst en `VideoRangeType` geen `LessThanEqual`/`GreaterThanEqual`, booleans en `VideoTimestamp` alleen `Equals`/`NotEquals`; de rest weigert de hele regel), dts/dca/truehd uit audiocodeclijsten weghalen (een lijst die leeg zou worden laat het profiel wegvallen) of ingebedde PGS-ondertitels weghalen. Een verruimende regel wordt nooit toegepast. |
| Waarom nodig | Het apparaatprofiel en het tijdstip van de sessiestart bestaan alleen in de app. Het rapport bevat alleen codecsteun uit `MediaCodecList` en de HDR-vlag van het scherm: een deelverzameling van `createDeviceProfileReport`, zonder merk, model, SoC, schermnaam of pakketnaam. |
| Veilige terugval | Bij 404/501, een andere status dan 200, geen netwerk of een time-out (8 s) blijft het profiel exact upstream; elke uitzondering in het ophalen of rapporteren wordt opgevangen (annulering niet). Bekende grens: `gestuurdeVersie` geldt per appversie voor de hele app, niet per server; een tweede Jelly Leon-server of dezelfde server na het wissen van apparaatgegevens krijgt pas na de volgende app-update een rapport. De appversie wordt vóór de PUT vastgelegd, zodat ook een mislukte poging per versie maar één keer gebeurt; er is geen herhaling of lus. Een stock-server ziet hoogstens één GET op een onbekend pad per sessiestart. |
| Upstream-PR-kans | Geen: de eindpunten bestaan alleen in Jelly Leon. |
| Test | `androidtv/app/src/test/kotlin/util/profile/JellyLeonAdviesTests.kt` (alleen beperkend, verruimend = profiel ongewijzigd, eenmaal per versie, rapport zonder apparaatgegevens) in `make androidtv-bouw`. `tools/clients/tests/test_probe_patch.py` bewaakt de haken, de standaardwaarde van de opt-out en de filter. Emulatorproef `client_compat.py probeproef` (negatieve controles a–d). Inhoud van het rapport op echte decoders: NIET GEVALIDEERD (hardware). |
| Bij upstream-sync | Wijzigt upstream `createDeviceProfile(context, …)`, `onSessionStart` of het instellingenscherm, dan conflicteert de sync bewust en wordt de haak met de hand opnieuw gezet. `test_probe_patch.py` faalt als een haak verdwijnt. |

## JLC-0008 — Skip-overlaytekst per segmenttype en Recap standaard vragen (Android TV)

| Veld | Waarde |
|---|---|
| Status | actief |
| Client | androidtv |
| Sinds | 2026-12-07 (S-G4-27, B03-077, BG-31, BG-08) |
| Bestanden | `androidtv/app/src/main/java/org/jellyfin/androidtv/ui/playback/overlay/SkipOverlayView.kt`, `androidtv/app/src/main/java/org/jellyfin/androidtv/ui/playback/CustomPlaybackOverlayFragmentHelper.kt`, `androidtv/app/src/main/java/org/jellyfin/androidtv/ui/playback/PlaybackControllerHelper.kt`, `androidtv/app/src/main/java/org/jellyfin/androidtv/preference/UserPreferences.kt`, `androidtv/app/src/main/res/values/jellyleon_strings.xml`, `androidtv/app/src/main/res/values-nl/jellyleon_strings.xml`, `androidtv/app/src/test/kotlin/ui/playback/overlay/SkipOverlayTekstTests.kt`, `androidtv/app/src/test/kotlin/ui/playback/segment/MediaSegmentStandaardTests.kt` |
| Doel | De vraag "overslaan?" toont per segmenttype een eigen tekst: "Sla intro over", "Sla samenvatting over", "Sla aftiteling over" (en "Sla vooruitblik over", "Sla reclame over"); Engels "Skip intro / recap / credits / preview / commercial". Intro, Recap en Outro staan standaard op "vragen"; er wordt nooit automatisch overgeslagen. |
| Waarom nodig | Upstream toont één tekst (`segment_action_skip`) en heeft geen standaard voor Recap (BG-31: knopteksten per type en overal vragen). |
| Wijziging | `SkipOverlayView` krijgt `targetType` en kiest de tekst via `skipOverlayTekst(type, taal)`; `askToSkip` geeft het type van het segment door. Nieuwe sleutels `jellyleon_skip_*` in het eigen bronbestand `jellyleon_strings.xml` (Engels in `values`, Nederlands in `values-nl`); andere talen, een onbekend type of geen type houden de upstream-sleutel `segment_action_skip`, die ongewijzigd blijft. `mediaSegmentActions` krijgt `RECAP to ASK_TO_SKIP` in de standaardwaarde. Een opgeslagen keuze wint altijd: alleen de standaardwaarde verandert; een eerder opgeslagen map zonder Recap wordt niet aangevuld. |
| Upstream-PR-kans | Laag voor de teksten (fork-keuze); de Recap-standaard is voorstelbaar. |
| Test | `MediaSegmentStandaardTests` en `SkipOverlayTekstTests` in `make androidtv-bouw`; `tools/clients/tests/test_segmentteksten_patch.py` bewaakt de teksten, de upstream-sleutel, de doorgifte van het type en de standaard. Emulatorproef: zie `docs/platform-v2/EVIDENCE.json` (B03-077). Echte tv's: NIET GEVALIDEERD (hardware). Swiftfin heeft geen skipknoppen: NIET GEVALIDEERD (Mac/Xcode). |
| Bij upstream-sync | Wijzigt upstream `SkipOverlayComposable`, `askToSkip` of de standaard van `mediaSegmentActions`, dan conflicteert de sync bewust en wordt de patch met de hand opnieuw gezet; `test_segmentteksten_patch.py` faalt als een haak verdwijnt. |

## JLC-0009 — Skipknoptekst per segmenttype en Recap standaard vragen (Android)

| Veld | Waarde |
|---|---|
| Status | actief |
| Client | android |
| Sinds | 2026-12-08 (S-G4-28, B03-077, BG-31, BG-08) |
| Bestanden | `android/app/src/main/java/org/jellyfin/mobile/player/ui/playermenuhelper/SkipMediaSegmentButton.kt`, `android/app/src/main/java/org/jellyfin/mobile/app/AppPreferences.kt`, `android/app/build.gradle.kts`, `android/app/src/main/res/values/jellyleon_strings.xml`, `android/app/src/main/res/values-nl/jellyleon_strings.xml`, `android/app/src/test/kotlin/org/jellyfin/mobile/player/ui/playermenuhelper/SkipMediaSegmentTekstTests.kt`, `android/app/src/test/kotlin/org/jellyfin/mobile/app/MediaSegmentStandaardTests.kt` |
| Doel | De skipknop in de native speler toont per segmenttype een eigen tekst: "Sla intro over", "Sla samenvatting over", "Sla aftiteling over" (en "Sla vooruitblik over", "Sla reclame over"); Engels "Skip intro / recap / credits / preview / commercial". Intro, Recap en Outro staan standaard op "vragen"; er wordt nooit automatisch overgeslagen. |
| Waarom nodig | Upstream toont één tekst (`skip_media_segment`, "Skip") en heeft geen standaard voor Recap (BG-31). |
| Wijziging | `SkipMediaSegmentButton` kiest de tekst via `skipMediaSegmentTekst(type, taal)`; nieuwe sleutels `jellyleon_skip_*` in het eigen bronbestand `jellyleon_strings.xml` (Engels in `values`, Nederlands in `values-nl`); andere talen, een onbekend type of geen type houden de upstream-sleutel `skip_media_segment`, die ongewijzigd blijft (ook in de layout). De standaard van `mediaSegmentActions` komt uit `DEFAULT_MEDIA_SEGMENT_ACTIONS` (Intro, Recap, Outro = vragen). Een opgeslagen keuze wint altijd: alleen de standaardwaarde verandert. `build.gradle.kts`: `useJUnit()` wordt `useJUnitPlatform()` zodat de kotest-tests draaien (upstream had geen tests in `android`). |
| Upstream-PR-kans | Laag voor de teksten (fork-keuze); de Recap-standaard is voorstelbaar. |
| Test | `SkipMediaSegmentTekstTests` en `MediaSegmentStandaardTests` in `make android-bouw`; `tools/clients/tests/test_segmentteksten_android_patch.py` bewaakt de teksten, de upstream-sleutel, de terugval en de standaard. Emulatorproef: zie `docs/platform-v2/EVIDENCE.json` (B03-077). Echte telefoons: NIET GEVALIDEERD (hardware). Swiftfin heeft geen skipknoppen: NIET GEVALIDEERD (Mac/Xcode). |
| Bij upstream-sync | Wijzigt upstream `SkipMediaSegmentButton`, de standaard van `mediaSegmentActions` of de testconfiguratie in `build.gradle.kts`, dan conflicteert de sync bewust en wordt de patch met de hand opnieuw gezet; `test_segmentteksten_android_patch.py` faalt als een haak verdwijnt. |

## JLC-0010 — Blijvend geweigerde download wordt ERROR (Android)

| Veld | Waarde |
|---|---|
| Status | actief |
| Client | android |
| Sinds | 2026-12-08 (S-G4-52, B03-011) |
| Bestanden | `android/app/src/main/java/org/jellyfin/mobile/downloads/FileDownloader.kt`, `android/app/src/test/kotlin/org/jellyfin/mobile/downloads/DownloadGeweigerdTests.kt` |
| Doel | Antwoordt de server op een download met 401, 403 of 404 (uitgezet account, ingetrokken recht `EnableContentDownloading`, item boven de kijkgrens; serverdeel S-G4-51), dan gooit `FileDownloader` een `DownloadRefusedException` die bewust geen `IOException` is. `DownloadQueue` zet de download dan op ERROR en de worker eindigt met `Result.failure()`. |
| Waarom nodig | Upstream gooit voor elk niet-succesvol antwoord een `IOException`; de wachtrij ziet dat als netwerkfout, zet de download terug op QUEUED en de worker doet `Result.retry()`. Een geweigerde download blijft zo eindeloos opnieuw proberen tegen een server die hem nooit meer toestaat. |
| Wijziging | Eén klasse, één functie (`isBlijvendGeweigerd`) en een controle van 6 regels in `FileDownloader.download`. Geen nieuwe opslag, geen tokens, geen API 24+. Alle andere statuscodes (ook 5xx, 408, 429) blijven upstream-gedrag. |
| Upstream-PR-kans | Redelijk: kleine foutafhandelingsverbetering zonder Jelly Leon-specifieke onderdelen. |
| Test | `DownloadGeweigerdTests` in `make android-bouw`; `tools/clients/tests/test_download_geweigerd_patch.py` bewaakt de statuscodes en dat de klasse geen `IOException` is. Emulatorproef: zie `docs/platform-v2/EVIDENCE.json` (B03-011). Echte telefoons: NIET GEVALIDEERD (hardware). Swiftfin: NIET GEVALIDEERD (Mac/Xcode). |
| Bij upstream-sync | Wijzigt upstream `FileDownloader.download` of de foutafhandeling in `DownloadQueue.process`, dan conflicteert de sync bewust; `test_download_geweigerd_patch.py` faalt als de haak verdwijnt. |

## Basislijnwijzigingen zonder patch

Wijzigingen aan `tools/clients/baseline.json` die geen afwijking van upstream zijn, maar een beslissing over de
bewaking ervan (de forkregel zegt bij een verdwenen beschermd bestand: "handmatig beoordelen en basislijn bijwerken").

| Datum | Client | Wijziging | Bewijs |
|---|---|---|---|
| 2026-11-17 (KLEIN-100) | androidtv | `CONTRIBUTORS.md` uit `beschermde_bestanden`; `LICENSE` blijft beschermd | Upstream heeft het bestand verwijderd, niet hernoemd: commit `e67c3fbabb214b432736045a9dec325e7ac38835` ("Remove contributors file", Niels van Velzen, 2026-08-12) verwijdert alleen `CONTRIBUTORS.md` (1 bestand, 22 regels weg, geen bestand toegevoegd) en is voorouder van tag `v0.20.0` (`45c52925661ff51427cea46ebabcd3de656276cc`). Gemeten in een eigen kale fetch van `jellyfin/jellyfin-androidtv` (`git log --no-renames --name-status v0.20.0 -- CONTRIBUTORS.md`; `git ls-tree -r v0.20.0`: alleen `LICENSE` als licentie-/creditbestand in de root). Op `v0.19.10` (huidige basis) bestaat het bestand nog en blijft het als gewone upstream-inhoud bewaakt: elke wijziging is een niet-geregistreerde afwijking. Aanleiding: run 43869795396 (`sync-androidtv`: "beschermd bestand 'androidtv/CONTRIBUTORS.md' ontbreekt"). |
