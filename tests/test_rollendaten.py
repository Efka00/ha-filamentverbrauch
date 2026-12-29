"""Wann eine Rolle angelegt, zuerst und zuletzt benutzt wurde: aus den Drucken, von Hand änderbar."""

from __future__ import annotations

from copy import deepcopy
import unittest

from _laden import modul
from test_statistik import bestand, druck, rolle, sorte

lager = modul("lager")


def wann(l, nummer):
    r = next(r for r in l.daten["rollen"] if r["id"] == nummer)
    return r["zuerst"], r["zuletzt"]


class AusDenDrucken(unittest.TestCase):
    def test_unbenutzt_bis_zum_ersten_druck(self):
        l = bestand()
        self.assertEqual((None, None), wann(l, 3))
        l.druck_eintragen(druck(1, (1, 60), tag="2026-12-20"))
        l.druck_eintragen(druck(2, (1, 60), tag="2026-12-28"))
        self.assertEqual(("2026-12-20", "2026-12-28"), wann(l, 3))
        self.assertEqual((None, None), wann(l, 4))

    def test_neue_rolle(self):
        l = bestand()
        self.assertEqual((None, None), wann(l, l.tun("rolle_neu", {"sorte": 1})))

    def test_zuruecknehmen_und_umbuchen(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60), tag="2026-12-20"))
        l.druck_eintragen(druck(2, (1, 60), tag="2026-12-28"))
        letzter = l.daten["drucke"][0]["id"]
        l.tun("teil_zuordnen", {"druck": letzter, "teil": 0, "rolle": 4})
        self.assertEqual((("2026-12-20",) * 2, ("2026-12-28",) * 2), (wann(l, 3), wann(l, 4)))
        l.tun("teil_nicht", {"druck": letzter, "teil": 0})
        self.assertEqual((None, None), wann(l, 4))
        l.rueckgaengig(l.marke)
        self.assertEqual(("2026-12-28",) * 2, wann(l, 4))

    def test_bleibt_wenn_der_druck_aus_der_liste_faellt(self):
        l = bestand()
        l.druck_eintragen(druck(0, (1, 1), tag="2026-01-01"))
        for i in range(lager.DRUCKE + 3):
            l.druck_eintragen(druck(i, (1, 1), tag="2026-12-28"))
        self.assertEqual(("2026-01-01", "2026-12-28"), wann(l, 3))

    def test_update_kennt_die_drucke_von_vorher(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60)))
        alt = deepcopy(l.daten)
        for r in alt["rollen"]:
            del r["zuerst"], r["zuletzt"]
        for v in alt["verbrauch"]:
            del v["rolle"]
        self.assertEqual(("2026-12-28",) * 2, wann(lager.Lager(alt), 3))


class VonHand(unittest.TestCase):
    def setUp(self):
        self.l = bestand()
        self.l.druck_eintragen(druck(1, (1, 60), tag="2026-12-20"))

    def test_zuerst_bleibt_wie_eingetragen(self):
        self.l.tun("rolle_daten", {"id": 3, "zuerst": "2026-11-05"})
        self.l.druck_eintragen(druck(2, (1, 60), tag="2026-12-28"))
        self.assertEqual(("2026-11-05", "2026-12-28"), wann(self.l, 3))

    def test_zuletzt_gilt_bis_zum_naechsten_druck(self):
        self.l.tun("rolle_daten", {"id": 3, "zuletzt": "2026-12-10"})
        self.assertEqual(("2026-12-20", "2026-12-10"), wann(self.l, 3))
        self.l.tun("rolle_status", {"id": 3, "status": "halb"})
        self.assertEqual("2026-12-10", wann(self.l, 3)[1])
        self.l.druck_eintragen(druck(2, (1, 60), tag="2026-12-28"))
        self.assertEqual("2026-12-28", wann(self.l, 3)[1])

    def test_aelterer_druck_nachtraeglich_zugeordnet(self):
        self.l.tun("rolle_daten", {"id": 4, "zuletzt": "2026-12-24"})
        self.l.tun("teil_zuordnen", {"druck": self.l.daten["drucke"][0]["id"], "teil": 0, "rolle": 4})
        self.assertEqual(("2026-12-20", "2026-12-24"), wann(self.l, 4))

    def test_leeren_heisst_wieder_aus_den_drucken(self):
        self.l.tun("rolle_daten", {"id": 3, "zuerst": "2026-11-05", "zuletzt": "2026-12-24"})
        self.l.tun("rolle_daten", {"id": 3, "zuerst": None, "zuletzt": None})
        self.assertEqual(("2026-12-20",) * 2, wann(self.l, 3))

    def test_angelegt(self):
        self.l.tun("rolle_daten", {"id": 3, "angelegt": 1790000000000})
        self.assertEqual(1790000000000, self.l.daten["rollen"][0]["angelegt"])

    def test_unpassendes(self):
        vorher = deepcopy(self.l.daten)
        for angaben in ({"zuerst": "28.12.2026"}, {"zuerst": "2026-02-30"}, {"zuletzt": "20261228"}, {"zuletzt": 5}, {"zuletzt": ""},
                        {"angelegt": None}, {"angelegt": "2026-12-28"}, {"status": "leer"}):
            with self.subTest(angaben), self.assertRaises(lager.LagerFehler):
                self.l.tun("rolle_daten", {"id": 3, **angaben})
        with self.assertRaises(lager.LagerFehler):
            self.l.tun("rolle_daten", {"id": 999, "zuerst": "2026-12-01"})
        self.assertEqual(vorher, self.l.daten)


