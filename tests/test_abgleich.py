"""Änderungen der App übernehmen. Das Beispiel liegt gleich in beiden Repos."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import unittest

from _laden import modul

lager = modul("lager")

BEISPIEL = json.loads((Path(__file__).parent / "abgleich-beispiel.json").read_text(encoding="utf-8"))
GROSS = 1798450000000001


def bestand():
    return lager.Lager(deepcopy(BEISPIEL["daten"]))


def rolle(l, nummer):
    return next(r for r in l.daten["rollen"] if r["id"] == nummer)


def sorte(l, nummer):
    return next(s for s in l.daten["sorten"] if s["id"] == nummer)


class Beispiel(unittest.TestCase):
    def test_ergebnis_wie_vereinbart(self):
        l = bestand()
        l.abgleichen(deepcopy(BEISPIEL["aenderungen"]))
        self.assertEqual(BEISPIEL["danach"], l.fuer_app())

    def test_doppelt_geschickt_aendert_nichts_mehr(self):
        # Die Antwort kam nicht an, die App schickt alles noch einmal.
        l = bestand()
        for _ in range(2):
            l.abgleichen(deepcopy(BEISPIEL["aenderungen"]))
        self.assertEqual(BEISPIEL["danach"], l.fuer_app())


class Regeln(unittest.TestCase):
    def test_nur_geschickte_felder_aendern_sich(self):
        # Inzwischen hat Home Assistant einen Druck abgezogen, die App nur den Tag gelöst.
        l = bestand()
        l.tun("rolle_rest", {"id": 3, "rest": 400})
        l.abgleichen({"geaendert": {"rollen": [{"id": 3, "tag": None}]}})
        self.assertEqual((400, None, 3), (rolle(l, 3)["rest"], rolle(l, 3)["tag"], rolle(l, 3)["slot"]))

    def test_ein_slot_hat_nur_eine_rolle_die_der_app_gewinnt(self):
        l = bestand()
        l.abgleichen({"geaendert": {"rollen": [{"id": 4, "slot": 3}]}})
        self.assertEqual((None, 3), (rolle(l, 3)["slot"], rolle(l, 4)["slot"]))

    def test_slots_tauschen(self):
        l = bestand()
        l.abgleichen({"geaendert": {"rollen": [{"id": 3, "slot": 1}, {"id": 5, "slot": 3}]}})
        self.assertEqual((1, 3), (rolle(l, 3)["slot"], rolle(l, 5)["slot"]))

    def test_ein_tag_haengt_nur_an_einer_rolle(self):
        l = bestand()
        l.abgleichen({"neu": {"rollen": [{"id": GROSS, "sorte": 2, "status": "voll", "rest": 1000, "tag": "04AABBCC"}]}})
        self.assertEqual((None, "04AABBCC"), (rolle(l, 3)["tag"], rolle(l, GROSS)["tag"]))

    def test_was_hier_geloescht_ist_bleibt_geloescht(self):
        l = bestand()
        l.tun("sorte_loeschen", {"id": 1})
        l.abgleichen({"geaendert": {"sorten": [{"id": 1, "farbe": "Rosa"}], "rollen": [{"id": 3, "slot": 2}]},
                      "neu": {"rollen": [{"id": GROSS, "sorte": 1, "status": "voll"}], "notizen": [{"id": GROSS, "sorte": 1, "sterne": 5, "text": ""}]},
                      "weg": {"rollen": [4], "sorten": [1]}})
        self.assertEqual(([2], [5], [7]), tuple([x["id"] for x in l.daten[k]] for k in ("sorten", "rollen", "notizen")))

    def test_geloeschte_sorte_nimmt_ihre_rollen_mit(self):
        l = bestand()
        l.abgleichen({"weg": {"sorten": [1]}})
        self.assertEqual(([5], [7]), tuple([x["id"] for x in l.daten[k]] for k in ("rollen", "notizen")))
        self.assertIsNone(l.daten["drucke"][0]["teile"][0]["rolle"])

    def test_unbrauchbares_wird_uebergangen_der_rest_kommt_an(self):
        l = bestand()
        l.abgleichen({"geaendert": {
            "sorten": [{"id": 1, "farbe": " ", "hex": "rot", "duese": 9999, "bett": 70, "gibtsnicht": 1, "hersteller": "x" * 300}],
            "rollen": [{"id": 3, "status": "kaputt", "slot": 9, "rest": -5, "tag": "a b", "sorte": 77}, {"id": 5, "rest": 99999, "status": "leer"}]}})
        s = sorte(l, 1)
        self.assertEqual(("Rot", "#C8102E", 215, 70, 100), (s["farbe"], s["hex"], s["duese"], s["bett"], len(s["hersteller"])))
        self.assertNotIn("gibtsnicht", s)
        self.assertEqual(BEISPIEL["daten"]["rollen"][0], rolle(l, 3))
        self.assertEqual(("leer", 150), (rolle(l, 5)["status"], rolle(l, 5)["rest"]))

    def test_kauflink_aus_gemischtem_text(self):
        l = bestand()
        l.abgleichen({"geaendert": {"sorten": [{"id": 1, "link": "https://Tolles Filament, 1 kg https://example.com/a?b=1"}, {"id": 2, "link": "kein Link"}]}})
        self.assertEqual(("https://example.com/a?b=1", ""), (sorte(l, 1)["link"], sorte(l, 2)["link"]))

    def test_neue_sorte_ohne_angaben_bekommt_vorgaben(self):
        l = bestand()
        l.abgleichen({"neu": {"sorten": [{"id": GROSS, "farbe": "", "min_voll": "viel"}]}})
        s = sorte(l, GROSS)
        self.assertEqual(("Ohne Namen", "PLA", 0, None), (s["farbe"], s["material"], s["min_voll"], s["foto"]))
        self.assertEqual({*lager.SORTE, "id", "angelegt"}, set(s))
        self.assertGreater(s["angelegt"], 1_700_000_000_000)

    def test_gleiche_nummer_fuer_etwas_anderes_beim_ersten_verbinden(self):
        # App und Seite haben getrennt voneinander dieselbe Nummer vergeben, der Bestand der App soll gelten.
        l = bestand()
        l.abgleichen({"geaendert": {"rollen": [{"id": 3, "sorte": 2, "status": "voll"}, {"id": 5, "sorte": 99, "rest": 100}],
                                    "notizen": [{"id": 6, "sorte": 2, "sterne": 1, "text": "anders"}, {"id": 99, "sterne": 1}]}})
        self.assertEqual((2, "voll", 2, 100), (rolle(l, 3)["sorte"], rolle(l, 3)["status"], rolle(l, 5)["sorte"], rolle(l, 5)["rest"]))
        self.assertEqual({"id": 6, "sorte": 2, "datum": 1790000000005, "sterne": 1, "text": "anders"}, l.daten["notizen"][0])

    def test_lange_notiz_wird_gekuerzt_statt_verworfen(self):
        l = bestand()
        l.abgleichen({"neu": {"notizen": [{"id": GROSS, "sorte": 1, "sterne": 7, "text": "x" * 5000}]}})
        self.assertEqual((0, 2000), (l.daten["notizen"][-1]["sterne"], len(l.daten["notizen"][-1]["text"])))

    def test_eigene_nummern_laufen_unabhaengig_von_denen_der_app(self):
        l = bestand()
        l.abgleichen(deepcopy(BEISPIEL["aenderungen"]))
        self.assertEqual(9, l.tun("rolle_neu", {"sorte": 1}))
        # Ein altes Backup in der App bringt wieder kleine Nummern mit.
        l.abgleichen({"neu": {"rollen": [{"id": 40, "sorte": 1, "status": "voll"}]}})
        self.assertEqual(41, l.tun("rolle_neu", {"sorte": 1}))

    def test_druck_der_nicht_passt_wird_uebergangen(self):
        l = bestand()
        schluessel = BEISPIEL["daten"]["drucke"][0]["schluessel"]
        teil = {"stand": "nicht", "rolle": None, "folge": 0, "vorher": None, "nachher": None}
        l.abgleichen({"geaendert": {"drucke": [{"schluessel": schluessel, "teile": teile} for teile in (
            [teil], [teil, {**teil, "stand": "kaputt"}], [teil, {**teil, "vorher": {"status": "x", "rest": 1}}])]
            + [{"schluessel": "99|x", "teile": [teil, teil]}]}})
        self.assertEqual(BEISPIEL["daten"]["drucke"], l.daten["drucke"])

    def test_andere_farbe_aus_der_app_laesst_sich_hier_zuruecknehmen(self):
        l = bestand()
        schluessel = BEISPIEL["daten"]["drucke"][0]["schluessel"]
        l.abgleichen({"geaendert": {
            "rollen": [{"id": 3, "rest": 500}, {"id": 4, "status": "angebrochen", "rest": 938}],
            "drucke": [{"schluessel": schluessel, "teile": [
                {"stand": "gebucht", "rolle": 4, "folge": 2, "vorher": {"status": "voll", "rest": None}, "nachher": {"status": "angebrochen", "rest": 938}},
                {"stand": "offen", "rolle": None, "folge": 0, "vorher": None, "nachher": None}]}]}})
        l.tun("teil_nicht", {"druck": 8, "teil": 0})
        self.assertEqual(("voll", None), (rolle(l, 4)["status"], rolle(l, 4)["rest"]))

    def test_muell_wird_abgelehnt_und_aendert_nichts(self):
        for muell in ([], {"neu": []}, {"neu": {"sorten": [5]}}, {"neu": {"sorten": [{}]}}, {"neu": {"rollen": [{"id": "7", "sorte": 1}]}},
                      {"neu": {"sorten": [{"id": -1}]}}, {"neu": {"sorten": [{"id": 2**60}]}}, {"neu": {"sorten": [{"id": 1.5}]}},
                      {"geaendert": {"rollen": 5}}, {"weg": {"rollen": 5}}, {"geaendert": {"drucke": [{}]}},
                      {"weg": {"rollen": [3]}, "geaendert": {"drucke": [{"schluessel": "12|2026-12-28T00:32:06+01:00", "teile": [1, 2]}]}}):
            l = bestand()
            with self.subTest(muell), self.assertRaises(lager.LagerFehler):
                l.abgleichen(muell)
            self.assertEqual((BEISPIEL["daten"], 0), (l.fuer_app(), l.marke))


if __name__ == "__main__":
    unittest.main()
