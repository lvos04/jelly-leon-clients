# CLAUDE.md: jelly-leon-clients

Algemene regels: de CLAUDE.md van de werkmap (repo orchestrator).

## Wat dit is

Forks van de officiële Jellyfin-clients als subtrees met eigen app-identiteit: `android/`, `androidtv/`, `desktop/`
(C++/Qt/CMake) en `swiftfin/` (Swift). Daarbovenop Python-forktools in `tools/clients/`. Geen eigen release en geen
ondertekende distributie; er is geen `VERSION`.

## Mappen

- `android/`, `androidtv/` (Kotlin/Gradle), `desktop/` (CMake), `swiftfin/`: upstream-code, alleen geregistreerde patches.
- `tools/clients/`: `check_clients.py` (forkregels, basislijn, subtrees, patchregister), `app_identiteit.py` en
  `app_identiteit.json` (eigen identiteit, sha256-gepinde officiële APK's), `upstream_sync.py`, `client_compat.py`,
  `server_api_compat.py`, `bouwverificatie/`, `compat/`, `tests/`.
- `docs/` (`adr`, `platform-v2` met de contractkopie), `.forgejo/workflows/`.

## Commando's (zoals de CI, `.forgejo/workflows/clients-*.yml`)

- Forkregels (`clients-forkregels.yml`, bij elke push): `ruff check --config tools/clients/ruff.toml tools/clients`
  (`make lint`), `python -m pytest -q tools/clients/tests` (`make test`), `python tools/clients/check_clients.py`,
  `python tools/clients/app_identiteit.py bron` (samen `make check`), `make actionlint`.
- Android en Android TV (bij wijziging in de eigen map; zie CI-belasting): in de map `sh ./gradlew --no-daemon --max-workers=2 assembleDebug test`
  plus de `process...ReleaseResources`-taken, daarna `app_identiteit.py bouwmap` en `vergelijk`. Lokaal: `make android-bouw`,
  `make androidtv-bouw` (JDK 21, `ANDROID_HOME`).
- Desktop: `cmake -S desktop -B <bouwmap> -G Ninja -DCMAKE_BUILD_TYPE=Debug -DUSE_STATIC_MPVQT=ON`, `cmake --build`, `ctest --output-on-failure`.
- Compatibiliteit met de 12.x-server (`clients-compat.yml`): `server_api_compat.py` tegen twee serverversies.

## Zwaar (stackslot)

Gradle-bouw en tests van android en androidtv, de desktop-bouw (`make desktop-bouw`, docker), `compat-*` (emulator, KVM) en
`make desktop-image`. Altijd via `.lokaal/stackslot nice -n 10 <cmd>`. De forktools-tests en ruff zijn licht.

## Interfaces (deel 2 van het projectoverzicht)

- **Contractkopie 1.3** in `docs/platform-v2` (herkomstbestand, bron ai-server-manager). Nooit lokaal aanpassen;
  bijwerken is een orchestratiestap (skill `contractkopie-pins`).
- **Contract 1.3 §1.1 besluit 1:** een client heeft nooit dezelfde identiteit als de officiële app (pakketnaam,
  authorities, permissies, accounttype). `app_identiteit.py` bewaakt dat; verzwak die controle niet.
- **Jelly Leon-server:** de clients praten met de 12.x-server-API (repo `jelly-leon`); een serverwijziging kan de compat-controle raken.
- Geen Hub-API, geen manifestpin, geen poorten.

## Valkuilen

- Swiftfin wordt nergens gebouwd of getest: de enige workflow staat onder `.github/` (macOS-runner) en draait niet.
- APK's uit CI zijn niet ondertekend en er is geen release.
- Eigen tests bestaan alleen voor de forktools; de upstream-code heeft geen vangnet buiten de eigen bouw.
- `make opruimen` bevat `docker image prune -f`: nooit draaien (projectregel: geen prune).
- Upstream-sync gebeurt via syncbranches (`clients-upstream-sync*.yml`); geen directe wijziging in upstream-mappen buiten het patchregister.
- Tokens in de syncworkflows zijn geheimen: nooit tonen.

## CI-belasting

- `[skip ci]` in de commitmelding alleen bij commits zonder code- of configwijziging (alleen notities of docs die
  geen job leest). Raakt een commit code, workflows, manifesten, `tools/`, `docs/platform-v2/` of een clientmap, dan
  nooit `[skip ci]`.
- De zware workflows (Android, Android TV, Desktop) starten bij een push alleen op `main`, `hotfix-*` en tags; altijd
  bij een PR, `workflow_dispatch`, de wekelijkse upstream-sync en een aanroep met `ref`. Op `ccr-*` en taakbranches
  draaien bij een push alleen Forkregels en Compat.
- Afvinkroute: definitief afvinken op ccr vereist de volledige set via
  `.lokaal/forgejo/ci.sh start jelly-leon-clients ccr-c133d7a0-kuz1cv clients-android.yml clients-androidtv.yml clients-desktop.yml clients-compat.yml clients-forkregels.yml`
  en daarna `VOLLEDIG=1 .lokaal/forgejo/ci.sh wacht jelly-leon-clients <getoonde tip-sha>` (rc=0), of de groene PR.
  Een handmatige run wordt nooit door een push geannuleerd.
