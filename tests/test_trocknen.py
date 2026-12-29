"""Wann eine Rolle zuletzt getrocknet wurde und nach wie vielen Monaten daran erinnert wird."""

from __future__ import annotations

from copy import deepcopy
import unittest

from _laden import modul
from test_statistik import bestand, rolle, sorte

lager = modul("lager")


def getrocknet(l, nummer):
    return next(r for r in l.daten["rollen"] if r["id"] == nummer)["getrocknet"]


class Getrocknet(unittest.TestCase):
    def test_eintragen_und_leeren(self):
        l = bestand()
        self.assertIsNone(getrocknet(l, 3))
        l.tun("rolle_daten", {"id": 3, "getrocknet": "2026-12-29"})
        self.assertEqual(("2026-12-29", None), (getrocknet(l, 3), getrocknet(l, 4)))
        l.tun("rolle_daten", {"id": 3, "getrocknet": None})
        self.assertIsNone(getrocknet(l, 3))

    def test_unpassendes(self):
        l = bestand()
        for tag in ("29.12.2026", "2026-02-30", 5, ""):
            with self.subTest(tag), self.assertRaises(lager.LagerFehler):
                l.tun("rolle_daten", {"id": 3, "getrocknet": tag})

    def test_neue_rolle_ist_nicht_getrocknet(self):
        l = bestand()
        self.assertIsNone(getrocknet(l, l.tun("rolle_neu", {"sorte": 1})))

    def test_update_ergaenzt_das_feld(self):
        alt = deepcopy(bestand().daten)
        for r in alt["rollen"]:
            r.pop("getrocknet", None)
        self.assertIsNone(getrocknet(lager.Lager(alt), 3))


class Frist(unittest.TestCase):
    def test_vorgabe_petg_drei_monate_sonst_aus(self):
        self.assertEqual({"PETG": 3}, bestand().daten["trocknen"])

    def test_aendern_und_ausschalten(self):
        l = bestand()
        l.tun("trocknen_frist", {"material": " Pla ", "monate": 6})
        self.assertEqual({"PETG": 3, "PLA": 6}, l.daten["trocknen"])
        l.tun("trocknen_frist", {"material": "petg", "monate": 0})
        self.assertEqual({"PLA": 6}, l.daten["trocknen"])
        l.tun("trocknen_frist", {"material": "petg", "monate": 0})
        self.assertEqual({"PLA": 6}, lager.Lager(deepcopy(l.daten)).daten["trocknen"], "aus bleibt aus nach einem Neustart")

    def test_update_beginnt_mit_der_vorgabe(self):
        alt = deepcopy(bestand().daten)
        del alt["trocknen"]
        self.assertEqual({"PETG": 3}, lager.Lager(alt).daten["trocknen"])

    def test_unpassendes(self):
        l = bestand()
        for angaben in ({"material": "", "monate": 3}, {"material": "x" * 41, "monate": 3}, {"material": 5, "monate": 3},
                        {"material": "PETG", "monate": -1}, {"material": "PETG", "monate": 25}, {"material": "PETG", "monate": 1.5}, {"material": "PETG", "monate": None}):
            with self.subTest(angaben), self.assertRaises(lager.LagerFehler):
                l.tun("trocknen_frist", angaben)
        self.assertEqual({"PETG": 3}, l.daten["trocknen"])


class AppUndBackup(unittest.TestCase):
    def test_app_traegt_trocknen_und_leergewicht_ein(self):
        l = bestand()
        l.abgleichen({"geaendert": {"rollen": [{"id": 3, "getrocknet": "2026-12-29"}, {"id": 4, "getrocknet": "gestern"}], "sorten": [{"id": 1, "leergewicht": 189}, {"id": 2, "leergewicht": "viel"}]}})
        self.assertEqual(("2026-12-29", None), (getrocknet(l, 3), getrocknet(l, 4)))
        self.assertEqual([189, None], [s["leergewicht"] for s in l.fuer_app()["sorten"]])
        self.assertEqual({"PETG": 3}, l.fuer_app()["trocknen"])

    def test_aeltere_app_kennt_beides_nicht_und_aendert_nichts(self):
        l = bestand()
        l.tun("rolle_daten", {"id": 3, "getrocknet": "2026-12-29"})
        l.tun("sorte_speichern", {"sorte": {"id": 1, "leergewicht": 189}})
        l.abgleichen({"neu": {"rollen": [{"id": 1798450000000001, "sorte": 1, "status": "voll"}]}, "geaendert": {"rollen": [{"id": 3, "rest": 500}], "sorten": [{"id": 1, "min_voll": 2}]}})
        self.assertEqual(("2026-12-29", None, 189), (getrocknet(l, 3), getrocknet(l, 1798450000000001), l.daten["sorten"][0]["leergewicht"]))

    def test_backup_ohne_die_angaben_laesst_sie_stehen(self):
        l = bestand()
        l.tun("rolle_daten", {"id": 3, "getrocknet": "2026-12-29"})
        l.tun("rolle_daten", {"id": 4, "getrocknet": "2026-12-01"})
        l.tun("sorte_speichern", {"sorte": {"id": 1, "leergewicht": 189}})
        l.tun("trocknen_frist", {"material": "PLA", "monate": 6})
        alte = [sorte(1, "Rot"), sorte(2, "Blau", leergewicht=250)]
        l.ersetzen({"sorten": alte, "rollen": [rolle(3, 1), {**rolle(4, 2), "getrocknet": "2026-12-24"}, rolle(9, 1)], "notizen": [], "drucke": [], "naechste": 10, "backup": 1})
        self.assertEqual(["2026-12-29", "2026-12-24", None], [getrocknet(l, n) for n in (3, 4, 9)])
        self.assertEqual([189, 250], [s["leergewicht"] for s in l.daten["sorten"]])
        self.assertEqual({"PETG": 3, "PLA": 6}, l.daten["trocknen"])


if __name__ == "__main__":
    unittest.main()
