# Filamentverbrauch

Custom Integration für [Home Assistant](https://www.home-assistant.io/): zeigt nach jedem Druck, wie viel Gramm Filament aus welchem MMU-Slot verbraucht wurden, und verwaltet auf einer eigenen Seite deine Filamentrollen.

> **Stand:** Version 0.4.6. Der Verbrauch ist an einem echten MK4S mit MMU3 (Firmware 8.0.0) mit einem einfarbigen Druck geprüft. Die Seite „Filament“ und der Abgleich mit der App sind in Home Assistant 2026.12 mit einem nachgebauten Drucker geprüft. Die Oberfläche ist nur auf Deutsch.

---

## Inhalt

- [Was die Integration kann](#was-die-integration-kann)
- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Einrichtung](#einrichtung)
- [Entities](#entities)
- [Seite „Filament“](#seite-filament)
- [So wird gerechnet](#so-wird-gerechnet)
- [Bekannte Grenzen](#bekannte-grenzen)
- [Entwicklung](#entwicklung)
- [Versionen](#versionen)

---

## Was die Integration kann

- **Gramm je Druck:** steht in jeder Druckdatei. Home Assistant liest die Datei während des Drucks einmal vom Drucker, `.gcode` (OrcaSlicer, PrusaSlicer) und `.bgcode` (PrusaSlicer).
- **Echter Slot:** Wählst du beim Druckstart am Drucker einen anderen Slot als im Slicer, zählt der Slot, aus dem wirklich gedruckt wurde. Der Drucker meldet das selbst.
- **Abbrüche** zählen anteilig nach Fortschritt. Wer schon beim Heizen abbricht, hat nichts verbraucht.
- **Jeder Druck zählt einmal**, auch wenn dieselbe Datei mehrmals gedruckt wird oder der Drucker einen alten Auftrag kurz noch einmal meldet.
- **Eigene Seite „Filament“:** Sorten und Rollen mit Fotos, Slots, Lagerorte, Nachkaufliste, die letzten Drucke und eine Statistik. Der Verbrauch wird gleich von der Rolle im Slot abgezogen.
- **Meldung beim Druckstart:** Reicht die Rolle im Slot nicht für den Druck, kommt eine Nachricht aufs Handy.
- **Slots in OrcaSlicer:** Ein Plugin holt Farbe und Material der fünf Slots von hier und warnt nach dem Slicen, wenn eine Rolle nicht reicht.
- **Nur lesend am Drucker:** Die Integration ändert nichts am Drucker und steuert ihn nicht.

---

## Voraussetzungen

- Home Assistant mit Marketplace (ab 2026.11) oder HACS.
- Prusa-Drucker mit Buddy-Firmware (z. B. MK4S), in Home Assistant über die Integration **PrusaLink** eingerichtet. Adresse und Passwort werden von dort übernommen.
- Für den echten Slot: MMU3 und eine Firmware mit dem Menü „Metrics & Log“ (nachgelesen im Quelltext von 8.0.0).

---

## Installation

1. In Home Assistant den **Marketplace** öffnen (Einstellungen → Marketplace; bei älteren Versionen HACS).
2. Dieses Repository als benutzerdefiniertes Repository hinzufügen: `https://github.com/Efka00/ha-filamentverbrauch`, Kategorie **Integration**.
3. „Filamentverbrauch“ installieren und Home Assistant neu starten.
4. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Filamentverbrauch*, Drucker wählen, Port auf 8514 lassen.

---

## Einrichtung

Ohne die nächsten beiden Schritte funktioniert die Integration auch, nimmt dann aber den Slot aus der Druckdatei.

### Am Drucker: Meldungen einschalten

*Einstellungen → Netzwerk → Metrics & Log*:

| Eintrag | Wert |
|---|---|
| Host | IP-Adresse von Home Assistant |
| Metrics Port | 8514 (wie in der Integration) |
| Kennzahlen aktivieren | ein |

Der Drucker schickt jetzt laufend Messwerte an Home Assistant. Der Sensor **Slot-Meldung** wechselt nach ein paar Sekunden von „keine“ auf „ohne Slots“.

### Im Slicer: eine Zeile im Start-G-Code

Die Slot-Wechsel der MMU sind in der Firmware ab Werk ausgeschaltet, und zwar nach jedem Einschalten wieder. Diese Zeile schaltet sie beim Druckstart ein. Sie gehört als **erste Zeile** in den Start-G-Code des Druckers, genau so und ohne Kommentar dahinter:

```gcode
M331 mmu_comm
```

In OrcaSlicer: Druckerprofil → **Maschinen G-Code** → **Maschinen Start G-Code**. Danach neu slicen. Beim nächsten Druck steht **Slot-Meldung** auf „aktiv“.

Dateien ohne diese Zeile gehen auch. Der Slot kommt dann an, solange der Drucker seit einer Datei mit der Zeile nicht aus war.

### Meldung, wenn eine Rolle nicht reicht

Kurz nach dem Druckstart vergleicht die Integration die Gramm aus der Druckdatei mit dem Rest der Rolle im Slot. Reicht sie nicht, kommt eine Nachricht: „Slot 3 (Orange) braucht 412 g, es sind noch 389 g da.“ Der Druck läuft weiter.

Das Handy wählst du beim Einrichten oder später unter *Einstellungen → Geräte & Dienste → Filamentverbrauch → Neu konfigurieren*, Feld **Handy für Warnungen**. Zur Wahl stehen Geräte mit der Home-Assistant-App. Ohne Handy steht die Nachricht in Home Assistant unter „Benachrichtigungen“.

- Verglichen wird der Slot, aus dem wirklich gedruckt wird. Dafür müssen die beiden Schritte oben eingerichtet sein, ohne gemeldeten Slot kommt nichts.
- „ca.“ heißt: Die Restmenge ist nur aus dem Status geschätzt.
- Je Slot kommt höchstens eine Meldung pro Druck.

---

## Entities

Alle am Gerät „Filamentverbrauch“.

| Entity | Bedeutung |
|---|---|
| **Letzter Druck** | Klartext, z. B. „28,4 g aus Slot 4“. „(laut Datei)“ heißt: Der Drucker hat keinen Slot gemeldet, es gilt der aus dem Slicer. |
| **Letzte Menge** | Gramm des letzten Drucks als Zahl. |
| **Aktiver Slot** | Slot, dessen Filament gerade geladen ist, sonst „keiner“. Unbekannt, solange der Drucker keine Slots meldet. |
| **Slot-Meldung** (Diagnose) | „keine“, „ohne Slots“ oder „aktiv“. Hilft beim Einrichten. |
| **Druck beendet** (Ereignis) | Nach jedem Druck `fertig` oder `abgebrochen`, für Automationen. |

**Letzter Druck** und **Druck beendet** haben diese Attribute:

| Attribut | Bedeutung |
|---|---|
| `datei` | Dateiname |
| `ergebnis` | `fertig` oder `abgebrochen` (beim Ereignis als `event_type`) |
| `fortschritt` | Prozent am Ende |
| `gramm` | Summe, leer = unbekannt |
| `slots` | Liste mit `slot` und `gramm` |
| `zuordnung` | `gemeldet` = echter Slot, `datei` = Slot aus dem Slicer, `unklar` = Drucker und Datei passen nicht zusammen |
| `beginn`, `ende`, `nummer` | Zeiten und Auftragsnummer des Druckers |
| `verlauf` | Nur am Sensor: die letzten 20 Drucke |

---

## Seite „Filament“

Nach der Einrichtung steht „Filament“ in der Seitenleiste, am PC und in der Home-Assistant-App. Alle angemeldeten Nutzer können sie benutzen.

| Reiter | Was dort geht |
|---|---|
| **Bestand** | Alle Sorten mit Foto, Restmenge und Rollen. Suchen, filtern, sortieren (auch nach Farbe), bearbeiten, ein Kommentar je Sorte. Sorten mit mehreren Rollen klappen auf. |
| **Slots** | Belegung der fünf MMU-Slots. Am PC eine Rolle auf den Slot ziehen, am Handy den Slot antippen. Darunter liegen die übrigen Rollen nach Lagerort. |
| **Nachkaufen** | Leere und fast leere Sorten und alles unter dem Mindestbestand, mit Kauflink. |
| **Drucke** | Die letzten Drucke mit abgezogener Menge. Zurücknehmen oder einer anderen Rolle zuordnen geht hier. Eine Farbe antippen zeigt alle Drucke damit. |
| **Statistik** | Welche Sorte oder welchen Farbton du am meisten nimmst, insgesamt, in 12 Monaten oder in 30 Tagen. Antippen zeigt die Drucke damit. |

- **Abziehen:** Nach jedem Druck sinkt die Restmenge der Rolle im Slot, der Status passt sich an. „Leer“ und „Nachschub nötig“ setzt nur du. Fehlt der Slot oder liegt dort keine Rolle, fragt der Reiter „Drucke“ nach.
- **Daten je Rolle:** angelegt, zuerst und zuletzt benutzt. „Zuerst“ und „zuletzt“ kommen aus den Drucken und lassen sich ändern. „Zuletzt“ von Hand gilt bis zum nächsten Druck mit der Rolle, ein geleertes Feld kommt wieder aus den Drucken.
- **Wiegen:** Rolle samt Spule auf die Waage, Gramm eintragen, fertig: Das Gewicht der leeren Spule wird abgezogen. Für viele Hersteller ist es schon hinterlegt. Bei mehreren Spulen (z. B. Pappe und Kunststoff) wählst du die passende, und jeden Wert kannst du ändern. Die Sorte merkt ihn sich. Der Status bleibt, wie er ist.
- **Trocknen:** „Heute getrocknet“ merkt sich den Tag an der Rolle. Ist die Zeit um, steht bei ihr „Trocknen fällig“ und in der Liste ein Tropfen. Die Zeit stellst du je Material über den Knopf „Trocknen“ ein, unten im Reiter „Bestand“. Vorgabe: PETG nach 3 Monaten, alles andere aus. Rollen ohne Datum bekommen keinen Hinweis.
- **„ca.“** vor einer Menge heißt: Es ist nur der Status bekannt, die Gramm sind daraus geschätzt.
- **Rückgängig** nimmt die letzte Änderung zurück.
- **Lagerorte:** „Regal“ ist immer da. Weitere Orte (z. B. Keller oder Trockenbox) legst du über den Knopf „Lagerorte“ an, unten im Reiter „Bestand“ oder im Reiter „Slots“. Dort lassen sie sich auch umbenennen und entfernen; Rollen aus einem entfernten Ort liegen danach im Regal. Kommt eine Rolle aus dem Drucker, liegt sie wieder an ihrem Ort.
- **Datenbank:** Der Knopf auf der Seite einer Sorte öffnet ihren Eintrag in der [Open Filament Database](https://openfilamentdatabase.org). Den Link trägst du beim Bearbeiten der Sorte ein, ohne Link öffnet sich die Liste der Hersteller.
- **Statistik:** Gezählt wird, was nach Drucken abgezogen wurde. Zurückgenommene Drucke zählen nicht, gelöschte Rollen und Sorten zählen weiter mit. In der Liste der Drucke mit einer Farbe zählen bei mehrfarbigen Drucken nur deren Gramm. Namen gibt es von den letzten 100 Drucken, davor nur Datum und Gramm.
- **Backup einspielen:** Unten im Reiter „Bestand“ lässt sich ein ZIP-Backup der Android-App „Filament-Regal“ einspielen, mit Fotos, Kommentaren und Slots. Es ersetzt den ganzen Bestand der Seite. Das dürfen nur Administratoren.
- **App verbinden:** siehe nächster Abschnitt.
- **Daten:** Der Bestand liegt in Home Assistant unter `.storage/filamentverbrauch.bestand`, die Fotos im Ordner `filamentverbrauch/fotos` neben der Konfiguration. Beides ist in den Backups von Home Assistant enthalten. Wird die Integration entfernt, bleiben die Daten liegen.

### Android-App „Filament-Regal“ verbinden

App und Seite haben danach denselben Bestand. Die App behält eine Kopie und geht auch ohne Netz.

1. Home Assistant muss von außen über https erreichbar sein, zum Beispiel mit dem Fernzugriff von Home Assistant Cloud.
2. Die Seite „Filament“ auf dem Handy öffnen, auf dem die App installiert ist. Unten im Reiter „Bestand“ auf **App verbinden** tippen, dann auf **In der App öffnen**. Das dürfen nur Administratoren.
3. In der App bestätigen und wählen, welcher Bestand gilt.

- Die App bekommt einen eigenen Schlüssel. Er gilt nur für den Bestand dieser Seite und öffnet sonst nichts in Home Assistant. Gespeichert ist hier nur seine Prüfsumme.
- Ein Code gilt eine Stunde und für eine App. **Trennen** im selben Fenster sperrt eine App sofort.
- Haben beide Seiten etwas geändert, zählt jede Angabe für sich. Bei derselben Angabe gilt der Wert der App.
- Der Verbrauch wird nur hier abgezogen, nicht noch einmal in der App.
- Kommentar und Daten je Rolle zeigt die App ab Build 19. Erst diese Integration aktualisieren, dann die App. Notizen aus Build 18 landen im Kommentar.
- Lagerorte zeigt die App ab Build 20. Rollen lassen sich dort umlegen, anlegen und umbenennen gehen nur hier.
- Wiegen und Trocknen gehen in der App ab Build 24. Auch hier erst diese Integration aktualisieren, dann die App. Die Zeiten fürs Trocknen stellst du nur hier ein.

### OrcaSlicer verbinden

OrcaSlicer (ab Version 2.5) übernimmt damit Farbe und Material der fünf Slots. Nach dem Slicen vergleicht es den Verbrauch mit dem Rest der Rollen: „Slot 3 (Orange) braucht 412 g, laut Home Assistant sind noch 389 g da.“ Das ist nur ein Hinweis, gedruckt wird trotzdem.

1. Das Plugin `filament_regal.py` in OrcaSlicer laden und als Drucker-Agent wählen. Es liegt beim Release der App „Filament-Regal“, die Schritte stehen in ihrer Anleitung.
2. Hier unten im Reiter „Bestand“ auf **OrcaSlicer verbinden** klicken und den Code kopieren. Das dürfen nur Administratoren.
3. In OrcaSlicer unter *Plugins → Filament-Regal → Konfiguration* einfügen und speichern. Fragt OrcaSlicer nach dem Netzwerkzugriff, auf „Ja“ klicken und danach noch einmal auf „Speichern“.

- Geht nur im eigenen Netz, OrcaSlicer nimmt die interne Adresse von Home Assistant.
- Der Schlüssel öffnet nur die Belegung der fünf Slots und kann nichts ändern. **Trennen** im selben Fenster sperrt ihn sofort.
- „ca.“ in der Warnung heißt: Die Restmenge ist nur aus dem Status geschätzt.

---

## So wird gerechnet

- **Fertiger Druck:** alle Gramm aus der Datei, mit Reinigungsturm.
- **Abbruch:** Gramm × Anteil. Die Prozente fürs Heizen und Vermessen am Anfang zählen nicht mit.
- **Einfarbiger Druck:** alles aus dem gemeldeten Slot. Ging es nach einer leeren Rolle mit einem anderen Slot weiter, wird nach Fortschritt geteilt.
- **Mehrfarbiger Druck mit geänderten Slots:** Die Reihenfolge, in der die Farben in der Datei zum ersten Mal drankommen, wird mit der Reihenfolge der gemeldeten Slots verglichen.
- **Datei:** Sie wird gleich nach dem Druckstart gelesen, langsam und nur einmal. Kommt sie noch über Prusa Connect herein, wartet die Integration bis zum Ende der Übertragung.
- **Druckende:** Der Drucker wird alle 15 Sekunden abgefragt. Ein laufender Druck übersteht einen Neustart von Home Assistant.

---

## Bekannte Grenzen

- Gezählt wird, was der Slicer berechnet hat. Der Spülstreifen am Druckanfang fehlt darin, das sind rund 0,2 g je Druck.
- Bei mehrfarbigen `.bgcode`-Dateien steht die Reihenfolge der Farben nicht am Dateianfang. Waren die Slots getauscht, steht `zuordnung` auf `unklar`; nur untereinander getauschte Slots fallen nicht auf.
- Steht im Filamentprofil des Slicers keine Dichte, enthält die Datei keine Gramm.
- Der Drucker schickt die Meldungen unverschlüsselt. Sie sollten im eigenen Netz bleiben.
- Es geht nur ein Drucker.
- Die Statistik zeigt die Android-App ab Build 22, ohne Verbindung mit dem Stand vom letzten Abgleich.
- Die Warnung in OrcaSlicer rechnet mit dem, was der Slicer meldet. Ob am Drucker später ein anderer Slot gewählt wird, weiß sie nicht. Das prüft erst die Meldung beim Druckstart.
- Mehrfarbige Drucke mit getauschten Slots: Solange die ersten gemeldeten Slots noch zur Datei passen, rechnet die Meldung beim Druckstart mit den Slots aus der Datei.

---

## Entwicklung

`druckdatei.py`, `meldungen.py`, `verfolgung.py`, `lager.py` und `backup.py` kommen ohne Home Assistant aus. Ihre Tests:

```bash
python3 -m unittest discover -s tests -v
```

Zweite Ebene gegen echtes Home Assistant, mit einem nachgebauten Drucker (`tests_ha/nachbau.py`):

```bash
pip install pytest-homeassistant pyprusalink
pytest
```

---

## Versionen

- **0.4.6** (01.01.2027): In der Statistik eine Farbe oder einen Farbton antippen zeigt alle Drucke damit, mit Datum und Gramm, im gewählten Zeitraum. Dasselbe geht im Reiter „Drucke“ mit einem Tipp auf die Farbe. Von der Liste führt „Zur Sorte“ weiter. Die Android-App kann das ab Build 25.
- **0.4.5** (29.12.2026): Rollen wiegen: Gewicht samt Spule eintragen, die leere Spule wird abgezogen. Das Leergewicht ist für viele Hersteller hinterlegt und je Sorte änderbar. „Heute getrocknet“ an jeder Rolle, mit Hinweis, wenn sie wieder in den Trockner sollte; die Zeit gilt je Material, vorgegeben sind 3 Monate für PETG. Die Android-App kann beides ab Build 24. Behoben: Ein eingespieltes Backup der App löscht Lagerorte und Statistik nicht mehr. Auf mittelbreiten Fenstern ragen die Rollen nicht mehr über den Rand.
- **0.4.4** (29.12.2026): Reicht die Rolle im Slot nicht für den Druck, kommt kurz nach dem Start eine Meldung. Das Handy dafür wählst du unter „Neu konfigurieren“, sonst steht sie in den Benachrichtigungen von Home Assistant. Der Status „Nachkaufen“ heißt jetzt „Nachschub nötig“, der Reiter „Nachkaufen“ bleibt. Behoben: Das Feld für die Restmenge springt beim Tippen nicht mehr auf den alten Wert zurück.
- **0.4.3** (28.12.2026): Die Android-App (ab Build 22) bekommt die Statistik und zeigt dieselben Zahlen wie die Seite, auch zu gelöschten Rollen und Sorten. Der Reiter „Regal“ heißt jetzt „Bestand“, „Regal“ ist nur noch der Lagerort.
- **0.4.2** (28.12.2026): OrcaSlicer holt sich die Belegung der Slots direkt von hier und warnt nach dem Slicen, wenn eine Rolle nicht reicht; einrichten auf der Seite „Filament“ unter „OrcaSlicer verbinden“. Lagerorte sind auch in der Android-App (ab Build 20) zu sehen und zu wählen. Neuer Knopf „Datenbank“ auf der Seite einer Sorte öffnet ihren Eintrag in der Open Filament Database. Beim Herunterfahren von Home Assistant steht keine Fehlermeldung mehr im Protokoll.
- **0.4.1** (28.12.2026): Im Regal klappen Sorten mit mehreren Rollen auf, die Rolle im Drucker ist hervorgehoben. Je Rolle steht dabei, wann sie angelegt, zuerst und zuletzt benutzt wurde; die Tage kommen aus den Drucken und lassen sich ändern. Ein Kommentar je Sorte ersetzt die Notizen. Vorhandene Notizen stehen mit Datum darin, die Sterne fallen weg.
- **0.4.0** (28.12.2026): Neuer Reiter „Statistik“ mit einer Rangliste der Sorten und Farbtöne nach verbrauchten Gramm. Eigene Lagerorte neben dem Regal: anlegen, umbenennen, entfernen, danach filtern und Rollen dorthin ziehen.
- **0.3.0** (28.12.2026): Die Android-App „Filament-Regal“ (ab Build 18) lässt sich verbinden und hat dann denselben Bestand wie die Seite, mit Fotos und den letzten Drucken. Einrichten auf der Seite „Filament“ unter „App verbinden“, mit eigenem Schlüssel je App.
- **0.2.0** (28.12.2026): Neue Seite „Filament“ in der Seitenleiste. Sorten und Rollen mit Fotos und Notizen, Slots zum Ziehen, Nachkaufliste und letzte Drucke. Der Verbrauch wird nach jedem Druck von der Rolle im Slot abgezogen. Backup der App „Filament-Regal“ einspielen, auch mit Fotos.
- **0.1.0** (27.12.2026): Erste Fassung. Gramm aus der Druckdatei (`.gcode` und `.bgcode`), echter MMU-Slot über die Netzwerkmeldungen des Druckers, Abbrüche anteilig, Ereignis nach jedem Druck.

## Lizenz

MIT. Mitgeliefert werden [Lit](https://lit.dev) (BSD-3-Clause) und die Schrift [IBM Plex](https://github.com/IBM/plex) (OFL 1.1), die Leergewichte der Spulen kommen aus der [SpoolmanDB](https://github.com/Donkie/SpoolmanDB) (MIT). Texte in `custom_components/filamentverbrauch/seite/LIZENZEN.txt`. Die Aufteilung der Seite ist von [Spoolman](https://github.com/Donkie/Spoolman) angeregt, Code daraus ist nicht enthalten.
