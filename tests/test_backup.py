"""ZIP-Backup der App lesen."""

from __future__ import annotations

import io
import json
import unittest
import zipfile

from _laden import modul
from test_statistik import bestand, druck

backup = modul("backup")
lager = modul("lager")

DATEN = {
    "filamentRegalBackup": 1, "dbVersion": 5, "createdAt": 1798440000000,
    "filaments": [
        {"id": 4, "manufacturer": "Muster", "productLine": "PLA+", "material": "PLA", "colorName": "Rot", "colorHex": "#C8102E", "diameter": 1.75,
         "nozzleTemp": 215, "bedTemp": 60, "spoolWeight": 1000, "buyUrl": "https://example.org/rot", "photo": "a-1.png", "noRebuy": False, "minFull": 1, "createdAt": 1790000000000},
        {"id": 9, "manufacturer": "Muster", "productLine": "", "material": "PETG", "colorName": "Blau", "colorHex": "#0000ff", "diameter": 1.75,
         "buyUrl": "", "noRebuy": True, "minFull": 0, "createdAt": 1790000000001},
    ],
    "spools": [
        {"id": 1, "filamentId": 4, "status": "ANGEBROCHEN", "remainingWeight": 738, "nfcId": "04A1", "createdAt": 1790000000002, "slot": 3},
        {"id": 2, "filamentId": 4, "status": "VOLL", "remainingWeight": 1000, "createdAt": 1790000000003},
        {"id": 7, "filamentId": 9, "status": "NACHKAUFEN", "createdAt": 1790000000004},
    ],
    "notes": [{"id": 3, "filamentId": 4, "date": 1791000000000, "rating": 5, "text": "Läuft"}],
}


def zippen(daten=DATEN, fotos=(("photos/a-1.png", b"bild"),), name="data.json") -> io.BytesIO:
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as z:
        z.writestr(name, daten if isinstance(daten, str) else json.dumps(daten))
        for n, inhalt in fotos:
            z.writestr(n, inhalt)
    puffer.seek(0)
    return puffer


def mit(**aenderung):
    return {**json.loads(json.dumps(DATEN)), **aenderung}


class Einspielen(unittest.TestCase):
    def test_lagerorte_statistik_und_fristen_bleiben(self):
        # Das alles steht in keinem Backup, es darf dabei nicht verloren gehen.
        l = bestand()
        l.druck_eintragen(druck(1, (1, 60)))
        l.tun("ort_neu", {"name": "Keller"})
        l.tun("trocknen_frist", {"material": "PLA", "monate": 6})
        vorher = {k: l.daten[k] for k in ("orte", "trocknen")}
        l.ersetzen(backup.lesen(zippen()).daten)
        self.assertEqual(vorher, {k: l.daten[k] for k in vorher})
        self.assertEqual([60], [v["gramm"] for v in l.daten["verbrauch"]])

    def test_leergewicht_und_trocknen_kommen_mit(self):
        d = mit()
        d["filaments"][0]["emptyWeight"] = 189
        d["filaments"][1]["emptyWeight"] = "viel"
        d["spools"][0]["driedOn"] = "2026-12-29"
        d["spools"][1]["driedOn"] = "gestern"
        l = lager.Lager()
        l.ersetzen(backup.lesen(zippen(d)).daten)
        self.assertEqual([189, None], [s["leergewicht"] for s in l.daten["sorten"]])
        self.assertEqual(["2026-12-29", None, None], [r["getrocknet"] for r in l.daten["rollen"]])


