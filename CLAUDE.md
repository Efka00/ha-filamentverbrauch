# ha-filamentverbrauch – Hinweise für Claude

Custom Integration `filamentverbrauch` für Home Assistant, installiert über den
Marketplace (HACS). Zeigt nach jedem Druck, wie viel Gramm aus welchem
MMU-Slot verbraucht wurden. Sprache im Code, in der Oberfläche und im Chat:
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
  Diese drei ohne HA-Import, getestet in `tests/`. Neue Logik gehört hierher,
  mit Test.
- `drucker.py` – PrusaLink: Anmeldung, Status, Auftrag, Datei.
- `anlage.py` – Verbindung zu HA: Abfrage, UDP-Port, Speicher.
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
    pip install pytest-homeassistant-custom-component "habluetooth<10" && pytest

Die zweite Zeile braucht das Python, das die HA-Version verlangt (2026.12:
Python 3.14, z. B. über `uv python install 3.14`).

## Ablauf einer Änderung (geht komplett aus einem Claude-Chat)

1. Code ändern, Tests ergänzen und laufen lassen.
2. Version hochzählen in `custom_components/filamentverbrauch/manifest.json`.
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

Zweiter Schritt, wenn die Zahlen stimmen: Eine Automation reicht das Ereignis
„Druck beendet“ über die Companion-App an eine App auf dem Handy weiter, die
den Verbrauch von der Rolle im Slot abzieht. Fehlt der Slot oder ist er
`unklar`, fragt die App nach.
