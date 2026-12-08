# B03-011 clientdeel: offline downloaden in de Android-app (S-G4-52)

Status: Bezig. Validatie: Sim-getest; NIET GEVALIDEERD (hardware); NIET GEVALIDEERD (Mac/Xcode).
Serverdeel: S-G4-51 (repo `jelly-leon`, ongewijzigd upstream-gedrag, vastgelegd met proef).

## Scope-inventarisatie (gemeten in de code, upstream basis `android` 2.7.3)

| Onderdeel | Upstream `android` | Jelly Leon |
|---|---|---|
| Downloadbeheer | Ja: `DownloadManager`, `DownloadQueue`, `DownloadWorker` (WorkManager), overzichtsscherm `DownloadsScreen`/`DownloadsFragment`, melding met voortgang, verwijderen met of zonder bestanden | ongewijzigd |
| Hervatten | Ja: `Range`-verzoek vanaf de huidige bestandsgrootte; 416 bij een volledig bestand wordt als klaar gezien | ongewijzigd |
| Opnieuw proberen | Ja, maar voor elke fout: een niet-geslaagd antwoord is een `IOException`, de download gaat terug naar QUEUED en de worker doet `Result.retry()` | **JLC-0010**: 401/403/404 wordt ERROR |
| Kwaliteit | Nee: altijd het bronbestand via `GET /Items/{id}/Download` | ongewijzigd (grens) |
| Opruimen | Alleen handmatig (verwijderen in het overzicht) | ongewijzigd |
| Opslag | Door de gebruiker gekozen map via Storage Access Framework, gewone bestanden met `.nomedia`; geen controle op vrije ruimte of quotum | ongewijzigd (grens) |
| Versleutelde opslag | Nee | niet gebouwd: vraagt een eigen datasource in de speler; ontwerpbesluit nodig (vervolgpunt) |
| Android TV en desktop | Geen downloadbeheer: geen enkel bestand in `androidtv/` of `desktop/` met "download" in de naam, en geen gebruik van `getDownloadUrl` of de downloadrechten in de bron | geen werk nodig |
| Voortgang of gezien-status terug naar de server | **Nee.** `PlayerViewModel` rapporteert start, voortgang en stop alleen voor een `RemoteJellyfinMediaSource`; een `LocalJellyfinMediaSource` (offline kijken) keert in alle drie terug zonder verzoek en markeert niets als gezien | geen R-HARDE-EIS-risico door offline kijken |
| Ingetrokken rechten op een al gedownload bestand | **Niet ondersteund.** `startDownloadPlayback` leest alleen de lokale database en het lokale bestand; er is geen controle bij de server. Een bestand op het toestel kan offline ook niet worden ingetrokken. | niet gepatcht; vervolgpunt (beleid: verlopen = bij volgende verbinding controleren en lokaal verwijderen) |

## Wat bij S-G4-52 is gebouwd

Alleen wat ontbreekt en op unit-test/serverproef toetsbaar is: **JLC-0010** (`FileDownloader.kt`, 6 regels, geen nieuwe opslag,
geen tokens, geen API 24+). Een uitgezet account (401 oude token, 403 nieuwe aanmelding), een ingetrokken recht (403) en een
item boven de kijkgrens (404) zijn blijvend: de download wordt ERROR in plaats van eindeloos opnieuw proberen.

## Negatieve controles

- (a) Uitgezet account start geen nieuwe download: serverkant 401/403 zonder bytes (S-G4-51-proef, opnieuw gedraaid op
  `jelly-leon:s-g4-29`); clientkant: JLC-0010 maakt er ERROR van (unit-test `DownloadGeweigerdTests`).
- (b) Ingetrokken rechten op een al gedownload bestand: upstream ondersteunt dit niet (zie tabel); eerlijk vastgelegd.
- (c) `make check` faalt bij een JLC-patch zonder registerregel: gemeten met een tijdelijke commit op
  `DownloadManager.kt` (exit 2, "niet-geregistreerde afwijking"), daarna teruggedraaid; plus `test_check_clients.py`.

## Grenzen (niet gemeten)

- De volledige keten in de app (download starten, netwerk weg, offline afspelen) is **niet in de emulator gedraaid**:
  starten van een download vraagt in `requestDownload` om een opslagmap via het systeemvenster van de
  documentkiezer en om de meldingsrechten; het harnas (`tools/clients/compat`) heeft geen scenario daarvoor. Dat is
  UI-automatisering buiten deze stap; zonder echte telefoon blijft het NIET GEVALIDEERD (hardware) (N-P6-09, ADR-0008).
- Swiftfin: geen eigen patches (BG-08): NIET GEVALIDEERD (Mac/Xcode).
- Versleuteling, quotum en kwaliteitskeuze ontbreken in upstream en zijn niet gebouwd.
- Een geweigerde download stopt de lopende worker (upstream stopt ook bij elke andere niet-IO-fout); overige wachtende
  downloads starten pas bij de volgende `enqueue` of hervatten.