class Lesen(unittest.TestCase):
    def test_alles_kommt_an(self):
        b = backup.lesen(zippen())
        rot, blau = b.daten["sorten"]
        self.assertEqual(("Muster", "PLA+", "Rot", "#C8102E", 215, 60, 1000, "https://example.org/rot", "a-1.png", False, 1),
                         tuple(rot[k] for k in ("hersteller", "linie", "farbe", "hex", "duese", "bett", "gewicht", "link", "foto", "nicht_mehr", "min_voll")))
        self.assertEqual((None, None, None, True, None), tuple(blau[k] for k in ("duese", "bett", "gewicht", "nicht_mehr", "foto")))
        self.assertEqual([("angebrochen", 738, 3, "04A1"), ("voll", 1000, None, None), ("nachkaufen", None, None, None)],
                         [tuple(r[k] for k in ("status", "rest", "slot", "tag")) for r in b.daten["rollen"]])
        self.assertEqual((4, 5, "Läuft", 1791000000000), tuple(b.daten["notizen"][0][k] for k in ("sorte", "sterne", "text", "datum")))
        self.assertEqual({"a-1.png": b"bild"}, b.fotos)
        self.assertEqual(1798440000000, b.erstellt)

    def test_neue_nummern_beginnen_hinter_den_vorhandenen(self):
        self.assertGreater(backup.lesen(zippen()).daten["naechste"], 9)

    def test_ergebnis_ist_ein_gueltiger_bestand(self):
        lager = modul("lager")
        l = lager.Lager(backup.lesen(zippen()).daten)
        for s in l.daten["sorten"]:
            l.tun("sorte_speichern", {"sorte": {**s, "min_voll": 2}})
        l.druck_eintragen({"nummer": 1, "datei": "x", "ergebnis": "fertig", "fortschritt": 100, "ende": "2027-01-01T00:00:00+01:00",
                           "zuordnung": "gemeldet", "slots": [{"slot": 3, "gramm": 100}]})
        self.assertEqual(638, l.daten["rollen"][0]["rest"])

    def test_notizen_landen_im_kommentar(self):
        l = modul("lager").Lager(backup.lesen(zippen()).daten)
        self.assertEqual("03.10.2026: Läuft", l.daten["sorten"][0]["kommentar"])

    def test_ab_build_19_mit_kommentar_und_daten_je_rolle(self):
        d = mit(notes=[])
        d["filaments"][0]["comment"] = "druckt gut"
        d["spools"][0] |= {"firstUsed": "2026-11-05", "lastUsed": "2026-12-24"}
        d["spools"][1] |= {"firstUsed": None, "lastUsed": "gestern"}
        l = modul("lager").Lager(backup.lesen(zippen(d)).daten)
        self.assertEqual(["druckt gut", ""], [s["kommentar"] for s in l.daten["sorten"]])
        self.assertEqual([("2026-11-05", "2026-12-24"), (None, None), (None, None)], [(r["zuerst"], r["zuletzt"]) for r in l.daten["rollen"]])

    def test_foto_fehlt_im_zip(self):
        b = backup.lesen(zippen(fotos=()))
        self.assertIsNone(b.daten["sorten"][0]["foto"])

    def test_nur_einfache_dateinamen(self):
        b = backup.lesen(zippen(fotos=(("photos/a-1.png", b"x"), ("photos/../boese.png", b"y"), ("photos/unter/c.png", b"z"), ("photos/", b""), ("anderes.txt", b"n"))))
        self.assertEqual({"a-1.png": b"x"}, b.fotos)

    def test_kaputte_eintraege_wie_in_der_app(self):
        d = mit()
        d["spools"] += [{"id": 8, "filamentId": 99, "status": "VOLL"}, {"id": 10, "filamentId": 9, "status": "QUATSCH", "slot": 3, "nfcId": "04A1"},
                        {"id": 11, "filamentId": 9, "status": "VOLL", "slot": 8, "remainingWeight": 5}]
        d["filaments"][1]["minFull"] = 40
        d["filaments"][1]["buyUrl"] = "javascript:alert(1)"
        d["filaments"][1]["colorHex"] = "blau"
        b = backup.lesen(zippen(d)).daten
        rollen = {r["id"]: r for r in b["rollen"]}
        self.assertNotIn(8, rollen)
        self.assertEqual(("voll", None, None), tuple(rollen[10][k] for k in ("status", "slot", "tag")))
        self.assertIsNone(rollen[11]["slot"])
        self.assertEqual((9, "", "#9E9E9E"), tuple(b["sorten"][1][k] for k in ("min_voll", "link", "hex")))

    def test_kauflink_aus_geteiltem_text(self):
        """Beim Teilen aus dem Shop landet oft der Titel mit im Feld."""
        for text, link in (("https://Titel des Artikels | Shop https://share.example/abc", "https://share.example/abc"), ("Titel https://example.org/a?b=1", "https://example.org/a?b=1"),
                           ("https://Titel ohne Adresse", ""), ("nur Text", ""), (" https://example.org/x ", "https://example.org/x")):
            d = mit()
            d["filaments"][0]["buyUrl"] = text
            self.assertEqual(link, backup.lesen(zippen(d)).daten["sorten"][0]["link"], text)

    def test_was_kein_backup_ist(self):
        for datei in (io.BytesIO(b"kein zip"), zippen("{kaputt"), zippen({"etwas": 1}), zippen(mit(filamentRegalBackup=2)), zippen(name="anders.json"),
                      zippen("[1]"), zippen(mit(filaments=[{"colorName": "ohne Nummer"}]))):
            with self.assertRaises(backup.BackupFehler):
                backup.lesen(datei)


if __name__ == "__main__":
    unittest.main()
