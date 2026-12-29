"""Was von welcher Farbe verbraucht wurde, auch wenn es Rolle, Sorte oder Druck nicht mehr gibt."""

from __future__ import annotations

from copy import deepcopy
import unittest

from _laden import modul

lager = modul("lager")


def sorte(nummer, farbe, **mehr):
    return {"id": nummer, **{f: v for f, (_, v, _) in lager.SORTE.items()}, "hersteller": "Muster", "farbe": farbe, "angelegt": 1, **mehr}


def rolle(nummer, sorte_, status="voll", rest=1000, slot=None):
    return {"id": nummer, "sorte": sorte_, "status": status, "rest": rest, "slot": slot, "tag": None, "angelegt": 1}


def druck(nummer, *slots, tag="2026-12-28"):
    return {"nummer": nummer, "ende": f"{tag}T12:00:00+01:00", "datei": "Teil.gcode", "ergebnis": "fertig", "fortschritt": 100,
            "zuordnung": "gemeldet", "slots": [{"slot": s, "gramm": g} for s, g in slots]}


def bestand(*rollen):
    """Zwei Sorten, je eine volle Rolle in Slot 1 und 2."""
    return lager.Lager({**lager.leer(), "sorten": [sorte(1, "Rot"), sorte(2, "Blau")], "naechste": 100,
                        "rollen": list(rollen) or [rolle(3, 1, slot=1), rolle(4, 2, slot=2)]})


def je_sorte(l, **nur):
    summe = {}
    for v in l.daten["verbrauch"]:
        if all(v[f] == w for f, w in nur.items()):
            summe[v["sorte"]] = summe.get(v["sorte"], 0) + v["gramm"]
    return summe


class Drucke(unittest.TestCase):
    def test_jeder_abgezogene_verbrauch_zaehlt(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60), (2, 5)))
        l.druck_eintragen(druck(2, (1, 40), tag="2026-12-29"))
        self.assertEqual({1: 100, 2: 5}, je_sorte(l))
        self.assertEqual({1: 40}, je_sorte(l, tag="2026-12-29"))

    def test_offen_und_nicht_abgezogen_zaehlt_nicht(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60), (5, 30)))
        self.assertEqual({1: 60}, je_sorte(l))
        nummer = l.daten["drucke"][0]["id"]
        l.tun("teil_zuordnen", {"druck": nummer, "teil": 1, "rolle": 4})
        self.assertEqual({1: 60, 2: 30}, je_sorte(l))
        l.tun("teil_nicht", {"druck": nummer, "teil": 0})
        self.assertEqual({2: 30}, je_sorte(l))
        l.rueckgaengig(l.marke)
        self.assertEqual({1: 60, 2: 30}, je_sorte(l))

    def test_andere_rolle_zaehlt_zur_anderen_farbe(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60)))
        l.tun("teil_zuordnen", {"druck": l.daten["drucke"][0]["id"], "teil": 0, "rolle": 4})
        self.assertEqual({2: 60}, je_sorte(l))

    def test_aenderung_aus_der_app_zaehlt_genauso(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60)))
        l.abgleichen({"geaendert": {"drucke": [{"schluessel": l.daten["drucke"][0]["schluessel"], "teile": [
            {"stand": "gebucht", "rolle": 4, "folge": 2, "vorher": {"status": "voll", "rest": 1000}, "nachher": {"status": "angebrochen", "rest": 940}}]}]}})
        self.assertEqual({2: 60}, je_sorte(l))


class Gedaechtnis(unittest.TestCase):
    def test_leere_rolle_geloescht_verbrauch_bleibt(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60)))
        l.tun("rolle_loeschen", {"id": 3})
        l.druck_eintragen(druck(2, (2, 10)))
        self.assertEqual({1: 60, 2: 10}, je_sorte(l))

    def test_geloeschte_sorte_behaelt_namen_und_farbe(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60)))
        l.tun("sorte_loeschen", {"id": 1})
        self.assertEqual({1: 60}, je_sorte(l))
        self.assertEqual([{"id": 1, "hersteller": "Muster", "linie": "", "farbe": "Rot", "hex": "#9E9E9E"}], l.daten["fruehere"])
        l.tun("sorte_loeschen", {"id": 2})
        self.assertEqual([1], [s["id"] for s in l.daten["fruehere"]], "ohne Verbrauch gibt es nichts zu merken")
        l.rueckgaengig(l.marke)
        l.abgleichen({"neu": {"sorten": [{"id": 1, "farbe": "Rot"}]}})
        self.assertEqual([], l.daten["fruehere"], "wieder da")

    def test_mehr_drucke_als_die_liste_fasst(self):
        l = bestand()
        for i in range(lager.DRUCKE + 7):
            l.druck_eintragen(druck(i, (1, 2)))
        self.assertEqual(lager.DRUCKE, len(l.daten["drucke"]))
        self.assertEqual({1: 2 * (lager.DRUCKE + 7)}, je_sorte(l))

    def test_backup_einspielen_vergisst_nichts(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60)))
        l.ersetzen({"sorten": [sorte(2, "Blau")], "rollen": [rolle(4, 2, "halb", 500)], "notizen": [], "drucke": [], "naechste": 5, "backup": 1})
        self.assertEqual({1: 60}, je_sorte(l))
        self.assertEqual(["Rot"], [s["farbe"] for s in l.daten["fruehere"]])


class Update(unittest.TestCase):
    def test_drucke_aus_0_3_0_zaehlen_mit(self):
        l = bestand()
        l.druck_eintragen(druck(1, (1, 49)))
        neu = lager.Lager(deepcopy({k: v for k, v in l.daten.items() if k not in ("verbrauch", "fruehere", "orte")}))
        self.assertEqual(l.daten, neu.daten)
        self.assertEqual(({1: 49}, 0), (je_sorte(neu), neu.marke))


class Abgleich(unittest.TestCase):
    def test_die_app_bekommt_die_statistik(self):
        """Mit gelöschten Rollen und Sorten, sonst zeigte sie weniger als die Seite."""
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60), (2, 5)))
        l.tun("sorte_loeschen", {"id": 1})
        app = l.fuer_app()
        self.assertEqual([(1, 60, "2026-12-28"), (2, 5, "2026-12-28")], [(v["sorte"], v["gramm"], v["tag"]) for v in app["verbrauch"]])
        self.assertEqual(["Rot"], [s["farbe"] for s in app["fruehere"]])

    def test_die_app_bekommt_nur_ihren_teil(self):
        l = bestand()
        self.assertEqual({"sorten", "rollen", "orte", "trocknen", "notizen", "drucke", "naechste", "backup", "verbrauch", "fruehere"}, set(l.fuer_app()))


if __name__ == "__main__":
    unittest.main()
