"""Verfolgt den laufenden Druck und rechnet ihn ab, ohne HA.

``Verfolger`` bekommt alle paar Sekunden den Druckerstatus und dazwischen die
Slot-Meldungen der MMU. Ist ein Druck zu Ende, gibt er den ``Auftrag`` heraus.
``abrechnen`` macht daraus mit dem Inhalt der Druckdatei einen ``Druck``:
Gramm je Slot, bei einem Abbruch anteilig. Schon während des Drucks sagt
``Verfolger.neuer_bedarf``, was er aus welchem Slot braucht.

Gezählt wird nach der Auftragsnummer des Druckers. Sie steigt mit jedem
Druckstart, bleibt über einen Stromausfall gleich und taucht wieder auf, wenn
man auf dem Fertig-Bildschirm Filament lädt.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any

FERTIG, ABGEBROCHEN = "fertig", "abgebrochen"
# Woher die Slots stammen.
GEMELDET = "gemeldet"  # vom Drucker, also der echte Slot
AUS_DATEI = "datei"  # wie im Slicer gewählt, der Drucker hat nichts gemeldet
UNKLAR = "unklar"  # Drucker und Datei passen nicht zusammen

_LAEUFT = ("PRINTING", "PAUSED", "ATTENTION")
_LEERLAUF = ("IDLE", "READY")
_LEERLAUF_ABFRAGEN = 2
"""So oft muss der Drucker „bereit“ melden, bis ein Druck als beendet gilt."""
_SO_GUT_WIE_FERTIG = 99


@dataclass
class Auftrag:
    """Ein laufender oder gerade beendeter Druck."""

    nummer: int
    beginn: str
    ende: str | None = None
    ergebnis: str | None = None
    fortschritt: float = 0
    datei: str = ""
    pfad: str = ""
    meldet: bool = False
    """Der Drucker hat während des Drucks MMU-Meldungen geschickt."""
    befehle: bool = False
    """Es kamen Lade- oder Entladebefehle, nicht nur Antworten."""
    start: float | None = None
    """Fortschritt beim ersten Ladebefehl."""
    folge: list[int] = field(default_factory=list)
    """Benutzte Slots nach erster Benutzung."""
    anteile: dict[int, float] = field(default_factory=dict)
    """Gedruckte Prozentpunkte je Slot."""
    slot: int | None = None
    seit: float = 0
    geprueft: list[int] = field(default_factory=list)
    """Slots, für die schon feststeht, ob die Rolle reicht."""

    def wechsel(self, slot: int | None) -> None:
        """Ab jetzt druckt ein anderer Slot (None = entladen)."""
        if slot == self.slot:
            return
        if self.slot is not None:
            self.anteile[self.slot] = (self.anteile.get(self.slot, 0)
                                       + self.fortschritt - self.seit)
        self.slot, self.seit = slot, self.fortschritt
        if slot is not None and slot not in self.folge:
            self.folge.append(slot)

    @classmethod
    def aus_dict(cls, daten: dict[str, Any]) -> Auftrag:
        a = cls(**{k: v for k, v in daten.items() if k in cls.__dataclass_fields__})
        a.anteile = {int(s): p for s, p in a.anteile.items()}  # JSON macht Text daraus
        return a


@dataclass
class Druck:
    """Ein abgerechneter Druck."""

    nummer: int
    datei: str
    ergebnis: str
    fortschritt: int
    beginn: str
    ende: str
    gramm: float | None
    """None = steht nicht in der Datei oder die Datei war nicht lesbar."""
    slots: dict[int, float | None]
    zuordnung: str

    def text(self) -> str:
        """„28,4 g aus Slot 4“"""
        if self.gramm is None:
            slots = ", ".join(f"Slot {s}" for s in self.slots)
            return "Gramm unbekannt" + (f", {slots}" if slots else "")
        if self.zuordnung == UNKLAR:
            return f"{_g(self.gramm)}, Slots unklar"
        text = ", ".join(f"{_g(g)} aus Slot {s}" for s, g in self.slots.items())
        return text + (" (laut Datei)" if self.zuordnung == AUS_DATEI else "")

    def als_dict(self) -> dict[str, Any]:
        """Für Attribute, Ereignis und Speicher."""
        return {**asdict(self),
                "gramm": _rund(self.gramm),
                "slots": [{"slot": s, "gramm": _rund(g)}
                          for s, g in self.slots.items()]}

    @classmethod
    def aus_dict(cls, daten: dict[str, Any]) -> Druck:
        return cls(**{**daten,
                      "slots": {e["slot"]: e["gramm"] for e in daten["slots"]}})


def _rund(gramm: float | None) -> float | None:
    return None if gramm is None else round(gramm, 2)


def _g(gramm: float) -> str:
    return f"{gramm:.1f} g".replace(".", ",")


class Verfolger:
    """Merkt sich den laufenden Druck und erkennt sein Ende."""

    def __init__(self, gespeichert: dict[str, Any] | None = None) -> None:
        gespeichert = gespeichert or {}
        auftrag = gespeichert.get("auftrag")
        self.auftrag = Auftrag.aus_dict(auftrag) if auftrag else None
        self.letzte_nummer: int | None = gespeichert.get("letzte_nummer")
        self.slot: int | None = None
        """Slot, der gerade geladen ist."""
        self._leerlauf = 0

    def als_dict(self) -> dict[str, Any]:
        return {"auftrag": asdict(self.auftrag) if self.auftrag else None,
                "letzte_nummer": self.letzte_nummer}

    def status(self, jetzt: datetime, zustand: str,
               job: dict[str, Any] | None) -> Auftrag | None:
        """Druckerstatus verarbeiten. Gibt den Auftrag zurück, der gerade zu
        Ende gegangen ist."""
        if zustand in _LAEUFT and job is not None:
            self._leerlauf = 0
            return self._laeuft(jetzt, zustand, job)
        if self.auftrag is None:
            return None
        if zustand == "FINISHED":
            return self._beenden(jetzt, FERTIG)
        if zustand == "STOPPED":
            return self._beenden(jetzt, ABGEBROCHEN)
        if zustand in _LEERLAUF:
            self._leerlauf += 1
            if self._leerlauf >= _LEERLAUF_ABFRAGEN:
                return self._beenden(jetzt)
        return None

    def datei(self, nummer: int, name: str, pfad: str) -> bool:
        """Dateiangaben zum laufenden Auftrag merken."""
        a = self.auftrag
        if a is None or a.nummer != nummer:
            return False
        a.datei, a.pfad = name, pfad
        return True

    def mmu_meldet(self) -> None:
        """Der Drucker schickt MMU-Nachrichten, egal welche."""
        if self.auftrag is not None:
            self.auftrag.meldet = True

    def meldung(self, meldung: Any) -> None:
        """Slot-Meldung der MMU (``meldungen.Meldung``)."""
        self.slot = meldung.slot
        a = self.auftrag
        if a is None:
            return
        a.meldet = True
        if meldung.art == "befehl":
            if not a.befehle:
                # Bisher nur Antworten: Die können noch vom letzten Druck sein.
                a.befehle = True
                a.folge, a.anteile, a.slot = [], {}, None
            if meldung.slot is not None and a.start is None:
                a.start = a.fortschritt
        elif a.befehle:
            return  # Die Befehle sind genauer.
        a.wechsel(meldung.slot)

    def neuer_bedarf(self, inhalt: Any) -> dict[int, float]:
        """Gramm je Slot, die der laufende Druck braucht (``inhalt`` ist ein
        ``druckdatei.Inhalt``). Jeder Slot kommt je Druck nur einmal, sobald
        klar ist, dass aus ihm gedruckt wird."""
        a = self.auftrag
        if a is None:
            return {}
        neu = {s: g for s, g in _bedarf(a, inhalt).items() if s not in a.geprueft}
        a.geprueft += neu
        return neu

    def _laeuft(self, jetzt: datetime, zustand: str,
                job: dict[str, Any]) -> Auftrag | None:
        beendet = None
        nummer = job["id"]
        if self.auftrag is not None and self.auftrag.nummer != nummer:
            beendet = self._beenden(jetzt)
        if self.auftrag is None:
            # Rückfragen vor dem Druck („falsches Filament?“) sind noch keiner.
            if nummer == self.letzte_nummer or zustand == "ATTENTION":
                return beendet
            beginn = jetzt - timedelta(seconds=job.get("time_printing") or 0)
            self.auftrag = Auftrag(nummer, beginn.isoformat(timespec="seconds"))
        self.auftrag.fortschritt = max(self.auftrag.fortschritt,
                                       float(job.get("progress") or 0))
        return beendet

    def _beenden(self, jetzt: datetime, ergebnis: str | None = None) -> Auftrag:
        """Auftrag abschließen. Ohne Ergebnis wurde das Ende nicht gesehen."""
        a = self.auftrag
        assert a is not None
        a.wechsel(None)
        a.ergebnis = ergebnis or (FERTIG if a.fortschritt >= _SO_GUT_WIE_FERTIG
                                  else ABGEBROCHEN)
        a.ende = jetzt.isoformat(timespec="seconds")
        self.letzte_nummer, self.auftrag, self._leerlauf = a.nummer, None, 0
        return a


def _bedarf(a: Auftrag, inhalt: Any) -> dict[int, float]:
    """Was die Slots insgesamt hergeben müssen, soweit es schon feststeht."""
    geladen = a.befehle or (inhalt.start is not None and a.fortschritt > inhalt.start)
    if not a.folge or not geladen:
        return {}  # Eine Antwort beim Heizen kann noch vom letzten Druck sein.
    verbrauch = {w: g for w, g in enumerate(inhalt.gramm) if g > 0}
    if len(verbrauch) == 1:
        gramm = sum(verbrauch.values())
        if len(a.folge) > 1:  # Die erste Rolle ist leer, die nächste druckt den Rest.
            gramm *= (100 - a.seit) / (100 - min(a.start or 0, _SO_GUT_WIE_FERTIG))
        return {a.folge[-1]: gramm}
    wie_datei = {w + 1: g for w, g in verbrauch.items()}
    if inhalt.reihenfolge:
        # Bis zum ersten anderen Slot gilt für die übrigen Farben die Datei.
        if all(w + 1 == s for w, s in zip(inhalt.reihenfolge, a.folge, strict=False)):
            return wie_datei
        return {s: verbrauch[w] for w, s in zip(inhalt.reihenfolge, a.folge, strict=False)}
    return wie_datei if set(a.folge) <= set(wie_datei) else {}


def abrechnen(auftrag: Auftrag, inhalt: Any) -> Druck | None:
    """Gramm je Slot für einen beendeten Auftrag (``inhalt`` ist ein
    ``druckdatei.Inhalt`` oder None). None = es wurde nichts verbraucht."""
    a = auftrag
    fertig = a.ergebnis == FERTIG
    if not fertig and a.meldet and not a.folge:
        return None  # Beim Heizen abgebrochen, Filament war noch nicht geladen.
    start = a.start if inhalt is None or inhalt.start is None else inhalt.start
    start = min(start or 0, _SO_GUT_WIE_FERTIG)
    anteil = 1.0 if fertig else (a.fortschritt - start) / (100 - start)
    if anteil <= 0:
        return None
    if inhalt is None:
        slots: dict[int, float | None] = dict.fromkeys(a.folge)
        zuordnung = GEMELDET if a.folge else AUS_DATEI
        gramm = None
    else:
        verbrauch = {w: g * min(anteil, 1) for w, g in enumerate(inhalt.gramm) if g > 0}
        slots, zuordnung = _zuordnen(a, verbrauch, inhalt.reihenfolge)
        gramm = sum(slots.values())
    return Druck(nummer=a.nummer, datei=a.datei, ergebnis=a.ergebnis or ABGEBROCHEN,
                 fortschritt=100 if fertig else round(a.fortschritt),
                 beginn=a.beginn, ende=a.ende or "", gramm=gramm, slots=slots,
                 zuordnung=zuordnung)


def _zuordnen(a: Auftrag, verbrauch: dict[int, float],
              reihenfolge: list[int]) -> tuple[dict[int, float], str]:
    """Werkzeuge der Datei auf die echten Slots verteilen."""
    wie_datei = {w + 1: g for w, g in verbrauch.items()}
    if not a.folge:
        return wie_datei, AUS_DATEI
    if len(verbrauch) == 1:
        return _aufteilen(a, sum(verbrauch.values())), GEMELDET
    passt = (len(a.folge) == len(reihenfolge) if a.ergebnis == FERTIG
             else len(a.folge) <= len(reihenfolge))
    if reihenfolge and passt:
        slots = {s: verbrauch[w] for w, s in zip(reihenfolge, a.folge, strict=False)}
        return dict(sorted(slots.items())), GEMELDET
    if not reihenfolge and set(a.folge) == set(wie_datei):
        return wie_datei, GEMELDET
    return wie_datei, UNKLAR


def _aufteilen(a: Auftrag, gramm: float) -> dict[int, float]:
    """Einfarbiger Druck: alles aus dem einen Slot. Ging es nach einer leeren
    Rolle mit einem anderen weiter, wird nach Fortschritt geteilt."""
    summe = sum(a.anteile.get(s, 0) for s in a.folge)
    if len(a.folge) == 1 or summe <= 0:
        return {a.folge[-1]: gramm}
    return {s: gramm * a.anteile[s] / summe
            for s in a.folge if a.anteile.get(s, 0) > 0}
