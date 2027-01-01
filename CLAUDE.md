# ha-filamentverbrauch – Hinweise für Claude

Custom Integration `filamentverbrauch` für Home Assistant, installiert über den
Marketplace (HACS). Zeigt nach jedem Druck, wie viel Gramm aus welchem
MMU-Slot verbraucht wurden, und verwaltet auf der Seite „Filament“ die Rollen.
Sprache im Code, in der Oberfläche und im Chat:
Deutsch.

## Feste Regeln

- **Repo ist öffentlich:** keine persönlichen Daten ins Repo – keine IPs,
  echten Entity-IDs, Dateinamen, Namen oder Tokens, nur Platzhalter. Das gilt
  auch für README, Tests, Beispiele und Commit-Nachrichten.
- Nur lesen: Die Integration ändert nichts am Drucker und startet nichts.
- Kein Helfer, keine Automation, kein YAML in HA – alles steckt in der
  Integration.
- Vorgabe: Es muss nicht perfekt sein. Lieber einfach.

## Aufbau

- `druckdatei.py` – Gramm je Werkzeug aus `.gcode`/`.bgcode`, stückweise.
- `meldungen.py` – UDP-Meldungen des Druckers (`mmu_comm`) auswerten.
- `verfolgung.py` – laufenden Druck verfolgen, Ende erkennen, abrechnen.
  `neuer_bedarf` sagt beim Druckstart, was der Druck aus welchem gemeldeten
  Slot braucht, jeden Slot einmal je Druck (`geprueft`).
- `lager.py` – Bestand der Seite: Sorten, Rollen, letzte Drucke, alle
  Befehle und das Abziehen. Regeln wie in der Android-App „Filament-Regal“
  (Vorgaben 1000/800/500/150/0 g, Grenzen 650/250 g, nie besser, „Leer“ und
  „Nachschub nötig“ nie von selbst; im Speicher heißt der Status `nachkaufen`). Wer hier etwas ändert, ändert es auch dort.
  `abgleichen` übernimmt Änderungen der App feldweise und nachsichtig: Was nicht
  passt, wird übergangen, sonst hinge die App für immer fest. Nummern ab 10^12
  kommen aus der App.
  Ein `kommentar` je Sorte, bewusst keiner je Rolle und keine Sterne. `notizen`
  bleibt eine leere Liste: Build 18 der App bricht ohne sie ab und schickt noch
  einzelne Notizen, `_notiz_anhaengen` macht daraus Zeilen im Kommentar (genau
  wie `withNote` in der App).
  `zuerst`/`zuletzt` an der Rolle rechnet `_benutzt_nachfuehren` aus
  `verbrauch`. Was der Mensch einträgt, steht in `von_hand` und gilt vor;
  `zuletzt` nur bis zum nächsten Druck.
  Lagerorte: `orte`, an der Rolle `lager`; fehlt es, liegt sie im Regal. Die App
  (ab Build 20) zeigt sie und legt Rollen um, anlegen und umbenennen geht nur
  hier. Einen Ort, den es nicht gibt, übergeht `abgleichen`.
  Wiegen: `rolle_wiegen` zieht die leere Spule ab und merkt sie sich als
  `leergewicht` der Sorte, der Status bleibt. Ohne Wert gilt die Vorgabe des
  Herstellers aus `seite/leergewichte.js` (SpoolmanDB); die rechnen nur Seite und
  App, im Speicher steht dann nichts.
  Trocknen: `getrocknet` an der Rolle, `trocknen` = Monate je Material (Vorgabe
  PETG 3, fehlt = aus). Die Zeiten ändert nur die Seite, die App (ab Build 24)
  liest sie.
  Nur auf der Seite, nicht in der App (`fuer_app()` lässt sie weg): `von_hand`
  und der Link `datenbank` an der Sorte. Die Statistik (`verbrauch`, `fruehere`)
  bekommt die App seit 0.4.3 und zeigt sie nur an; Änderungen daran schickt sie nie.
  `fuer_orca()` liefert nur die belegten Slots, mit Rest und ob er geschätzt ist. `verbrauch` wird nach jeder Änderung aus
  den Drucken nachgeführt und bleibt, auch wenn Druck, Rolle oder Sorte weg
  sind. Geschätzte Startwerte sind bewusst nicht drin, viele Sorten standen
  damit gleichauf. Die Rangliste rechnen `rangliste` in `regeln.js` und
  `ranking` in der App gleich, die Drucke mit einer Farbe `druckeMit` und
  `printsWith` (Name und Uhrzeit nur, solange der Druck in `drucke` steht).
- `backup.py` – ZIP-Backup der App lesen.
  Diese fünf ohne HA-Import, getestet in `tests/`. Neue Logik gehört hierher,
  mit Test.
- `drucker.py` – PrusaLink: Anmeldung, Status, Auftrag, Datei.
- `anlage.py` – Verbindung zu HA: Abfrage, UDP-Port, Speicher.
- `warnung.py` – Meldung, wenn eine Rolle nicht reicht (`Lager.reicht_nicht`,
  gleiche Regel wie im Orca-Plugin). Geht an das Handy aus den Einstellungen
  (`handy`, eine `notify`-Entity der HA-App), sonst in die Benachrichtigungen.
  Nur melden, nie pausieren.
