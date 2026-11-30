# ADR-0011 — Clientcompatibiliteit met de Jelly Leon 12.x-server (P4-0, JC3): harnas, controlegroep en meetregels

- **Status:** Aanvaard (2026-11-10, P4-0); aangevuld met besluit 15 (2026-11-16, S-P40-72: eigen testnetwerk,
  willekeurige testwachtwoorden, controle op buildbestanden; 2026-11-17 na de review: IPv6, CDP-adressen, volgorde
  van de desktopstart, opruimen)
- **Context:** de server is in P4-0 naar Jellyfin 12.4 gegaan (`jelly-leon` 12.4.0-jl.0, met de web-client van
  `jelly-leon-web` 12.4; ADR-0027 en ADR-0011 in jelly-leon). `CONTRACT_1.2_CONFORMITEIT.md` §11 JC3 vraagt de
  Android-clients op compatibiliteit met 12.x te controleren en Swiftfin 1.6.1 te herbeoordelen; ADR-0009 legt het
  recept vast; B03 §8.2 punt 5 en §10.14 (clientmatrix) en B03-016/B03-019 vragen emulatortests, een desktoprun onder
  Xvfb en Swiftfin als **NIET GEVALIDEERD (Mac/Xcode)**. HARDE EIS van de gebruiker: de kijkgeschiedenis (gezien,
  hervatpunten, favorieten, spoorkeuzes) blijft behouden — elke clienttest moet laten zien dat een client die
  geschiedenis toont en op het juiste punt hervat.

## Besluiten

1. **Eigen harnas in deze repo** (`tools/clients/compat/`, opdrachtregel `tools/clients/client_compat.py`), niet een
   aanroep van het B03-016-harnas van jelly-leon: deze repo test haar eigen fork-builds en mag niet afhangen van code
   in een andere repo. De gemeten lessen van jelly-leon B03-016 zijn overgenomen (emulator in een container, adb-server
   vóór de emulator starten, kleiner scherm tegen OOM-kills, ruwe CDP voor de desktop).
2. **Fork-apps als release-build met de eigen applicationId** (`org.jellyfin.mobile.jellyleon`,
   `org.jellyfin.androidtv.jellyleon`, forkversies `2.7.3-jl.1` en `0.19.10-jl.1`), niet de debug-build met `.debug`:
   zo test de emulator de echte ID en de R8-build. Ondertekend met een **wegwerp-testsleutel** die per run ontstaat en
   daarna verdwijnt (geen releasesleutel; verspreiden blijft wachten op ADR-0008). De officiële release-APK (sha256
   gecontroleerd) wordt ernaast geïnstalleerd: zo is "naast de officiële app" (ADR-0004) voor het eerst gemeten.
3. **Server = de jelly-leon-image**, lokaal gebouwd met de productie-Dockerfile van jelly-leon uit een `git archive`
   van jelly-leon en jelly-leon-web (alleen gelezen, niets gepubliceerd); de image van de jelly-leon-CI wordt niet
   gepubliceerd. **Controlegroep:** stock `jellyfin/jellyfin:12.4` op dezelfde upstream-digest als de forkbasis. Een
   **regressie** is een stap die op stock slaagt en op Jelly Leon faalt; een stap die op beide faalt, is upstream-gedrag
   en staat zo in het bewijs.
4. **Per client een verse wegwerpserver** met dezelfde testbibliotheek (alleen vrij gelicentieerde corpusbestanden,
   per bestand alleen-lezen gekoppeld, BG-37) en dezelfde **gezaaide kijkgeschiedenis** van de kijker: hervatpunt
   300 s in Tears of Steel, hero 2× gezien, een favoriet. Bladeren slaagt pas als de app 'verder kijken' met het
   hervatitem toont; hervatten pas als de app via haar **eigen knop** binnen ± 10 s van 300 s begint.
5. **Oordeel aan de serverkant** (`GET /Sessions`, `UserData`): wat de client zelf meldt. Bediening zoals een gebruiker
   voor inloggen, bladeren en hervatten (aanraken op telefoon/tablet, D-pad op de tv, muis-events via CDP op de
   desktop); voor de overige stappen de officiële afstandsbedieningsroutes (`/Sessions/{id}/Playing`, `/Viewing`,
   `/Command`). De startpositie bij hervatten wordt geschat als eerste gemelde positie minus de tijd tot die melding.
