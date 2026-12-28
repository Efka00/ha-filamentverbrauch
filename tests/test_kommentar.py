"""Ein Kommentar je Sorte. Notizen aus der Zeit vor 0.4.1 stehen darin, ohne Sterne."""

from __future__ import annotations

from copy import deepcopy
from datetime import timedelta, timezone
import unittest

from _laden import modul
from test_statistik import bestand, sorte

lager = modul("lager")

ZONE = timezone(timedelta(hours=1))
TAG = 1798412400000
"""28.12.2026, 00:00 in ZONE, in UTC noch der 27."""


def notiz(nummer, text, sorte_=1, datum=TAG, sterne=0):
    return {"id": nummer, "sorte": sorte_, "datum": datum, "sterne": sterne, "text": text}


def alt(*notizen, **mehr):
    ohne = {k: v for k, v in sorte(1, "Rot").items() if k != "kommentar"}
    return lager.Lager({**lager.leer(), "sorten": [{**ohne, **mehr}], "notizen": list(notizen)}, ZONE)


def kommentar(l, nummer=1):
    return next(s["kommentar"] for s in l.daten["sorten"] if s["id"] == nummer)


class Kommentar(unittest.TestCase):
    def test_schreiben_und_leeren(self):
        l = bestand()
        self.assertEqual("", kommentar(l))
        l.tun("sorte_speichern", {"sorte": {"id": 1, "kommentar": " druckt gut\nbei 215 °C "}})
        self.assertEqual("druckt gut\nbei 215 °C", kommentar(l))
        l.tun("sorte_speichern", {"sorte": {"id": 1, "kommentar": ""}})
        self.assertEqual("", kommentar(l))

    def test_zu_lang(self):
        l = bestand()
        with self.assertRaises(lager.LagerFehler):
            l.tun("sorte_speichern", {"sorte": {"id": 1, "kommentar": "x" * 10001}})
        l.abgleichen({"geaendert": {"sorten": [{"id": 1, "kommentar": "x" * 10001}]}})
        self.assertEqual(10000, len(kommentar(l)), "aus der App lieber gekürzt als verloren")

    def test_notizen_gibt_es_als_befehl_nicht_mehr(self):
        with self.assertRaises(lager.LagerFehler):
            bestand().tun("notiz_neu", {"sorte": 1, "sterne": 5, "text": "gut"})


class Uebernahme(unittest.TestCase):
    def test_notizen_kommen_in_den_kommentar_aelteste_zuerst(self):
        l = alt(notiz(8, "Fäden\nbei 230 °C", datum=TAG + 86_400_000), notiz(7, "druckt gut", sterne=5), notiz(9, " ", sterne=4))
        self.assertEqual("28.12.2026: druckt gut\n29.12.2026: Fäden\nbei 230 °C", kommentar(l))
        self.assertEqual([], l.daten["notizen"])

    def test_noch_einmal_laden_aendert_nichts(self):
        l = alt(notiz(7, "druckt gut"))
        self.assertEqual(l.daten, lager.Lager(deepcopy(l.daten), ZONE).daten)

    def test_ohne_datum_und_ohne_sorte(self):
        self.assertEqual("gut", kommentar(alt(notiz(7, "gut", datum=0), notiz(8, "weg", sorte_=99))))

    def test_backup_mit_notizen(self):
        l = lager.Lager(None, ZONE)
        l.ersetzen({"sorten": [sorte(1, "Rot", kommentar="schon da")], "rollen": [], "notizen": [notiz(7, "druckt gut")], "drucke": [], "naechste": 10, "backup": 1})
        self.assertEqual(("schon da\n28.12.2026: druckt gut", []), (kommentar(l), l.daten["notizen"]))

    def test_notiz_aus_der_alten_app(self):
        # Build 18 kennt nur Notizen und schickt sie, wenn die Antwort ausbleibt, noch einmal.
        l = alt()
        for _ in range(2):
            l.abgleichen({"neu": {"notizen": [notiz(10**15, "gut gedruckt", sterne=3), notiz(10**15 + 1, "gut"), notiz(10**15 + 2, "weg", sorte_=99)]}, "weg": {"notizen": [7]}})
        self.assertEqual("28.12.2026: gut gedruckt\n28.12.2026: gut", kommentar(l))
        self.assertEqual([], l.fuer_app()["notizen"], "Build 18 erwartet die Liste")


if __name__ == "__main__":
    unittest.main()
