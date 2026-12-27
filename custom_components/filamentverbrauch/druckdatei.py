"""Liest aus einer Druckdatei, wie viel Gramm jedes Werkzeug verbraucht.

Kommt ohne Home Assistant aus und bekommt die Datei stückweise, so wie der
Drucker sie schickt.

- ``.bgcode`` (PrusaSlicer): Die Werte stehen ganz am Anfang, der Rest wird
  nicht gebraucht.
- ``.gcode`` (OrcaSlicer, PrusaSlicer): Die Werte stehen am Dateiende. Auf dem
  Weg dorthin merkt sich der Leser, in welcher Reihenfolge die Werkzeuge zum
  ersten Mal drankommen und bei wie viel Prozent das erste Filament geladen
  wird (davor heizt und vermisst der Drucker nur).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import struct
from typing import Any
import zlib

_BGCODE = b"GCDE"
_BLOCK_GCODE = 1
_BLOECKE_MIT_WERTEN = (3, 4)  # Drucker- und Druck-Metadaten
_BLOCK_VORSCHAU = 5
_UNGEPACKT, _DEFLATE = 0, 1
_MAX_WERTEBLOCK = 4 * 1024 * 1024

_SCHLUESSEL = b"filament used [g]"
_ZEILE = re.compile(
    rb"^(?:T(?P<werkzeug>\d{1,2})(?=[\s;]|$)"
    rb"|M73 P(?P<prozent>\d{1,3})"
    rb"|; filament used \[g\] ?= ?(?P<gramm>[^\r\n]*))",
    re.MULTILINE,
)


@dataclass
class Inhalt:
    """Was eine Druckdatei verbraucht."""

    gramm: list[float]
    """Je Werkzeug (T0, T1, …), 0 = nicht benutzt."""
    reihenfolge: list[int] = field(default_factory=list)
    """Werkzeuge nach erster Benutzung, leer = unbekannt."""
    start: int | None = None
    """Fortschritt in %, bei dem das erste Filament geladen wird."""

    def als_dict(self) -> dict[str, Any]:
        return {"gramm": self.gramm, "reihenfolge": self.reihenfolge,
                "start": self.start}

    @classmethod
    def aus_dict(cls, daten: dict[str, Any]) -> Inhalt:
        return cls(list(daten["gramm"]), list(daten.get("reihenfolge") or []),
                   daten.get("start"))


def _gramm(text: bytes) -> list[float] | None:
    """„0.00, 28.40“ -> [0.0, 28.4]; None, wenn nichts Brauchbares drinsteht."""
    try:
        werte = [float(teil) for teil in re.split(rb"[,;]", text.strip())]
    except ValueError:
        return None
    return werte if any(w > 0 for w in werte) else None


class Leser:
    """Nimmt die Datei in Stücken entgegen und merkt sich nur das Nötige."""

    def __init__(self) -> None:
        self.fertig = False
        """Mehr muss nicht gelesen werden."""
        self._rest = b""
        self._bgcode: bool | None = None
        self._gramm: list[float] | None = None
        self._reihenfolge: list[int] = []
        self._start: int | None = None
        self._prozent: int | None = None
        self._ueberspringen = 0
        self._pruefsumme = 0

    def lies(self, stueck: bytes) -> None:
        """Nächstes Stück der Datei."""
        if self.fertig:
            return
        self._rest += stueck
        if self._bgcode is None:
            if len(self._rest) < len(_BGCODE):
                return
            self._bgcode = self._rest.startswith(_BGCODE)
            if self._bgcode:
                self._ueberspringen = -1  # Dateikopf fehlt noch
        if self._bgcode:
            self._lies_bgcode()
        else:
            self._lies_gcode()

    def ergebnis(self) -> Inhalt | None:
        """Der Verbrauch, oder None, wenn die Datei keine Gramm enthält."""
        if not self._bgcode and self._rest:
            self._zeilen(self._rest)
            self._rest = b""
        if self._gramm is None:
            return None
        benutzt = [w for w in self._reihenfolge
                   if w < len(self._gramm) and self._gramm[w] > 0]
        return Inhalt(self._gramm, benutzt, self._start)

    # .gcode

    def _lies_gcode(self) -> None:
        ende = self._rest.rfind(b"\n") + 1
        if ende:
            self._zeilen(self._rest[:ende])
            self._rest = self._rest[ende:]

    def _zeilen(self, text: bytes) -> None:
        for treffer in _ZEILE.finditer(text):
            if (werkzeug := treffer["werkzeug"]) is not None:
                if not self._reihenfolge:
                    self._start = self._prozent
                if int(werkzeug) not in self._reihenfolge:
                    self._reihenfolge.append(int(werkzeug))
            elif (prozent := treffer["prozent"]) is not None:
                self._prozent = int(prozent)
            else:
                self._gramm = _gramm(treffer["gramm"]) or self._gramm

    # .bgcode

    def _lies_bgcode(self) -> None:
        while not self.fertig:
            if self._ueberspringen < 0:  # Dateikopf
                if len(self._rest) < 10:
                    return
                art, = struct.unpack_from("<H", self._rest, 8)
                self._pruefsumme = 4 if art == 1 else 0
                self._rest = self._rest[10:]
                self._ueberspringen = 0
            if self._ueberspringen:
                weg = min(self._ueberspringen, len(self._rest))
                self._rest = self._rest[weg:]
                self._ueberspringen -= weg
                if self._ueberspringen:
                    return
            if not self._block():
                return

    def _block(self) -> bool:
        """Einen Block verarbeiten; False = es fehlen noch Daten."""
        if len(self._rest) < 8:
            return False
        art, packung, laenge = struct.unpack_from("<HHI", self._rest)
        kopf = 8
        if packung != _UNGEPACKT:
            if len(self._rest) < 12:
                return False
            laenge, = struct.unpack_from("<I", self._rest, 8)
            kopf = 12
        if art == _BLOCK_GCODE:
            self.fertig = True  # Danach kommen keine Werte mehr.
            return False
        kopf += 6 if art == _BLOCK_VORSCHAU else 2
        if art not in _BLOECKE_MIT_WERTEN or laenge > _MAX_WERTEBLOCK:
            self._ueberspringen = kopf + laenge + self._pruefsumme
            return True
        if len(self._rest) < kopf + laenge:
            return False
        self._werte(self._rest[kopf:kopf + laenge], packung)
        self._ueberspringen = kopf + laenge + self._pruefsumme
        self.fertig = self._gramm is not None
        return True

    def _werte(self, daten: bytes, packung: int) -> None:
        if packung == _DEFLATE:
            try:
                daten = zlib.decompress(daten)
            except zlib.error:
                return
        elif packung != _UNGEPACKT:
            return
        for zeile in daten.split(b"\n"):
            schluessel, _, wert = zeile.partition(b"=")
            if schluessel.strip() == _SCHLUESSEL:
                self._gramm = _gramm(wert) or self._gramm