6. **Transcode** met het eerste kandidaat-item dat de app niet direct kan spelen (AVI met MPEG-4 ASP, daarna MPEG-2/AC3
   in TS) — gemeten: android en androidtv spelen MPEG-2/AC3 direct dankzij hun ffmpeg-decoder. De desktop (mpv) speelt
   alles direct; daar gaat transcode via de gebruikersinstelling *maximale streamingbitrate* (400 kbit/s).
7. **Ondertitels:** (a) de taalvoorkeur van de gebruiker (NL, altijd) moet tot het NL-spoor leiden — net als een
   overgenomen voorkeur; (b) een externe `.nl.srt` naast de film, via de route die de app ondersteunt (gemeten:
   android volgt de spoorindex van `PlayNow`; androidtv en de desktop negeren die maar volgen
   `SetSubtitleStreamIndex`). Zichtbaarheid alleen via schermafdrukken (geen OCR).
8. **Skipknoppen:** Jellyfin 12.4 heeft geen ingebouwde segmentprovider en de Jelly Leon-plugin 12.4.0-jl.0
   implementeert er geen; de server levert dus geen segmenten → `niet_aanwezig` (capability_unavailable), nooit
   "geslaagd". Wordt beproefd zodra F6 segmenten levert (B03-07x).
9. **Geheugen:** emulator binnen 4 GiB (geheugen = swap, B03 §10.14); bij een OOM-kill één herhaling met 5 GiB, beide
   pogingen in het bewijs en als afwijking gemeld (zelfde beleid als jelly-leon B03-016).
10. **Desktop:** container met `--shm-size 1g`. Gemeten oorzaak van de eerdere blokkade (jelly-leon B03-016,
    desktop-spike): met de standaard `/dev/shm` van Docker (64 MiB) geeft QtWebEngine `net::ERR_INSUFFICIENT_RESOURCES`
    op elke bundle van de serverweb en blijft de app op `find-webclient.html` staan. Het doel `test` van
    `bouwverificatie/desktop.Dockerfile` voegt Xvfb, `xwd` en de QML-runtimemodules uit `debian/control` toe; zonder
    `--target` blijft de bouwomgeving ongewijzigd.
11. **Swiftfin:** de app zelf blijft **NIET GEVALIDEERD (Mac/Xcode)**. Wel gemeten: (a) statisch alle routes van
    jellyfin-sdk-swift 3.0.0 die Swiftfin gebruikt tegen de 12.4-servercode (`server_api_compat.py --sdk-taal swift`);
    (b) de serverkant van het protocol met de exacte vormen uit de bron (ongequote `MediaBrowser`-kop, websocket met
    `api_key` én kop, statische stream zonder token, `TranscodingUrl` met `ApiKey`, serverlog met `api_key`).
12. **Rollen:** de fork-app (eigen applicationId) en de officiële app (rol *stock-native*, JLT-63) worden apart
    bediend (`--bediend fork|officieel`); de desktop telt als *officiële app met serverweb*. Bij een afwijking die maar
    één keer optreedt, wordt de stap herhaald op Jelly Leon én stock (`client_compat.py hervatproef`) voordat er een
    oordeel over de server valt.
13. **Uitzondering (B03-019: een afwijking alleen met een ADR):** één run van de officiële tv-app tegen Jelly Leon
    begon bij hervatten kort bij 0 en sprong daarna naar het hervatpunt. Niet reproduceerbaar (daarna 6/6 op Jelly Leon
    en 6/6 op stock; de fork-app met dezelfde code 3/3) en passend bij een race in de app. Geaccepteerd als
    intermitterend clientgedrag, níet als serverregressie; de run blijft in het bewijs (`vervangen`) en de herhaalproef
    draait bij elke volgende module-oplevering mee.
    *Review P4-0 (2026-11-10):* opnieuw gemeten met een opnieuw gebouwde jelly-leon-image uit dezelfde bron: de
    officiële tv-app meldt bij hervatten op **beide** servers soms eerst positie 0 en een seconde later 300 s (de speler
    staat dan al op het hervatpunt). Dat gaf in het harnas een schijnfout (gerepareerd); daarna 5/5 op Jelly Leon en 5/5
    op stock. Het patroon uit de eerste run (echt even vanaf 0 spelen) is niet teruggezien. De uitzondering blijft staan
    tot de plan-eigenaar haar bevestigt (B03-019); het is clientgedrag dat op stock net zo voorkomt, geen regressie.
    Vervangen runs bewaren voortaan al hun metingen (`vervangen`, `vervangen_mislukt`).
