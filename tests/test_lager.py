"""Bestand: Sorten, Rollen, Slots, Drucke. Dieselben Regeln wie in der App."""

from __future__ import annotations

import unittest

from _laden import modul

lager = modul("lager")


def bestand() -> "lager.Lager":
    """Rot (1) in Slot 1, Blau (2) voll im Regal, Gelb (3) in Slot 3."""
    l = lager.Lager()
    for farbe in ("Rot", "Blau", "Gelb"):
        l.tun("sorte_speichern", {"sorte": {"hersteller": "Muster", "farbe": farbe, "hex": "#112233"}})
    r = [x["id"] for x in l.daten["rollen"]]
    l.tun("rolle_ort", {"id": r[0], "slot": 1})
    l.tun("rolle_ort", {"id": r[2], "slot": 3})
    return l


def rolle(l, farbe):
    s = next(s["id"] for s in l.daten["sorten"] if s["farbe"] == farbe)
    return next(r for r in l.daten["rollen"] if r["sorte"] == s)


def druck(nummer=7, slots=((1, 61.79),), zuordnung="gemeldet", ergebnis="fertig", fortschritt=100, ende="2027-01-02T10:00:00+01:00"):
    return {"nummer": nummer, "datei": "Teil.gcode", "ergebnis": ergebnis, "fortschritt": fortschritt,
            "ende": ende, "zuordnung": zuordnung, "slots": [{"slot": s, "gramm": g} for s, g in slots]}


class Sorten(unittest.TestCase):
    def test_neue_sorte_bekommt_eine_volle_rolle_im_regal(self):
        l = lager.Lager()
        nummer = l.tun("sorte_speichern", {"sorte": {"hersteller": " Muster ", "farbe": "Rot", "hex": "#C8102E"}})
        self.assertEqual("Muster", l.daten["sorten"][0]["hersteller"])
        self.assertEqual(("voll", 1000, None, nummer), tuple(l.daten["rollen"][0][k] for k in ("status", "rest", "slot", "sorte")))

    def test_aendern_laesst_uebrige_angaben_stehen(self):
        l = bestand()
        s = l.daten["sorten"][0]
        l.tun("sorte_speichern", {"sorte": {"id": s["id"], "min_voll": 2}})
        self.assertEqual(("Rot", 2, 3), (l.daten["sorten"][0]["farbe"], l.daten["sorten"][0]["min_voll"], len(l.daten["sorten"])))

    def test_falsche_angaben_werden_abgelehnt_und_aendern_nichts(self):
        l = bestand()
        s = l.daten["sorten"][0]["id"]
        for falsch in ({"farbe": ""}, {"farbe": "  "}, {"hex": "rot"}, {"hex": "#12345g"}, {"min_voll": 10}, {"min_voll": -1}, {"duese": "heiß"},
                       {"gewicht": 0}, {"link": "javascript:alert(1)"}, {"farbe": 5}, {"foto": "../geheim.png"}, {"unbekannt": 1}, {"nicht_mehr": "ja"},
                       {"durchmesser": float("nan")}, {"farbe": "x" * 500}):
            vorher = repr(l.daten)
            with self.subTest(falsch), self.assertRaises(lager.LagerFehler):
                l.tun("sorte_speichern", {"sorte": {"id": s, **falsch}})
            self.assertEqual(vorher, repr(l.daten))

    def test_link_zur_datenbank(self):
        l = bestand()
        self.assertEqual("", l.daten["sorten"][0]["datenbank"])
        nummer = l.daten["sorten"][0]["id"]
        l.tun("sorte_speichern", {"sorte": {"id": nummer, "datenbank": "https://example.org/muster/rot%2B"}})
        self.assertEqual("https://example.org/muster/rot%2B", l.daten["sorten"][0]["datenbank"])
        with self.assertRaises(lager.LagerFehler) as fehler:
            l.tun("sorte_speichern", {"sorte": {"id": nummer, "datenbank": "javascript:alert(1)"}})
        self.assertIn("Datenbank", str(fehler.exception))

    def test_bestand_von_frueher_bekommt_das_feld(self):
        alt = bestand().daten
        for s in alt["sorten"]:
            del s["datenbank"]
        self.assertEqual({""}, {s["datenbank"] for s in lager.Lager(alt).daten["sorten"]})

    def test_link_zur_datenbank_bleibt_beim_backup(self):
        l = bestand()
        rot, blau, _ = l.daten["sorten"]
        for s in (rot, blau):
            l.tun("sorte_speichern", {"sorte": {"id": s["id"], "datenbank": f"https://example.org/{s['farbe']}"}})
        neu = [{k: w for k, w in s.items() if k != "datenbank"} for s in (rot, {**blau, "farbe": "Grün"})]
        l.ersetzen({"sorten": neu, "rollen": [], "notizen": [], "drucke": [], "naechste": 10, "backup": 1})
        # Dieselbe Nummer mit einer anderen Farbe ist eine andere Sorte.
        self.assertEqual(["https://example.org/Rot", ""], [s["datenbank"] for s in l.daten["sorten"]])

    def test_loeschen_nimmt_rollen_mit(self):
        l = bestand()
        l.tun("sorte_loeschen", {"id": l.daten["sorten"][0]["id"]})
        self.assertEqual((2, 2), (len(l.daten["sorten"]), len(l.daten["rollen"])))

    def test_unbekannte_befehle_und_nummern(self):
        l = bestand()
        for befehl, angaben in (("gibtsnicht", {}), ("rolle_status", {"id": 999, "status": "voll"}), ("rolle_status", {}), ("sorte_loeschen", {"id": 999}),
                                ("rolle_status", {"id": rolle(l, "Rot")["id"], "status": "halbleer"}), ("rolle_neu", {"sorte": 999})):
            with self.subTest(befehl), self.assertRaises(lager.LagerFehler):
                l.tun(befehl, angaben)


