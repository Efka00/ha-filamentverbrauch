"""Aufträge verfolgen und abrechnen, ohne Home Assistant."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import unittest

from _laden import modul

D = modul("druckdatei")
M = modul("meldungen")
V = modul("verfolgung")

START = datetime(2027, 1, 2, 10, 0, tzinfo=timezone.utc)
EINFARBIG = D.Inhalt([0.0, 30.0], [1], 0)
OHNE_REIHENFOLGE = D.Inhalt([12.0, 0.0, 8.0])
ZWEIFARBIG = D.Inhalt([12.0, 0.0, 8.0], [2, 0], 0)


class Ablauf:
    """Spielt dem Verfolger einen Drucker vor, alle 15 Sekunden eine Abfrage."""

    def __init__(self, verfolger=None) -> None:
        self.v = verfolger or V.Verfolger()
        self.zeit = START
        self.beendet = []

    def status(self, zustand: str, nummer: int | None = None,
               prozent: float = 0, dauer: int = 0) -> None:
        self.zeit += timedelta(seconds=15)
        job = None if nummer is None else {
            "id": nummer, "progress": prozent, "time_printing": dauer}
        if (a := self.v.status(self.zeit, zustand, job)) is not None:
            self.beendet.append(a)

    def druckt(self, nummer: int, *prozente: float) -> None:
        for p in prozente:
            self.status("PRINTING", nummer, p)

    def laden(self, *slots: int | None) -> None:
        for s in slots:
            self.v.meldung(M.Meldung(M.BEFEHL, s))

    def antwort(self, *slots: int | None) -> None:
        for s in slots:
            self.v.meldung(M.Meldung(M.ANTWORT, s))

    def abrechnung(self, inhalt=EINFARBIG):
        return V.abrechnen(self.beendet[-1], inhalt)


class Ende(unittest.TestCase):
    def test_fertiger_druck(self):
        a = Ablauf()
        a.druckt(7, 0, 40, 99)
        a.status("FINISHED")
        self.assertEqual([(x.nummer, x.ergebnis) for x in a.beendet], [(7, V.FERTIG)])
        self.assertEqual(a.abrechnung().gramm, 30.0)
        self.assertIsNone(a.v.auftrag)

    def test_dieselbe_datei_zweimal(self):
        a = Ablauf()
        for nummer in (7, 8):
            a.druckt(nummer, 0, 99)
            a.status("FINISHED")
        self.assertEqual([x.nummer for x in a.beendet], [7, 8])

    def test_filament_laden_nach_dem_druck_zaehlt_nicht_noch_mal(self):
        """Lädt man auf dem Fertig-Bildschirm Filament, meldet der Drucker
        kurz wieder „druckt“, mit alter Nummer und 100 %."""
        a = Ablauf()
        a.druckt(7, 0, 99)
        a.status("FINISHED")
        a.druckt(7, 100, 100)
        a.status("FINISHED")
        a.status("IDLE")
        self.assertEqual(len(a.beendet), 1)

    def test_abbruch_wird_gemeldet(self):
        a = Ablauf()
        a.druckt(7, 0, 12)
        a.status("STOPPED")
        self.assertEqual(a.beendet[0].ergebnis, V.ABGEBROCHEN)
        self.assertAlmostEqual(a.abrechnung().gramm, 3.6)

    def test_abbruch_direkt_in_den_leerlauf(self):
        a = Ablauf()
        a.druckt(7, 0, 10)
        a.status("IDLE")
        self.assertEqual(a.beendet, [])
        a.status("IDLE")
        self.assertEqual(a.beendet[0].ergebnis, V.ABGEBROCHEN)

    def test_kurzer_leerlauf_beendet_nichts(self):
        """Direkt nach dem Einschalten steht der Drucker kurz auf „bereit“,
        bevor er einen Druck nach Stromausfall fortsetzt."""
        a = Ablauf()
        a.druckt(7, 0, 40)
        a.status("IDLE")
        a.status("PAUSED", 7, 40)
        a.druckt(7, 41)
        a.status("IDLE")
        a.druckt(7, 60)
        a.status("FINISHED")
        self.assertEqual([x.ergebnis for x in a.beendet], [V.FERTIG])

    def test_ende_verpasst(self):
        """Fertig-Bildschirm gleich weggedrückt."""
        a = Ablauf()
        a.druckt(7, 0, 99)
        a.status("IDLE")
        a.status("IDLE")
        self.assertEqual(a.beendet[0].ergebnis, V.FERTIG)

    def test_naechster_druck_ohne_pause(self):
        a = Ablauf()
        a.druckt(7, 0, 100)
        a.druckt(8, 0)
        self.assertEqual([(x.nummer, x.ergebnis) for x in a.beendet], [(7, V.FERTIG)])
        self.assertEqual(a.v.auftrag.nummer, 8)

    def test_rueckfrage_und_pause_beenden_nichts(self):
        a = Ablauf()
        a.druckt(7, 0, 30)
        for zustand in ("ATTENTION", "PAUSED"):
            a.status(zustand, 7, 30)
        for zustand in ("BUSY", "ERROR", "UNKNOWN"):
            a.status(zustand)
        a.druckt(7, 31)
        self.assertEqual(a.beendet, [])
        self.assertEqual(a.v.auftrag.nummer, 7)

    def test_rueckfrage_vor_dem_druck_ist_noch_kein_druck(self):
        a = Ablauf()
        a.status("ATTENTION", 7, 0)
        self.assertIsNone(a.v.auftrag)
        a.status("IDLE")
        a.druckt(7, 0)
        self.assertEqual(a.v.auftrag.nummer, 7)

    def test_fertig_ohne_gesehenen_druck(self):
        a = Ablauf()
        a.status("FINISHED")
        a.status("IDLE")
        self.assertEqual(a.beendet, [])

    def test_druckstart_aus_der_druckdauer(self):
        a = Ablauf()
        a.status("PRINTING", 7, 20, dauer=600)
        self.assertEqual(datetime.fromisoformat(a.v.auftrag.beginn),
                         a.zeit - timedelta(seconds=600))

    def test_fortschritt_geht_nicht_zurueck(self):
        a = Ablauf()
        a.druckt(7, 50, 0)
        self.assertEqual(a.v.auftrag.fortschritt, 50)


class Abrechnung(unittest.TestCase):
    def fertig(self, inhalt, *slots, **mehr):
        a = Ablauf()
        a.druckt(7, 0)
        a.laden(*slots)
        a.druckt(7, 50, 99)
        a.status("FINISHED")
        return a.abrechnung(inhalt)

    def test_echter_slot_statt_slot_aus_dem_slicer(self):
        d = self.fertig(EINFARBIG, 4)
        self.assertEqual((d.slots, d.zuordnung), ({4: 30.0}, V.GEMELDET))

    def test_ohne_meldung_gilt_der_slot_aus_der_datei(self):
        d = self.fertig(EINFARBIG)
        self.assertEqual((d.slots, d.zuordnung), ({2: 30.0}, V.AUS_DATEI))

    def test_entladen_am_ende_aendert_nichts(self):
        self.assertEqual(self.fertig(EINFARBIG, None, 4, None).slots, {4: 30.0})

    def test_mehrfarbig_wie_im_slicer(self):
        d = self.fertig(ZWEIFARBIG, 3, 1, 3, 1)
        self.assertEqual((d.slots, d.zuordnung), ({1: 12.0, 3: 8.0}, V.GEMELDET))

    def test_mehrfarbig_mit_getauschten_slots(self):
        """Datei beginnt mit Werkzeug 3 (8 g), gedruckt wurde aus Slot 5."""
        d = self.fertig(ZWEIFARBIG, 5, 3, 5)
        self.assertEqual((d.slots, d.zuordnung), ({5: 8.0, 3: 12.0}, V.GEMELDET))

    def test_mehrfarbig_getauscht_gleiche_slots(self):
        d = self.fertig(ZWEIFARBIG, 1, 3)
        self.assertEqual(d.slots, {1: 8.0, 3: 12.0})

    def test_mehrfarbig_ohne_reihenfolge(self):
        """In .bgcode steht die Reihenfolge nicht am Dateianfang."""
        d = self.fertig(OHNE_REIHENFOLGE, 3, 1)
        self.assertEqual((d.slots, d.zuordnung), ({1: 12.0, 3: 8.0}, V.GEMELDET))
        d = self.fertig(OHNE_REIHENFOLGE, 4, 1)
        self.assertEqual((d.slots, d.zuordnung), ({1: 12.0, 3: 8.0}, V.UNKLAR))

    def test_mehrfarbig_mit_zu_vielen_slots(self):
        self.assertEqual(self.fertig(ZWEIFARBIG, 3, 1, 5).zuordnung, V.UNKLAR)

    def test_rolle_leer_und_mit_anderem_slot_weiter(self):
        a = Ablauf()
        a.druckt(7, 0)
        a.laden(2)
        a.druckt(7, 30, 60)
        a.laden(None, 5)
        a.druckt(7, 80, 100)
        a.laden(None)
        a.status("FINISHED")
        d = a.abrechnung()
        self.assertEqual({s: round(g, 2) for s, g in d.slots.items()}, {2: 18.0, 5: 12.0})
        self.assertEqual(d.zuordnung, V.GEMELDET)

    def test_abbruch_beim_heizen_verbraucht_nichts(self):
        """Der Fortschritt läuft schon, Filament ist noch keins geladen."""
        a = Ablauf()
        a.druckt(7, 0)
        a.laden(None)
        a.druckt(7, 7)
        a.status("STOPPED")
        self.assertIsNone(a.abrechnung())

    def test_abbruch_beim_heizen_ohne_jeden_ladebefehl(self):
        """Der Drucker schickt MMU-Meldungen, geladen wurde aber nichts."""
        a = Ablauf()
        a.druckt(7, 0)
        a.v.mmu_meldet()
        a.druckt(7, 7)
        a.status("STOPPED")
        self.assertIsNone(a.abrechnung())

    def test_abbruch_bei_null_prozent(self):
        a = Ablauf()
        a.druckt(7, 0)
        a.status("IDLE")
        a.status("IDLE")
        self.assertIsNone(a.abrechnung())

    def test_heizen_zaehlt_beim_abbruch_nicht_mit(self):
        """Laut Datei wird erst bei 20 % Filament geladen: 60 % Fortschritt
        sind dann die Hälfte des Filaments."""
        a = Ablauf()
        a.druckt(7, 0, 60)
        a.status("STOPPED")
        self.assertAlmostEqual(a.abrechnung(D.Inhalt([10.0], [0], 20)).gramm, 5.0)

    def test_heizen_laut_meldung(self):
        """Steht es nicht in der Datei, zählt der Zeitpunkt des Ladebefehls."""
        a = Ablauf()
        a.druckt(7, 0, 20)
        a.laden(1)
        a.druckt(7, 60)
        a.status("STOPPED")
        self.assertAlmostEqual(a.abrechnung(D.Inhalt([10.0])).gramm, 5.0)

    def test_abbruch_vor_der_zweiten_farbe(self):
        a = Ablauf()
        a.druckt(7, 0)
        a.laden(3)
        a.druckt(7, 50)
        a.status("STOPPED")
        d = a.abrechnung(ZWEIFARBIG)
        self.assertEqual((d.slots, d.zuordnung), ({3: 4.0}, V.GEMELDET))

    def test_gramm_unbekannt(self):
        a = Ablauf()
        a.druckt(7, 0)
        a.laden(4)
        a.druckt(7, 99)
        a.status("FINISHED")
        d = a.abrechnung(None)
        self.assertEqual((d.gramm, d.slots, d.ergebnis), (None, {4: None}, V.FERTIG))


class Slot(unittest.TestCase):
    def test_gerade_geladener_slot(self):
        a = Ablauf()
        self.assertIsNone(a.v.slot)
        a.laden(4)
        self.assertEqual(a.v.slot, 4)
        a.antwort(4)
        a.laden(None)
        self.assertIsNone(a.v.slot)

    def test_antwort_reicht_wenn_der_befehl_verpasst_wurde(self):
        """HA startet mitten im Druck neu: Die MMU wiederholt den Slot."""
        a = Ablauf()
        a.druckt(7, 40)
        a.antwort(4, 4, 4)
        a.druckt(7, 99)
        a.status("FINISHED")
        self.assertEqual(a.abrechnung().slots, {4: 30.0})

    def test_alte_antwort_zaehlt_nicht_wenn_ein_befehl_kommt(self):
        """Am Anfang wiederholt die MMU noch den Slot vom letzten Druck."""
        a = Ablauf()
        a.druckt(7, 0)
        a.antwort(1, 1)
        a.druckt(7, 5)
        a.laden(4)
        a.antwort(4, 4)
        a.druckt(7, 99)
        a.status("FINISHED")
        self.assertEqual(a.abrechnung().slots, {4: 30.0})

    def test_verspaetete_antwort_nach_dem_befehl(self):
        """UDP-Pakete können sich überholen."""
        a = Ablauf()
        a.druckt(7, 0)
        a.laden(4)
        a.antwort(1)
        a.druckt(7, 99)
        a.status("FINISHED")
        self.assertEqual(a.abrechnung().slots, {4: 30.0})

    def test_meldung_ohne_druck_wird_nicht_mitgezaehlt(self):
        a = Ablauf()
        a.laden(1, None)
        a.druckt(7, 0)
        a.laden(4)
        a.druckt(7, 99)
        a.status("FINISHED")
        self.assertEqual(a.abrechnung().slots, {4: 30.0})


class Neustart(unittest.TestCase):
    def test_druck_ueberlebt_neustart(self):
        a = Ablauf()
        a.druckt(7, 0)
        a.v.datei(7, "vase.gcode", "/usb/VASE~1.GCO")
        a.laden(4)
        a.druckt(7, 40)
        gespeichert = json.loads(json.dumps(a.v.als_dict()))
        b = Ablauf(V.Verfolger(gespeichert))
        b.druckt(7, 60, 99)
        b.status("FINISHED")
        d = b.abrechnung()
        self.assertEqual((d.datei, d.slots, d.zuordnung),
                         ("vase.gcode", {4: 30.0}, V.GEMELDET))

    def test_neustart_zwischen_zwei_rollen(self):
        a = Ablauf()
        a.druckt(7, 0)
        a.laden(2)
        a.druckt(7, 60)
        a.laden(None)
        b = Ablauf(V.Verfolger(json.loads(json.dumps(a.v.als_dict()))))
        b.druckt(7, 60)
        b.laden(5)
        b.druckt(7, 100)
        b.status("FINISHED")
        slots = b.abrechnung().slots
        self.assertEqual({s: round(g, 2) for s, g in slots.items()}, {2: 18.0, 5: 12.0})

    def test_waehrend_des_neustarts_fertig(self):
        a = Ablauf()
        a.druckt(7, 0, 80)
        b = Ablauf(V.Verfolger(a.v.als_dict()))
        b.status("FINISHED")
        self.assertEqual(b.beendet[0].ergebnis, V.FERTIG)

    def test_letzte_nummer_bleibt_bekannt(self):
        a = Ablauf()
        a.druckt(7, 0, 99)
        a.status("FINISHED")
        b = Ablauf(V.Verfolger(a.v.als_dict()))
        b.druckt(7, 100)
        self.assertIsNone(b.v.auftrag)

    def test_leerer_speicher(self):
        for leer in (None, {}):
            self.assertIsNone(V.Verfolger(leer).auftrag)


class Datei(unittest.TestCase):
    def test_nur_zum_laufenden_auftrag(self):
        a = Ablauf()
        self.assertFalse(a.v.datei(7, "a", "/usb/A"))
        a.druckt(7, 0)
        self.assertFalse(a.v.datei(6, "alt", "/usb/ALT"))
        self.assertTrue(a.v.datei(7, "a", "/usb/A"))
        self.assertEqual(a.v.auftrag.datei, "a")


class Text(unittest.TestCase):
    def druck(self, slots, zuordnung=None, ergebnis=None):
        gramm = [g for g in slots.values() if g is not None]
        return V.Druck(nummer=7, datei="vase.gcode", ergebnis=ergebnis or V.FERTIG,
                       fortschritt=100, beginn="", ende="",
                       gramm=sum(gramm) if gramm else None, slots=slots,
                       zuordnung=zuordnung or V.GEMELDET)

    def test_texte(self):
        for druck, text in (
            (self.druck({4: 28.44}), "28,4 g aus Slot 4"),
            (self.druck({1: 12.0, 3: 8.26}), "12,0 g aus Slot 1, 8,3 g aus Slot 3"),
            (self.druck({2: 5.0}, V.AUS_DATEI), "5,0 g aus Slot 2 (laut Datei)"),
            (self.druck({1: 5.0, 2: 6.0}, V.UNKLAR), "11,0 g, Slots unklar"),
            (self.druck({4: None}), "Gramm unbekannt, Slot 4"),
            (self.druck({}, V.AUS_DATEI), "Gramm unbekannt"),
        ):
            with self.subTest(text=text):
                self.assertEqual(druck.text(), text)

    def test_als_dict(self):
        d = self.druck({1: 12.0, 3: 8.256}).als_dict()
        self.assertEqual(d["slots"], [{"slot": 1, "gramm": 12.0}, {"slot": 3, "gramm": 8.26}])
        self.assertEqual(d["gramm"], 20.26)
        self.assertEqual(V.Druck.aus_dict(json.loads(json.dumps(d))).als_dict(), d)


if __name__ == "__main__":
    unittest.main()