14. **CI:** de statische controle draait als workflow *Clients / Compat 12.x (statisch)*; de SDK-versies komen uit de
    clientbronnen. Het dynamische deel draait alleen lokaal: het mediacorpus komt nooit in een repo of CI-image
    (BG-37/BG-38) en de jelly-leon-image wordt (nog) niet gepubliceerd.
15. **Netwerk en testwachtwoorden (S-P40-72, 2026-11-16):** de emulator- en de desktopcontainer draaien nooit meer
    op het hostnetwerk. Elke testserver krijgt een eigen Docker-netwerk (`tools/clients/compat/netwerk.py`):
    `--internal`, expliciet zonder IPv6 (`--ipv6=false`) en met de bridge-optie
    `com.docker.network.bridge.inhibit_ipv4=true`, zodat de bridge op de host geen IPv4-adres heeft. Gemeten op de
    ontwikkelmachine (Docker 29.1.3): met alleen `--internal` bereikte een container de host nog via het gateway-adres
    (een luisteraar op alle adressen kreeg de verbinding); met `inhibit_ipv4` gaf elk hostadres "Network is
    unreachable". Met IPv6 op het netwerk bereikte een container de host via het IPv6-adres van de bridge (review
    R-VEILIG-2); daarom staat IPv6 uit en toetst de proef IPv6 mee. De server hangt daarnaast aan het
    standaard-bridgenetwerk met de poort alleen op 127.0.0.1 (voor het harnas); de app gebruikt
    `http://testserver:8096` (netwerkalias). `10.0.2.2` (in de emulator de loopback van de container) is vervallen.
    De CDP-poort van de desktop luistert alleen in de container en wordt niet gepubliceerd; het harnas bereikt hem via
    een doorgifte met `docker exec` (bash `/dev/tcp`). Het harnas vertrouwt geen adres uit de container (review
    R-VEILIG-1: een nep-CDP liet de host anders een dienst op 127.0.0.1 openen): `/json/list` wordt zonder
    doorverwijzing gelezen, van `webSocketDebuggerUrl` telt alleen een pad `/devtools/page/<id>`, en de WebSocket gaat
    altijd naar `ws://127.0.0.1:<doorgiftepoort><pad>`; al het andere wordt geweigerd. Vóór elke emulator- en
    desktopstart toont een afschermingsproef aan dat de container geen poort van de host bereikt en de testserver
    wel: een tijdelijke dual-stack-luisteraar op alle IPv4- en IPv6-adressen van de host; pogingen naar het eerste
    adres van het subnet, naar elk IPv4-adres en naar elk IPv6-adres van de host; en de container mag geen
    IPv6-adres buiten `lo` hebben (`/proc/net/if_inet6`). Faalt dat, dan stopt de run (fail-closed) en staat de
    uitkomst in het bewijs (`netwerkafscherming`, zonder adressen of interfacenamen). De container start daarvoor met
    `sleep infinity`; de emulator, en bij de desktop Xvfb en de app, starten pas na de proef met `docker exec -d`
    (review R-VEILIG-3). Het netwerk gaat met de server weg (`TestServer.verwijder`); faalt `TestServer.start` zelf
    (bijvoorbeeld `docker run`, een ontbrekend corpusbestand of een time-out), dan ruimt `start` container, netwerk en
    map op (review R-TECH-1). Elk testnetwerk krijgt een label met het eigenaarproces (pid, starttijd en
    PID-namespace); vóór een nieuw netwerk worden de testnetwerken van een harnasproces in dezelfde PID-namespace dat
    niet meer bestaat (bijvoorbeeld na een SIGKILL) opgeruimd, die van een lopend proces nooit. Een netwerk uit een
    andere of onbekende PID-namespace (een harnas in een container of sandbox) blijft altijd staan, want daar zegt het
    pid niets (review R-HERREV-1). Het eigenaarlabel (`<pid>:<starttijd>:<PID-namespace>`) staat onder de sleutel
    `jelly-leon-clients.compat.eigenaar2`, op netwerken en op containers (review R-HERREV2-1): een oudere harnasversie
    (381ad53 t/m efe0daa) las de oude sleutel `jelly-leon-clients.compat.eigenaar` als `<pid>:<starttijd>`, hield
    de waarde met drie delen voor een dode eigenaar en haalde het netwerk van een levende nieuwe run weg. Onder de
    nieuwe sleutel ziet zo'n versie geen eigenaarlabel en laat het object staan; de nieuwe versie leest de oude sleutel
    niet, dus een object met alleen de oude sleutel blijft staan (bij twijfel blijven staan; een achtergebleven object
    van een oude run moet met de hand weg). Is `/proc/<pid>` niet leesbaar terwijl het eigen `/proc` dat wel is
    (`/proc` met `hidepid` verbergt een proces van een andere gebruiker), dan beslist `os.kill(pid, 0)`: alleen
    `ProcessLookupError` betekent dood, `PermissionError` of geen fout betekent levend (review R-HERREV2-2); een pid
    van 0 of lager telt als levend. Server-, emulator- en desktopcontainers hebben per run een unieke naam (met een
    willekeurig achtervoegsel; geen vaste namen `jlc-jc3-emulator` en `jlc-jc3-desktop` meer), zodat `docker rm -f`
    alleen de eigen container raakt. Elk van de drie krijgt een eigen label (`jelly-leon-clients.compat=server`,
    `=emulator` of `=desktop`) en het eigenaarlabel; vóór een nieuwe start wordt een achtergebleven container van die
    soort met dezelfde regels opgeruimd (alleen bij een dode eigenaar in dezelfde PID-namespace). De datamap van een zo
    opgeruimde server gaat alleen mee weg als die precies `<werkmap>/<servernaam>` is (een naam die `TestServer` zelf
    kiest, geen symlink, alleen `config` en `cache` erin); elk ander pad blijft staan. De AVD-map (`<werkmap>/avd`) en de
    AVD-naam `jlc-jc3-<soort>` blijven gedeeld tussen runs: dat is veilig omdat een emulator alleen binnen `gradle.lock`
    draait (machinebreed één tegelijk; `android.run` en `hervatproef.herhaal` worden alleen vanuit `cli.py` binnen dat
    slot aangeroepen, met een test). Voorwaarde: runs die dezelfde werkmap (`JLC_WERK`) gebruiken, gebruiken ook
    dezelfde `.lokaal` voor de sloten. De testwachtwoorden zijn per server willekeurig (24 letters en cijfers
    uit `secrets`, omdat `adb input text` geen leestekens betrouwbaar typt); elk bewijsdocument wordt geweigerd als er
    een wachtwoord van die run in staat, in elk schrijfpad (Android, desktop, hervatproef, Swiftfin), elk met een
    eigen test. `check_clients.py` faalt op een buildbestand (`.kotlin`, `.gradle`, `build/`, APK, klassebestand,
    crashlog, heapdump `.hprof`, `.ninja_log`, `compile_commands.json`, `release/output-metadata.json`,
    `local.properties` …; mapnamen zonder hoofdlettergevoeligheid) dat de fork in een clientmap trackt, ook als het in
    PATCHES.md staat; een buildbestand dat de fork van upstream verwijdert, telt niet.

