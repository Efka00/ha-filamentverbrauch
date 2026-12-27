"""Netzwerkmeldungen des Druckers auswerten, ohne Home Assistant."""

from __future__ import annotations

import unittest

from _laden import modul

M = modul("meldungen")

KOPF = b"<14>1 - 00:00:5E:00:53:01 buddy - - - msg=7,tm=123456789,v=4 "


def paket(*punkte: bytes) -> bytes:
    """Ein Paket, wie es die Firmware schickt: Kopf, dann eine Zeile je Wert."""
    return KOPF + b"".join(p + b" 1200\n" for p in punkte)


def mmu(text: bytes) -> bytes:
    return b'mmu_comm v="' + text + b'"'


class Paket(unittest.TestCase):
    def test_befehl_slot_laden(self):
        """T1 ist das zweite Werkzeug, also Slot 2."""
        p = M.auswerten(paket(mmu(b">T1*52.")))
        self.assertEqual(p.meldungen, [M.Meldung(M.BEFEHL, 2)])
        self.assertTrue(p.mmu)

    def test_befehl_entladen(self):
        self.assertEqual(M.auswerten(paket(mmu(b">U0*0c."))).meldungen,
                         [M.Meldung(M.BEFEHL, None)])

    def test_antwort_wiederholt_den_slot(self):
        for text in (b"<T4 P5*c4.", b"<T4 F0*1a.", b"<T4 A*7f."):
            with self.subTest(text=text):
                self.assertEqual(M.auswerten(paket(mmu(text))).meldungen,
                                 [M.Meldung(M.ANTWORT, 5)])

    def test_abgelehnter_befehl_zaehlt_nicht(self):
        self.assertEqual(M.auswerten(paket(mmu(b"<T4 R0*1a."))).meldungen, [])

    def test_antwort_entladen(self):
        self.assertEqual(M.auswerten(paket(mmu(b"<U0 F0*1a."))).meldungen,
                         [M.Meldung(M.ANTWORT, None)])

    def test_mehrere_meldungen_in_einem_paket(self):
        p = M.auswerten(paket(b'filament v="PLA"', mmu(b">U0*0c."), b"heap v=1i",
                              mmu(b">T0*aa."), mmu(b"<T0 P1*bb.")))
        self.assertEqual(p.meldungen, [M.Meldung(M.BEFEHL, None),
                                       M.Meldung(M.BEFEHL, 1),
                                       M.Meldung(M.ANTWORT, 1)])

    def test_andere_mmu_meldungen(self):
        """Abfragen, Register und Vorladen sagen nichts über den Slot, zeigen
        aber, dass der Drucker MMU-Meldungen schickt."""
        for text in (b">Q0*ea.", b">S0*c6.", b">L2*11.", b">R8*22.", b"<R8 A1*3b."):
            with self.subTest(text=text):
                p = M.auswerten(paket(mmu(text)))
                self.assertEqual((p.mmu, p.meldungen), (True, []))

    def test_drucker_meldet_aber_ohne_mmu(self):
        p = M.auswerten(paket(b'filament v="PLA"', b"is_printing v=1i"))
        self.assertEqual((p.mmu, p.meldungen), (False, []))

    def test_unbekanntes_werkzeug(self):
        self.assertEqual(M.auswerten(paket(mmu(b">T9*52."))).meldungen, [])

    def test_name_nur_aehnlich(self):
        self.assertFalse(M.auswerten(paket(b'my_mmu_comm v=">T1*52."')).mmu)

    def test_fremde_pakete(self):
        for daten in (b"", b"hallo", b"\xff\xfe\x00" * 20,
                      b'<14>1 - host app - - - mmu_comm v=">T1*52." 1\n'):
            with self.subTest(daten=daten):
                self.assertIsNone(M.auswerten(daten))

    def test_abgeschnittenes_paket(self):
        self.assertEqual(M.auswerten(KOPF + b'mmu_comm v=">T1').meldungen, [])


if __name__ == "__main__":
    unittest.main()