class Rollen(unittest.TestCase):
    def test_status_setzt_die_restmenge(self):
        l = bestand()
        r = rolle(l, "Rot")["id"]
        for status, rest in (("angebrochen", 800), ("halb", 500), ("fast_leer", 150), ("nachkaufen", 150), ("voll", 1000)):
            l.tun("rolle_status", {"id": r, "status": status})
            self.assertEqual((status, rest, 1), tuple(rolle(l, "Rot")[k] for k in ("status", "rest", "slot")))

    def test_leere_rolle_kommt_aus_dem_drucker(self):
        l = bestand()
        l.tun("rolle_status", {"id": rolle(l, "Rot")["id"], "status": "leer"})
        self.assertEqual((0, None), (rolle(l, "Rot")["rest"], rolle(l, "Rot")["slot"]))

    def test_restmenge_von_hand_laesst_den_status_stehen(self):
        l = bestand()
        l.tun("rolle_rest", {"id": rolle(l, "Rot")["id"], "rest": 333})
        self.assertEqual(("voll", 333), (rolle(l, "Rot")["status"], rolle(l, "Rot")["rest"]))
        for falsch in (-1, 5001, "viel", None, True, 1.5):
            with self.subTest(falsch), self.assertRaises(lager.LagerFehler):
                l.tun("rolle_rest", {"id": rolle(l, "Rot")["id"], "rest": falsch})

    def test_belegter_slot_alte_rolle_ins_regal_oder_leer_oder_tausch(self):
        for alte, erwartet in (("regal", (None, "voll")), ("leer", (None, "leer")), ("tausch", (3, "voll"))):
            l = bestand()
            l.tun("rolle_ort", {"id": rolle(l, "Gelb")["id"], "slot": 1, "alte": alte})
            self.assertEqual(1, rolle(l, "Gelb")["slot"])
            self.assertEqual(erwartet, (rolle(l, "Rot")["slot"], rolle(l, "Rot")["status"]), alte)

    def test_derselbe_slot_aendert_nichts(self):
        l = bestand()
        l.tun("rolle_ort", {"id": rolle(l, "Rot")["id"], "slot": 1, "alte": "leer"})
        self.assertEqual((1, "voll"), (rolle(l, "Rot")["slot"], rolle(l, "Rot")["status"]))

    def test_slot_muss_es_geben(self):
        l = bestand()
        for slot in (0, 6, "1", True):
            with self.subTest(slot), self.assertRaises(lager.LagerFehler):
                l.tun("rolle_ort", {"id": rolle(l, "Rot")["id"], "slot": slot})