## Besluit F5-S2 (g) — rolherkenning op de Android-telefoon

**Status: Aanvaard (2026-11-30, herstel gate golf 2, G2-09).** Besloten is de herkenning hieronder. Gemeten: unittest met de NativeShell uit de gepinde officiële APK en de forkbron (S-G2-38), en daarna de telefoonemulator (KVM) in de review van S-G2-38 (`.lokaal/ketens/S-G2-38/RAPPORT-R-CLAUDE.md`; de meetbestanden staan buiten de repo). In die proef geven de officiële app en de fork, elk op Jelly Leon en op stock 12.4, de verwachte webrol (officiële app: marker ontbreekt; fork: marker `waar`; de fork wordt niet als officieel herkend) en beide de native rol `stock-native`. Het native afspeelprofiel is in beide apps gelijk en de sessie meldt geen `DeviceProfile`: herkenning kan alleen via de marker in de webweergave. Validatie: Sim-getest; echte telefoons NIET GEVALIDEERD (hardware). Niet opgelost en bewust zo besloten: een ongemarkeerde build met versie `2.7.3` krijgt de officiële webrol en dus het upstreamprofiel (veilige kant, opt-in per apparaat, BG-26). Drie kleine harnaspunten (R-TECH-1 tot en met 3) blijven VERSIE 2.

