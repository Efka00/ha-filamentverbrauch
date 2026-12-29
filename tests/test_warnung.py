"""Reicht die Rolle? Was der laufende Druck braucht, verglichen mit dem Rest in den Slots."""

from __future__ import annotations

import json
import unittest

from _laden import modul
from test_statistik import bestand, rolle
from test_verfolgung import EINFARBIG, OHNE_REIHENFOLGE, ZWEIFARBIG, Ablauf

D = modul("druckdatei")
V = modul("verfolgung")


class Bedarf(unittest.TestCase):
    """EINFARBIG: 30 g mit Werkzeug 2. ZWEIFARBIG: erst 8 g mit Werkzeug 3, dann 12 g mit Werkzeug 1."""

    def setUp(self):
        self.a = Ablauf()
        self.a.druckt(7, 0)

    def neu(self, inhalt=EINFARBIG):
        return self.a.v.neuer_bedarf(inhalt)

    def test_erst_wenn_der_drucker_den_slot_gemeldet_hat(self):
        self.assertEqual({}, self.neu())
        self.a.laden(4)
        self.assertEqual({4: 30.0}, self.neu())

    def test_ohne_druck_nichts(self):
        self.assertEqual({}, Ablauf().v.neuer_bedarf(EINFARBIG))

    def test_jeden_slot_nur_einmal_auch_nach_einem_neustart(self):
        self.a.laden(4)
        self.neu()
        self.assertEqual({}, self.neu())
        b = Ablauf(V.Verfolger(json.loads(json.dumps(self.a.v.als_dict()))))
        b.druckt(7, 50)
        self.assertEqual({}, b.v.neuer_bedarf(EINFARBIG))

    def test_naechster_druck_zaehlt_neu(self):
        self.a.laden(4)
        self.neu()
        self.a.druckt(8, 0)
        self.a.laden(4)
        self.assertEqual({4: 30.0}, self.neu())

    def test_alte_antwort_zaehlt_nicht(self):
        """Beim Heizen wiederholt die MMU noch den Slot vom letzten Druck."""
        inhalt = D.Inhalt([0.0, 30.0], [1], 5)
        self.a.antwort(1)
        self.a.druckt(7, 5)
        self.assertEqual({}, self.neu(inhalt))
        self.a.druckt(7, 6)
        self.assertEqual({1: 30.0}, self.neu(inhalt), "Wird schon gedruckt, stimmt der Slot")

    def test_neue_rolle_nach_einer_leeren_braucht_nur_den_rest(self):
        self.a.laden(2)
        self.neu()
        self.a.druckt(7, 60)
        self.a.laden(None, 5)
        self.a.druckt(7, 70)
        self.assertEqual({5: 12.0}, {s: round(g, 2) for s, g in self.neu().items()})

    def test_mehrfarbig_wie_in_der_datei_gleich_alle(self):
        self.a.laden(3)
        self.assertEqual({1: 12.0, 3: 8.0}, self.neu(ZWEIFARBIG))
        self.a.laden(1)
        self.assertEqual({}, self.neu(ZWEIFARBIG))

    def test_mehrfarbig_mit_getauschten_slots_wenn_die_farbe_dran_ist(self):
        self.a.laden(5)
        self.assertEqual({5: 8.0}, self.neu(ZWEIFARBIG))
        self.a.laden(2)
        self.assertEqual({2: 12.0}, self.neu(ZWEIFARBIG))

    def test_mehr_slots_als_farben(self):
        self.a.laden(5, 2, 4)
        self.assertEqual({5: 8.0, 2: 12.0}, self.neu(ZWEIFARBIG))

    def test_reihenfolge_unbekannt(self):
        self.a.laden(3)
        self.assertEqual({1: 12.0, 3: 8.0}, self.neu(OHNE_REIHENFOLGE))
        b = Ablauf()
        b.druckt(7, 0)
        b.laden(5)
        self.assertEqual({}, b.v.neuer_bedarf(OHNE_REIHENFOLGE), "Slot 5 kommt in der Datei nicht vor")


class Reicht(unittest.TestCase):
    def test_nur_was_nicht_reicht(self):
        l = bestand(rolle(3, 1, rest=389, slot=3), rolle(4, 2, rest=700, slot=2))
        self.assertEqual(["Slot 3 (Rot) braucht 412 g, es sind noch 389 g da."], l.reicht_nicht({3: 411.6, 2: 699.8}))
        self.assertEqual([], l.reicht_nicht({3: 389.4}))

    def test_geschaetzter_rest_mit_ca(self):
        l = bestand(rolle(3, 1, status="fast_leer", rest=150, slot=1), rolle(4, 2, status="halb", rest=None, slot=2))
        self.assertEqual(["Slot 1 (Rot) braucht 151 g, es sind noch ca. 150 g da.",
                          "Slot 2 (Blau) braucht 600 g, es sind noch ca. 500 g da."], l.reicht_nicht({2: 600, 1: 151}))

    def test_freier_slot_oder_unbekannter_rest(self):
        l = bestand(rolle(3, 1, status="nachkaufen", rest=None, slot=1))
        self.assertEqual([], l.reicht_nicht({1: 900, 4: 900}))


if __name__ == "__main__":
    unittest.main()