class FuerOrca(unittest.TestCase):
    """Was OrcaSlicer bekommt: nur, was in den Slots steckt."""

    def test_nur_die_slots_der_reihe_nach(self):
        l = bestand()
        gelb = rolle(l, "Gelb")
        l.tun("sorte_speichern", {"sorte": {"id": gelb["sorte"], "linie": "PLA+", "material": "PETG"}})
        l.tun("rolle_ort", {"id": rolle(l, "Rot")["id"], "slot": 5})
        l.tun("rolle_rest", {"id": gelb["id"], "rest": 389})
        gemeinsam = {"manufacturer": "Muster", "colorHex": "#112233"}
        self.assertEqual([
            {"slot": 3, **gemeinsam, "productLine": "PLA+", "material": "PETG", "colorName": "Gelb", "remaining": 389, "estimated": False},
            {"slot": 5, **gemeinsam, "productLine": "", "material": "PLA", "colorName": "Rot", "remaining": 1000, "estimated": False},
        ], l.fuer_orca())

    def test_rest_aus_dem_status_ist_geschaetzt(self):
        l = bestand()
        nummer = rolle(l, "Rot")["id"]
        for status, erwartet in (("fast_leer", (150, True)), ("halb", (500, True)), ("angebrochen", (800, True)), ("voll", (1000, False))):
            l.tun("rolle_status", {"id": nummer, "status": status})
            slot = l.fuer_orca()[0]
            self.assertEqual(erwartet, (slot["remaining"], slot["estimated"]), status)

    def test_ohne_restmenge_gilt_die_zum_status(self):
        l = bestand()
        l.daten["rollen"][0].update(rest=None, status="halb")
        self.assertEqual((500, True), tuple(l.fuer_orca()[0][k] for k in ("remaining", "estimated")))
        l.tun("rolle_status", {"id": l.daten["rollen"][0]["id"], "status": "fast_leer"})
        l.tun("rolle_status", {"id": l.daten["rollen"][0]["id"], "status": "nachkaufen"})
        self.assertEqual((150, True), tuple(l.fuer_orca()[0][k] for k in ("remaining", "estimated")))
        l.daten["rollen"][0].update(rest=None)
        self.assertEqual((None, True), tuple(l.fuer_orca()[0][k] for k in ("remaining", "estimated")))


class Rueckgaengig(unittest.TestCase):
    def test_letzte_aenderung_zuruecknehmen(self):
        l = bestand()
        vorher = repr(l.daten)
        l.tun("rolle_loeschen", {"id": rolle(l, "Rot")["id"]})
        l.rueckgaengig(l.marke)
        self.assertEqual(vorher, repr(l.daten))

    def test_geht_nicht_wenn_danach_etwas_anderes_kam(self):
        l = bestand()
        l.tun("rolle_rest", {"id": rolle(l, "Rot")["id"], "rest": 400})
        marke = l.marke
        l.druck_eintragen(druck())
        with self.assertRaises(lager.LagerFehler):
            l.rueckgaengig(marke)
        self.assertEqual(338, rolle(l, "Rot")["rest"])

    def test_nicht_zweimal(self):
        l = bestand()
        l.tun("rolle_rest", {"id": rolle(l, "Rot")["id"], "rest": 400})
        marke = l.marke
        l.rueckgaengig(marke)
        with self.assertRaises(lager.LagerFehler):
            l.rueckgaengig(marke)

    def test_neue_nummern_auch_nach_rueckgaengig_frisch(self):
        l = bestand()
        a = l.tun("sorte_speichern", {"sorte": {"hersteller": "M", "farbe": "A", "hex": "#000000"}})
        l.rueckgaengig(l.marke)
        b = l.tun("sorte_speichern", {"sorte": {"hersteller": "M", "farbe": "B", "hex": "#000000"}})
        self.assertNotEqual(a, b)