Voor de gepinde officiële Android-app 2.7.3 en de fork met JLC-0005 stelt het harnas de **webrol** vast in de
bestuurbare sessie met clientnaam `Jellyfin for Android`. De NativeShell moet bij een aanroep van
`AppHost.getDeviceProfile` de meegegeven profielbouwer één keer gebruiken en hetzelfde object teruggeven.

| Waarneming in de serverweb | Voorgestelde webrol |
|---|---|
| Eigen eigenschap `NativeShell.jellyLeonBuild` heeft de booleaanse waarde `true` | Jelly Leon-app |
| De eigenschap ontbreekt en de server meldt `ApplicationVersion` gelijk aan `2.7.3` | Officiële app met serverweb, binnen het onderzochte paar |
| De meting ontbreekt, de marker is ongeldig of de ongemarkeerde versie valt buiten de pin | Onbekend |

De marker is lokaal zichtbaar in de webweergave. De server ontvangt de clientnaam, de versie en bij
`POST /Items/{id}/PlaybackInfo` het afspeelprofiel. Beide apps kunnen dezelfde clientnaam en hetzelfde native
profiel melden. Een andere ongemarkeerde build met dezelfde versie heeft hierdoor een onzekere herkomst.
Voor de officiële webrol en bij twijfel geldt het upstreamprofiel. Profieladvies vraagt opt-in per apparaat (BG-26).

Voor de aparte native afspeelsessie geldt de rol **stock-native**. Het harnas vraagt daarvoor een sessie die het
proefitem speelt met dezelfde clientnaam en versie, met `SupportsMediaControl=false`, én het geposte native
profiel `Jellyfin for Android`. De telefoonemulator heeft dit bevestigd (zie de status hierboven).
[Proefrapport F5-S2 (g)](../platform-v2/test-evidence/f5-s2-g-rolherkenning-android.md)

## Gevolgen

- Uitkomsten en exacte commando's: `docs/platform-v2/BOUWVERIFICATIE_P4-0.md` en `test-evidence/p4-0-jc3-*`.
  Validatie: **Sim-getest** (emulator/container op de ontwikkelmachine); echte apparaten **NIET GEVALIDEERD
  (hardware)**; Swiftfin **NIET GEVALIDEERD (Mac/Xcode)**.
- De matrix in `jelly-leon/docs/platform-v2/CLIENT_COMPAT_MATRIX.md` is van jelly-leon (alleen gelezen); de stand van de
  clients staat in `INVENTARIS.md` §3 van deze repo en in het bewijs; overnemen in de matrix is een vervolgpunt voor
  jelly-leon.
- Contract 1.3 verscheen in ai-server-manager tijdens deze ronde; deze taak volgt 1.2. De kopie blijft 1.2 (een nieuwe
  kopie overnemen is een stap van de orkestratie, C1.3-ALG-01/C1.3-JLC-01). Sinds de review van P4-0 vergelijkt de
  drifttest de kopie met de bron op de vaste bron-commit (fout bij verschil) en meldt hij de nieuwere stand in de
  werkboom van de bron als waarschuwing (eerst faalde hij lokaal op dat verschil; in CI wordt die laag overgeslagen).
