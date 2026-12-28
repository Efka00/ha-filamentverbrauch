"""Lagerorte: anlegen, umbenennen, entfernen, Rollen hinlegen. „Regal“ gibt es immer."""

from __future__ import annotations

from copy import deepcopy
import unittest

from _laden import modul
from test_statistik import bestand, rolle, sorte

lager = modul("lager")


def wo(l, nummer):
    r = next(r for r in l.daten["rollen"] if r["id"] == nummer)
    return r["slot"], r.get("lager")


class Orte(unittest.TestCase):
    def setUp(self):
        self.l = bestand()
        self.keller = self.l.tun("ort_neu", {"name": " Keller "})
        self.box = self.l.tun("ort_neu", {"name": "Trockenbox"})

    def test_anlegen_umbenennen_entfernen(self):
        self.l.tun("ort_umbenennen", {"id": self.box, "name": "Box 1"})
        self.assertEqual([{"id": self.keller, "name": "Keller"}, {"id": self.box, "name": "Box 1"}], self.l.daten["orte"])
        self.l.tun("ort_umbenennen", {"id": self.box, "name": "box 1"})
        self.l.tun("ort_loeschen", {"id": self.keller})
        self.assertEqual(["box 1"], [o["name"] for o in self.l.daten["orte"]])
        self.l.rueckgaengig(self.l.marke)
        self.assertEqual(2, len(self.l.daten["orte"]))

    def test_unpassende_namen(self):
        vorher = deepcopy(self.l.daten)
        for name in ("", "  ", "x" * 41, 5, None, "keller", "REGAL", "Drucker", "slot 3"):
            for befehl, mehr in (("ort_neu", {}), ("ort_umbenennen", {"id": self.box})):
                with self.subTest(name=name, befehl=befehl), self.assertRaises(lager.LagerFehler):
                    self.l.tun(befehl, {"name": name, **mehr})
        for befehl, angaben in (("ort_loeschen", {"id": 999}), ("ort_umbenennen", {"id": 999, "name": "Neu"}), ("rolle_ort", {"id": 3, "slot": None, "lager": 999})):
            with self.subTest(befehl), self.assertRaises(lager.LagerFehler):
                self.l.tun(befehl, angaben)
        self.assertEqual(vorher, self.l.daten)

    def test_rolle_hinlegen_und_zurueck_ins_regal(self):
        self.l.tun("rolle_ort", {"id": 3, "slot": None, "lager": self.keller})
        self.assertEqual((None, self.keller), wo(self.l, 3))
        self.l.tun("rolle_ort", {"id": 3, "slot": None, "lager": None})
        self.assertEqual((None, None), wo(self.l, 3))

    def test_aus_dem_drucker_kommt_sie_an_ihren_ort(self):
        self.l.tun("rolle_ort", {"id": 3, "slot": None, "lager": self.keller})
        self.l.tun("rolle_ort", {"id": 3, "slot": 5})
        self.assertEqual((5, self.keller), wo(self.l, 3))
        self.l.tun("rolle_ort", {"id": 4, "slot": 5, "alte": "regal"})
        self.assertEqual((None, self.keller), wo(self.l, 3))

    def test_entfernter_ort_rollen_liegen_im_regal(self):
        self.l.tun("rolle_ort", {"id": 3, "slot": None, "lager": self.keller})
        self.l.tun("rolle_ort", {"id": 4, "slot": None, "lager": self.box})
        self.l.tun("ort_loeschen", {"id": self.keller})
        self.assertEqual(((None, None), (None, self.box)), (wo(self.l, 3), wo(self.l, 4)))

    def test_alte_app_und_backup_wissen_nichts_davon_und_aendern_nichts(self):
        self.l.tun("rolle_ort", {"id": 3, "slot": None, "lager": self.keller})
        self.l.abgleichen({"geaendert": {"rollen": [{"id": 3, "slot": 2}, {"id": 4, "slot": None}]}})
        self.assertEqual((2, self.keller), wo(self.l, 3))
        self.l.ersetzen({"sorten": [sorte(1, "Rot"), sorte(2, "Blau")], "rollen": [rolle(3, 1), rolle(4, 2), rolle(9, 1)], "notizen": [], "drucke": [], "naechste": 10, "backup": 1})
        self.assertEqual([(None, self.keller), (None, None), (None, None)], [wo(self.l, n) for n in (3, 4, 9)])
        self.assertEqual(2, len(self.l.daten["orte"]))

    def test_gleiche_nummer_andere_sorte_nach_dem_backup(self):
        self.l.tun("rolle_ort", {"id": 3, "slot": None, "lager": self.keller})
        self.l.ersetzen({"sorten": [sorte(2, "Blau")], "rollen": [rolle(3, 2)], "notizen": [], "drucke": [], "naechste": 10, "backup": 1})
        self.assertEqual((None, None), wo(self.l, 3))

    def test_es_gibt_eine_grenze(self):
        for i in range(lager.ORTE - 2):
            self.l.tun("ort_neu", {"name": f"Fach {i}"})
        with self.assertRaises(lager.LagerFehler):
            self.l.tun("ort_neu", {"name": "zu viel"})


if __name__ == "__main__":
    unittest.main()