class Drucke(unittest.TestCase):
    def test_abzug_von_der_rolle_im_gemeldeten_slot(self):
        l = bestand()
        self.assertTrue(l.druck_eintragen(druck(slots=((1, 61.79), (3, 0.2)))))
        self.assertEqual((938, "angebrochen"), (rolle(l, "Rot")["rest"], rolle(l, "Rot")["status"]))
        self.assertEqual(999, rolle(l, "Gelb")["rest"])
        self.assertEqual(["gebucht", "gebucht"], [t["stand"] for t in l.daten["drucke"][0]["teile"]])

    def test_status_wird_nie_besser_und_leer_nur_von_hand(self):
        for status, rest, gramm, erwartet in (("voll", 1000, 349, ("angebrochen", 651)), ("voll", 1000, 350, ("halb", 650)), ("halb", 500, 250, ("fast_leer", 250)),
                                              ("halb", 500, 249, ("halb", 251)), ("fast_leer", 900, 10, ("fast_leer", 890)), ("voll", 100, 400, ("fast_leer", 0)),
                                              ("nachkaufen", 300, 10, ("nachkaufen", 290))):
            l = bestand()
            r = rolle(l, "Rot")["id"]
            l.tun("rolle_status", {"id": r, "status": status})
            l.tun("rolle_rest", {"id": r, "rest": rest})
            l.druck_eintragen(druck(slots=((1, gramm),)))
            self.assertEqual(erwartet, (rolle(l, "Rot")["status"], rolle(l, "Rot")["rest"]), (status, rest, gramm))

    def test_derselbe_druck_zaehlt_einmal(self):
        l = bestand()
        l.druck_eintragen(druck())
        self.assertFalse(l.druck_eintragen(druck()))
        self.assertTrue(l.druck_eintragen(druck(ende="2027-01-03T10:00:00+01:00")))
        self.assertEqual(876, rolle(l, "Rot")["rest"])

    def test_ohne_gemeldeten_slot_oder_bei_freiem_slot_bleibt_es_offen(self):
        for d in (druck(zuordnung="datei"), druck(zuordnung="unklar"), druck(slots=((2, 10),))):
            l = bestand()
            l.druck_eintragen(d)
            self.assertEqual("offen", l.daten["drucke"][0]["teile"][0]["stand"])
            self.assertEqual(1000, rolle(l, "Rot")["rest"])

    def test_nichts_zu_buchen(self):
        l = bestand()
        for d in (druck(slots=()), druck(slots=((1, None),)), druck(slots=((1, 0),)), druck(slots=((1, 5001),)), druck(slots=((9, 5),))):
            self.assertFalse(l.druck_eintragen(d))
        self.assertFalse(lager.Lager().druck_eintragen(druck()), "ohne eine einzige Rolle gibt es nichts zuzuordnen")

    def test_abbruch_merkt_sich_den_fortschritt(self):
        l = bestand()
        l.druck_eintragen(druck(ergebnis="abgebrochen", fortschritt=37))
        self.assertEqual(37, l.daten["drucke"][0]["abbruch"])

    def test_andere_rolle_gibt_der_ersten_alles_zurueck(self):
        l = bestand()
        l.druck_eintragen(druck())
        d = l.daten["drucke"][0]["id"]
        l.tun("teil_zuordnen", {"druck": d, "teil": 0, "rolle": rolle(l, "Blau")["id"]})
        self.assertEqual((1000, "voll", 938), (rolle(l, "Rot")["rest"], rolle(l, "Rot")["status"], rolle(l, "Blau")["rest"]))
        l.tun("teil_nicht", {"druck": d, "teil": 0})
        self.assertEqual((1000, "voll", "nicht"), (rolle(l, "Blau")["rest"], rolle(l, "Blau")["status"], l.daten["drucke"][0]["teile"][0]["stand"]))

    def test_dieselbe_rolle_noch_einmal(self):
        l = bestand()
        l.druck_eintragen(druck())
        l.tun("teil_zuordnen", {"druck": l.daten["drucke"][0]["id"], "teil": 0, "rolle": rolle(l, "Rot")["id"]})
        self.assertEqual(938, rolle(l, "Rot")["rest"])

    def test_frueheren_druck_zuruecknehmen_rechnet_spaetere_neu(self):
        l = bestand()
        l.druck_eintragen(druck(1, ((1, 300),)))
        l.druck_eintragen(druck(2, ((1, 100),)))
        erster = next(d for d in l.daten["drucke"] if d["schluessel"].startswith("1|"))
        l.tun("teil_nicht", {"druck": erster["id"], "teil": 0})
        self.assertEqual((900, "angebrochen"), (rolle(l, "Rot")["rest"], rolle(l, "Rot")["status"]))
        zweiter = next(d for d in l.daten["drucke"] if d["schluessel"].startswith("2|"))
        l.tun("teil_nicht", {"druck": zweiter["id"], "teil": 0})
        self.assertEqual((1000, "voll"), (rolle(l, "Rot")["rest"], rolle(l, "Rot")["status"]))

    def test_von_hand_gesetzter_stand_gilt(self):
        l = bestand()
        l.druck_eintragen(druck())
        l.tun("rolle_rest", {"id": rolle(l, "Rot")["id"], "rest": 700})
        l.tun("teil_nicht", {"druck": l.daten["drucke"][0]["id"], "teil": 0})
        self.assertEqual(700, rolle(l, "Rot")["rest"])

    def test_geloeschte_rolle(self):
        l = bestand()
        l.druck_eintragen(druck())
        l.tun("rolle_loeschen", {"id": rolle(l, "Rot")["id"]})
        self.assertIsNone(l.daten["drucke"][0]["teile"][0]["rolle"])
        l.tun("teil_zuordnen", {"druck": l.daten["drucke"][0]["id"], "teil": 0, "rolle": rolle(l, "Blau")["id"]})
        self.assertEqual(938, rolle(l, "Blau")["rest"])

    def test_neueste_zuerst_und_hoechstens_hundert(self):
        l = bestand()
        for n in range(103):
            l.druck_eintragen(druck(n, ((3, 1),), ende=f"2027-01-{n // 24 + 1:02}T{n % 24:02}:00:00+01:00"))
        self.assertEqual(100, len(l.daten["drucke"]))
        self.assertTrue(l.daten["drucke"][0]["schluessel"].startswith("102|"))

    def test_druck_oder_teil_gibt_es_nicht(self):
        l = bestand()
        l.druck_eintragen(druck())
        d = l.daten["drucke"][0]["id"]
        for angaben in ({"druck": 999, "teil": 0}, {"druck": d, "teil": 1}, {"druck": d, "teil": -1}, {"druck": d}):
            with self.subTest(angaben), self.assertRaises(lager.LagerFehler):
                l.tun("teil_nicht", angaben)


if __name__ == "__main__":
    unittest.main()
