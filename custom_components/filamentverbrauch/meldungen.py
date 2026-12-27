"""Wertet die Netzwerkmeldungen („Metrics“) des Druckers aus, ohne HA.

Prusa-Drucker mit Buddy-Firmware schicken auf Wunsch Messwerte per UDP. Der
Wert ``mmu_comm`` enthält jede Nachricht zwischen Drucker und MMU, zum
Beispiel::

    mmu_comm v=">T1*52."      Drucker an MMU: Slot 2 laden
    mmu_comm v="<T1 F0*1a."   MMU an Drucker: Slot 2 ist geladen
    mmu_comm v=">U0*0c."      Drucker an MMU: entladen

Es ist der echte Slot, auch wenn beim Druckstart am Drucker ein anderer
gewählt wurde als im Slicer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re

SLOTS = 5
BEFEHL, ANTWORT = "befehl", "antwort"

_KOPF = re.compile(rb"^<\d+>1 \S+ \S+ buddy ")
_MMU = re.compile(rb'(?:^|\s)mmu_comm v="(?P<text>[^"]*)"', re.MULTILINE)
_NACHRICHT = re.compile(
    rb"^(?P<richtung>[<>])(?P<befehl>[TU])(?P<wert>[0-9a-fA-F]+)"
    rb"(?:\*| (?P<antwort>[A-Z]))"
)


@dataclass(frozen=True)
class Meldung:
    """Slot, den die MMU laden soll oder geladen hat."""

    art: str
    slot: int | None
    """1 bis 5, None = entladen."""


@dataclass
class Paket:
    """Inhalt eines UDP-Pakets vom Drucker."""

    mmu: bool = False
    """Der Drucker schickt MMU-Nachrichten."""
    meldungen: list[Meldung] = field(default_factory=list)


def auswerten(daten: bytes) -> Paket | None:
    """Ein UDP-Paket lesen; None, wenn es nicht von einem Drucker stammt."""
    if not _KOPF.match(daten):
        return None
    paket = Paket()
    for wert in _MMU.finditer(daten):
        paket.mmu = True
        treffer = _NACHRICHT.match(wert["text"])
        if treffer is None or treffer["antwort"] == b"R":
            continue
        slot = None
        if treffer["befehl"] == b"T":
            slot = int(treffer["wert"], 16) + 1
            if slot > SLOTS:
                continue
        paket.meldungen.append(
            Meldung(BEFEHL if treffer["richtung"] == b">" else ANTWORT, slot))
    return paket
