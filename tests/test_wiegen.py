"""Wiegehilfe: Gewicht samt Spule minus Leergewicht ist die Restmenge. Das Leergewicht merkt sich die Sorte."""

from __future__ import annotations

from copy import deepcopy
import unittest

from _laden import modul
from test_statistik import bestand

lager = modul("lager")


def stand(l, nummer):
    r = next(r for r in l.daten["rollen"] if r["id"] == nummer)
    return r["status"], r["rest"]


class Wiegen(unittest.TestCase):
    def test_rest_ist_gewicht_ohne_spule(self):
        l = bestand()
        l.tun("rolle_wiegen", {"id": 3, "gewogen": 619, "leer": 189})
        self.assertEqual(430, stand(l, 3)[1])

    def test_leergewicht_bleibt_an_der_sorte(self):
        l = bestand()
        self.assertEqual([None, None], [s["leergewicht"] for s in l.daten["sorten"]])
        l.tun("rolle_wiegen", {"id": 3, "gewogen": 619, "leer": 189})
        self.assertEqual([189, None], [s["leergewicht"] for s in l.daten["sorten"]])

    def test_status_bleibt_wie_beim_eintragen_von_hand(self):
        l = bestand()
        l.tun("rolle_wiegen", {"id": 3, "gewogen": 619, "leer": 189})
        self.assertEqual("voll", stand(l, 3)[0])

    def test_leichter_als_die_leere_spule_ist_leer(self):
        l = bestand()
        l.tun("rolle_wiegen", {"id": 3, "gewogen": 185, "leer": 189})
        self.assertEqual(0, stand(l, 3)[1])

    def test_ein_schritt_zurueck_nimmt_beides_zurueck(self):
        l = bestand()
        vorher = deepcopy(l.daten)
        l.tun("rolle_wiegen", {"id": 3, "gewogen": 619, "leer": 189})
        l.rueckgaengig(l.marke)
        self.assertEqual(vorher, l.daten)

    def test_unpassendes_aendert_nichts(self):
        l = bestand()
        vorher = deepcopy(l.daten)
        for angaben in ({"gewogen": -1, "leer": 189}, {"gewogen": None, "leer": 189}, {"gewogen": "619", "leer": 189}, {"gewogen": 619.5, "leer": 189},
                        {"gewogen": 9000, "leer": 189}, {"gewogen": 619, "leer": None}, {"gewogen": 619, "leer": -5}, {"gewogen": 619, "leer": 5001},
                        {"gewogen": 619}, {"id": 999, "gewogen": 619, "leer": 189}):
            with self.subTest(angaben), self.assertRaises(lager.LagerFehler):
                l.tun("rolle_wiegen", {"id": 3, **angaben})
            self.assertEqual(vorher, l.daten)


class AnDerSorte(unittest.TestCase):
    def test_bearbeiten_und_wieder_leeren(self):
        l = bestand()
        for wert in (240, None):
            l.tun("sorte_speichern", {"sorte": {"id": 1, "leergewicht": wert}})
            self.assertEqual(wert, l.daten["sorten"][0]["leergewicht"])
        with self.assertRaises(lager.LagerFehler):
            l.tun("sorte_speichern", {"sorte": {"id": 1, "leergewicht": -1}})

    def test_update_ergaenzt_das_feld(self):
        alt = deepcopy(bestand().daten)
        for s in alt["sorten"]:
            del s["leergewicht"]
        self.assertEqual([None, None], [s["leergewicht"] for s in lager.Lager(alt).daten["sorten"]])


if __name__ == "__main__":
    unittest.main()