- `app.py` – Zugang für die Android-App und OrcaSlicer: Schlüssel je Gegenstelle
  (nur Prüfsumme gespeichert), `POST /api/filamentverbrauch/app/abgleich`, Fotos
  holen und schicken, `GET /api/filamentverbrauch/orca/slots`. Ein Schlüssel hat
  eine `art` („app“ oder „orca“) und öffnet nur seine eigenen Adressen. Für Orca
  gilt die interne Adresse ohne Cloud. Prüft den Schlüssel selbst, ohne Anmeldung bei HA. Ein falscher
  Schlüssel darf keinen fehlgeschlagenen Anmeldeversuch auslösen.
- `fotos.py` – Fotos verkleinern und ablegen (Pillow), Namen prüfen.
- `bestand.py` – ein `Lager` je HA mit Speicher (`filamentverbrauch.bestand`),
  Fotos und Zuhörern. Bleibt beim Entfernen der Integration liegen.
- `seite.py` – Panel `/filament`, statische Dateien, Foto-Adresse,
  WebSocket-Befehle `filamentverbrauch/…`. Einspielen nur für Administratoren.
- `seite/` – Oberfläche ohne Build-Schritt: `panel.js` (Verbindung zu HA),
  `filament-seite.js` (Ansichten), `regeln.js` (Rechnen und Sortieren),
  `leergewichte.js` (Gramm der leeren Spulen, gleiche Tabelle wie
  `EmptyWeights.kt` der App), `lit.js` (Lit gebündelt), Schriften. Die Adresse enthält die Version, deshalb nach
  jeder Änderung die Version erhöhen, sonst zeigen Browser den alten Stand.
- `tests/abgleich-beispiel.json` – was App und Integration austauschen. Liegt
  gleich im Repo der App, Änderungen am Format immer auf beiden Seiten.
- `tests_ha/nachbau.py` – nachgebauter Drucker für die Tests gegen echtes HA.

## Was man über den Drucker wissen muss (Firmware 8.0.0, Quelltext)

- Auftragsnummer (`job.id`) steigt mit jedem Druckstart und bleibt nach einem
  Stromausfall gleich. Lädt man auf dem Fertig-Bildschirm Filament, meldet der
  Drucker kurz wieder „PRINTING“ mit der alten Nummer.
- `job` gibt es nur bei PRINTING, PAUSED und ATTENTION. Nach einem Abbruch
  kommt STOPPED oder gleich IDLE.
- Über Prusa Connect gesendete Dateien liegen bis zum Druckende als
  `<Datei>/p` auf dem Stick; während der Übertragung hat der Status ein Feld
  `transfer`.
- Digest-Anmeldung ohne `qop`; mit `algorithm` im Kopf lehnt die Firmware ab.
- Höchstens drei Verbindungen gleichzeitig, kein Teilabruf (`Range`).
- `mmu_comm` ist ab Werk aus und nach jedem Einschalten wieder aus
  (`M331 mmu_comm` im Start-G-Code). `>T1*…` = Slot 2 laden.
- PrusaLink selbst nennt den Slot nicht.

## Tests

    python3 -m unittest discover -s tests -v
    pip install pytest-homeassistant pyprusalink && pytest

Die zweite Zeile braucht das Python, das die HA-Version verlangt (2026.12:
Python 3.14, z. B. über `uv python install 3.14`).

## Ablauf einer Änderung (geht komplett aus einem Claude-Chat)

1. Code ändern, Tests ergänzen und laufen lassen.
2. Version hochzählen in `custom_components/filamentverbrauch/manifest.json`,
   in kleinen Schritten (0.4.0 → 0.4.1).
3. README: „**Stand:** Version X.Y.Z“ anpassen und unter „Versionen“ oben einen
   Eintrag `- **X.Y.Z** (TT.MM.JJJJ): Was sich geändert hat.` ergänzen. Dieser
   Text wird zum Release-Text.
4. Commit auf `main`, Nachricht `X.Y.Z: Kurzbeschreibung`, mit
   `Co-Authored-By`-Zeile. Erst pushen, wenn der Besitzer zugestimmt hat.
5. Nach dem Push auf `main` legt `.github/workflows/release.yml` Tag und
   Release `vX.Y.Z` selbst an (nur wenn es die Version noch nicht gibt; vorher
   laufen die Tests aus `tests/`). Keinen Tag pushen und kein Release per API
   anlegen: beides ist aus Chat-Sitzungen gesperrt.
6. Prüfen: `gh api repos/Efka00/ha-filamentverbrauch/releases --jq '.[0].tag_name'`
   (nur REST, GraphQL ist gesperrt).
7. Installieren und HA neu starten nur mit OK des Besitzers. Backups macht er
   selbst über einen Proxmox-Snapshot.

## Geplant

Jeder Schritt erst nach dem Go des Besitzers.

1. Aktion „Rolle anlegen“, Slots und Nachkaufliste als Entities.
   (Rollen per Etikettfoto anlegen ist verworfen, 28.12.2026.)