class AppUndBackup(unittest.TestCase):
    def test_app_traegt_ein_datum_ein(self):
        l = bestand()
        l.abgleichen({"geaendert": {"rollen": [{"id": 3, "zuerst": "2026-11-05", "zuletzt": "kaputt", "angelegt": 1790000000000}]}})
        self.assertEqual(("2026-11-05", None), wann(l, 3))
        self.assertEqual(1790000000000, l.daten["rollen"][0]["angelegt"])

    def test_umbuchen_in_der_app_zaehlt_als_druck_nicht_als_handarbeit(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60), tag="2026-12-20"))
        l.abgleichen({"geaendert": {
            "rollen": [{"id": 3, "zuerst": None, "zuletzt": None}, {"id": 4, "zuerst": "2026-12-20", "zuletzt": "2026-12-20"}],
            "drucke": [{"schluessel": l.daten["drucke"][0]["schluessel"], "teile": [
                {"stand": "gebucht", "rolle": 4, "folge": 2, "vorher": {"status": "voll", "rest": 1000}, "nachher": {"status": "angebrochen", "rest": 940}}]}]}})
        self.assertEqual(((None, None), ("2026-12-20",) * 2), (wann(l, 3), wann(l, 4)))
        self.assertFalse([r for r in l.daten["rollen"] if "von_hand" in r])

    def test_die_app_bekommt_nichts_was_nur_hier_gilt(self):
        l = bestand()
        l.tun("rolle_daten", {"id": 3, "zuerst": "2026-11-05"})
        l.tun("rolle_ort", {"id": 3, "slot": None, "lager": l.tun("ort_neu", {"name": "Keller"})})
        self.assertEqual({"id", "sorte", "status", "rest", "slot", "tag", "lager", "angelegt", "zuerst", "zuletzt", "getrocknet"}, set(l.fuer_app()["rollen"][0]))

    def test_backup_ohne_daten_laesst_sie_an_derselben_rolle(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60), tag="2026-12-20"))
        l.tun("rolle_daten", {"id": 3, "zuerst": "2026-11-05"})
        neu = {"sorten": [sorte(1, "Rot"), sorte(2, "Blau")], "notizen": [], "drucke": [], "naechste": 10, "backup": 1}
        l.ersetzen({**deepcopy(neu), "rollen": [rolle(3, 1), rolle(4, 2)]})
        self.assertEqual((("2026-11-05", "2026-12-20"), (None, None)), (wann(l, 3), wann(l, 4)))
        l.ersetzen({**deepcopy(neu), "rollen": [rolle(3, 2)]})
        self.assertEqual((None, None), wann(l, 3), "gleiche Nummer, andere Sorte")
        l.ersetzen({**deepcopy(neu), "rollen": [{**rolle(3, 2), "von_hand": {"zuletzt": "2026-12-01"}}]})
        self.assertEqual((None, "2026-12-01"), wann(l, 3))


if __name__ == "__main__":
    unittest.main()
