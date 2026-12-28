"""Bestand: Sorten, Rollen, Slots, Notizen und Drucke. Ohne Home Assistant.

Die Regeln sind dieselben wie in der App „Filament-Regal“. Alle Änderungen
laufen über `Lager.tun` (von der Seite) oder `Lager.druck_eintragen` (nach
einem Druck).
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from copy import deepcopy
from math import isfinite
import re
from time import time
from typing import Any

SLOTS = 5
VOLL, ANGEBROCHEN, HALB, FAST_LEER, LEER, NACHKAUFEN = STATUS = (
    "voll", "angebrochen", "halb", "fast_leer", "leer", "nachkaufen")
VORGABE = {VOLL: 1000, ANGEBROCHEN: 800, HALB: 500, FAST_LEER: 150, LEER: 0, NACHKAUFEN: None}
"""Restmenge in g, die der Status setzt. None = bleibt, wie sie ist."""
OFFEN, GEBUCHT, NICHT = "offen", "gebucht", "nicht"

HOECHSTENS = 5000
"""g. Mehr als eine große Rolle auf einmal ist kein Druck, sondern ein Fehler."""
MIN_VOLL_MAX = 9
DRUCKE = 100
SCHRITTE = 20
"""So viele Änderungen lassen sich zurücknehmen."""

FOTONAME = re.compile(r"(?!\.\.?$)[A-Za-z0-9._-]{1,128}")

type Daten = dict[str, Any]


class LagerFehler(Exception):
    """Die Änderung geht nicht. Der Text ist für die Oberfläche."""


def jetzt() -> int:
    """Millisekunden, wie in der App."""
    return int(time() * 1000)


def leer() -> Daten:
    """Ein Bestand ohne Inhalt. `backup` = Zeitpunkt des eingespielten Backups."""
    return {"sorten": [], "rollen": [], "notizen": [], "drucke": [], "naechste": 1, "backup": None}


# Angaben einer Sorte prüfen


def _text(laenge: int, pflicht: bool = False) -> Callable[[Any], str]:
    def pruefen(wert: Any) -> str:
        if not isinstance(wert, str) or len(wert := wert.strip()) > laenge or (pflicht and not wert):
            raise ValueError
        return wert
    return pruefen


def _zahl(von: float, bis: float, art: type = int, leer_erlaubt: bool = False) -> Callable[[Any], Any]:
    def pruefen(wert: Any) -> Any:
        if wert is None and leer_erlaubt:
            return None
        if isinstance(wert, bool) or not isinstance(wert, (int, float)) or not isfinite(wert):
            raise ValueError
        if art(wert) != wert or not von <= wert <= bis:
            raise ValueError
        return art(wert)
    return pruefen


def _muster(muster: str, leer_erlaubt: bool = True) -> Callable[[Any], str]:
    def pruefen(wert: Any) -> str:
        if not isinstance(wert, str) or not (re.fullmatch(muster, wert) or (leer_erlaubt and not wert)):
            raise ValueError
        return wert
    return pruefen


def _schalter(wert: Any) -> bool:
    if not isinstance(wert, bool):
        raise ValueError
    return wert


def _foto(wert: Any) -> str | None:
    if wert is not None and not (isinstance(wert, str) and FOTONAME.fullmatch(wert)):
        raise ValueError
    return wert


SORTE: dict[str, tuple[str, Any, Callable[[Any], Any]]] = {
    # Feld: (Bezeichnung, Vorgabe, Prüfung)
    "hersteller": ("Hersteller", "", _text(100)),
    "linie": ("Produktlinie", "", _text(100)),
    "material": ("Material", "PLA", _text(40, pflicht=True)),
    "farbe": ("Farbname", "", _text(100, pflicht=True)),
    "hex": ("Farbe", "#9E9E9E", _muster(r"#[0-9A-Fa-f]{6}", leer_erlaubt=False)),
    "durchmesser": ("Durchmesser", 1.75, _zahl(0.5, 5, float)),
    "duese": ("Düse", None, _zahl(0, 600, leer_erlaubt=True)),
    "bett": ("Bett", None, _zahl(0, 300, leer_erlaubt=True)),
    "gewicht": ("Volle Rolle", 1000, _zahl(1, 50000, leer_erlaubt=True)),
    "link": ("Kauflink", "", _muster(r"https?://\S{1,2000}")),
    "foto": ("Foto", None, _foto),
    "nicht_mehr": ("Nicht mehr kaufen", False, _schalter),
    "min_voll": ("Mindestbestand", 0, _zahl(0, MIN_VOLL_MAX)),
}


def sorte_pruefen(angaben: Daten) -> Daten:
    """Nur bekannte Felder mit gültigen Werten durchlassen."""
    fertig = {}
    for feld, wert in angaben.items():
        if feld not in SORTE:
            raise LagerFehler(f"Unbekannte Angabe: {feld}")
        name, _, pruefen = SORTE[feld]
        try:
            fertig[feld] = pruefen(wert)
        except ValueError:
            raise LagerFehler(f"„{name}“ passt so nicht") from None
    return fertig


# Rechnen


def _stand(rolle: Daten) -> Daten:
    return {"status": rolle["status"], "rest": rolle["rest"]}


def _minus(stand: Daten, gramm: int) -> Daten:
    """Stand nach einem Verbrauch.

    Der Status passt sich an, wird dabei aber nie besser. „Leer“ und
    „Nachkaufen“ setzt nur der Mensch; sie stehen in STATUS hinter „Fast leer“
    und bleiben deshalb.
    """
    rest = stand["rest"] if stand["rest"] is not None else VORGABE[stand["status"]]
    if rest is None:
        return stand
    rest = max(0, rest - gramm)
    passend = ANGEBROCHEN if rest > 650 else HALB if rest > 250 else FAST_LEER
    return {"status": max(stand["status"], passend, key=STATUS.index), "rest": rest}


class Lager:
    """Der Bestand mit allen Änderungen."""

    def __init__(self, daten: Daten | None = None) -> None:
        self.daten: Daten = {**leer(), **(daten or {})}
        self.marke = 0
        """Zählt jede Änderung. Damit lässt sich genau die letzte zurücknehmen."""
        self._frueher: deque[tuple[int, Daten]] = deque(maxlen=SCHRITTE)

    # Änderungen

    def tun(self, befehl: str, angaben: Daten) -> Any:
        """Befehl ausführen. Geht etwas nicht, bleibt der Bestand, wie er war."""
        if (los := _BEFEHLE.get(befehl)) is None:
            raise LagerFehler(f"Unbekannter Befehl: {befehl}")
        return self._aendern(lambda: los(self, **angaben))

    def ersetzen(self, daten: Daten) -> None:
        """Ganzen Bestand austauschen (Backup)."""
        def los() -> None:
            # Nummern steigen weiter, sonst träfe „Rückgängig“ die falschen.
            self.daten = {**leer(), **daten, "naechste": max(daten["naechste"], self.daten["naechste"])}
        self._aendern(los)

    def rueckgaengig(self, marke: int) -> None:
        """Die Änderung `marke` zurücknehmen, sofern seitdem nichts dazukam."""
        if marke != self.marke or not self._frueher or self._frueher[-1][0] != marke:
            raise LagerFehler("Inzwischen hat sich etwas geändert, das geht nicht mehr zurück")
        naechste = self.daten["naechste"]
        self.daten = {**self._frueher.pop()[1], "naechste": naechste}
        self.marke += 1

    def druck_eintragen(self, druck: Daten) -> bool:
        """Druck eintragen und von den Rollen in den gemeldeten Slots abziehen.

        Hat der Drucker keinen Slot gemeldet oder ist der Slot hier frei, bleibt
        der Verbrauch offen, bis jemand die Rolle wählt.
        """
        teile = [(s["slot"], max(1, round(s["gramm"]))) for s in druck["slots"]
                 if 1 <= s["slot"] <= SLOTS and 0 < (s["gramm"] or 0) <= HOECHSTENS]
        schluessel = f"{druck['nummer']}|{druck['ende']}"
        if not teile or not self.daten["rollen"] or any(
                d["schluessel"] == schluessel for d in self.daten["drucke"]):
            return False

        def los() -> None:
            neu = {"id": self._nummer(), "schluessel": schluessel, "datei": druck["datei"][:200], "ende": druck["ende"],
                   "abbruch": druck["fortschritt"] if druck["ergebnis"] == "abgebrochen" else None, "teile": []}
            self.daten["drucke"].insert(0, neu)
            for slot, gramm in teile:
                teil = {"slot": slot, "gemeldet": druck["zuordnung"] == "gemeldet", "gramm": gramm,
                        "stand": OFFEN, "rolle": None, "folge": 0, "vorher": None, "nachher": None}
                neu["teile"].append(teil)
                rolle = self._im_slot(slot) if teil["gemeldet"] else None
                if rolle is not None:
                    self._buchen(teil, rolle)
            del self.daten["drucke"][DRUCKE:]
        self._aendern(los)
        return True

    def _aendern(self, los: Callable[[], Any]) -> Any:
        vorher = deepcopy(self.daten)
        try:
            ergebnis = los()
        except TypeError as err:
            self.daten = vorher
            raise LagerFehler("Unvollständige Angaben") from err
        except Exception:
            self.daten = vorher
            raise
        self.marke += 1
        self._frueher.append((self.marke, vorher))
        return ergebnis

    # Nachschlagen

    def fotos(self) -> set[str]:
        """Alle Fotos, die noch gebraucht werden, auch für „Rückgängig“."""
        return {s["foto"] for d in (self.daten, *(d for _, d in self._frueher))
                for s in d["sorten"] if s["foto"]}

    def _nummer(self) -> int:
        nummer = self.daten["naechste"]
        self.daten["naechste"] = nummer + 1
        return nummer

    def _finde(self, liste: str, nummer: Any, was: str) -> Daten:
        for eintrag in self.daten[liste]:
            if eintrag["id"] == nummer:
                return eintrag
        raise LagerFehler(f"{was} gibt es nicht mehr")

    def _im_slot(self, slot: int) -> Daten | None:
        return next((r for r in self.daten["rollen"] if r["slot"] == slot), None)

    def _teil(self, druck: Any, teil: Any) -> Daten:
        teile = self._finde("drucke", druck, "Den Druck")["teile"]
        if not isinstance(teil, int) or not 0 <= teil < len(teile):
            raise LagerFehler("Den Verbrauch gibt es nicht mehr")
        return teile[teil]

    # Sorten

    def _sorte_speichern(self, sorte: Daten) -> int:
        angaben = {k: v for k, v in sorte.items() if k not in ("id", "angelegt")}
        if sorte.get("id") is not None:
            alt = self._finde("sorten", sorte["id"], "Die Sorte")
            alt.update(sorte_pruefen(angaben))
            return alt["id"]
        vorgabe = {feld: wert for feld, (_, wert, _) in SORTE.items()}
        neu = {"id": self._nummer(), **sorte_pruefen({**vorgabe, **angaben}), "angelegt": jetzt()}
        self.daten["sorten"].append(neu)
        self._rolle_neu(neu["id"])
        return neu["id"]

    def _sorte_loeschen(self, id: int) -> None:  # noqa: A002
        self.daten["sorten"].remove(self._finde("sorten", id, "Die Sorte"))
        for rolle in [r for r in self.daten["rollen"] if r["sorte"] == id]:
            self._rolle_loeschen(rolle["id"])
        self.daten["notizen"] = [n for n in self.daten["notizen"] if n["sorte"] != id]

    # Rollen

    def _status_setzen(self, rolle: Daten, status: str) -> None:
        rolle["status"] = status
        if VORGABE[status] is not None:
            rolle["rest"] = VORGABE[status]
        if status == LEER:
            rolle["slot"] = None

    def _rolle_neu(self, sorte: int) -> int:
        self._finde("sorten", sorte, "Die Sorte")
        nummer = self._nummer()
        self.daten["rollen"].append({"id": nummer, "sorte": sorte, "status": VOLL, "rest": VORGABE[VOLL],
                                     "slot": None, "tag": None, "angelegt": jetzt()})
        return nummer

    def _rolle_loeschen(self, id: int) -> None:  # noqa: A002
        self.daten["rollen"].remove(self._finde("rollen", id, "Die Rolle"))
        for druck in self.daten["drucke"]:
            for teil in druck["teile"]:
                if teil["rolle"] == id:
                    teil["rolle"] = None

    def _rolle_status(self, id: int, status: str) -> None:  # noqa: A002
        if status not in STATUS:
            raise LagerFehler("Den Status gibt es nicht")
        self._status_setzen(self._finde("rollen", id, "Die Rolle"), status)

    def _rolle_rest(self, id: int, rest: int) -> None:  # noqa: A002
        rolle = self._finde("rollen", id, "Die Rolle")
        try:
            rolle["rest"] = _zahl(0, HOECHSTENS)(rest)
        except ValueError:
            raise LagerFehler("Die Restmenge passt so nicht") from None

    def _rolle_ort(self, id: int, slot: int | None, alte: str = "regal") -> None:  # noqa: A002
        """In einen Slot legen, mit None ins Regal.

        `alte` sagt, was mit der Rolle passiert, die schon dort steckt:
        „regal“, „leer“ oder „tausch“ (kommt dahin, wo die neue war).
        """
        rolle = self._finde("rollen", id, "Die Rolle")
        if slot is not None and (not isinstance(slot, int) or isinstance(slot, bool) or not 1 <= slot <= SLOTS):
            raise LagerFehler("Den Slot gibt es nicht")
        if alte not in ("regal", "leer", "tausch"):
            raise LagerFehler("Wohin mit der alten Rolle?")
        dort = self._im_slot(slot) if slot is not None else None
        if dort is not None and dort is not rolle:
            if alte == "leer":
                self._status_setzen(dort, LEER)
            else:
                dort["slot"] = rolle["slot"] if alte == "tausch" else None
        rolle["slot"] = slot

    # Notizen

    def _notiz_neu(self, sorte: int, sterne: int, text: str) -> None:
        self._finde("sorten", sorte, "Die Sorte")
        try:
            sterne, text = _zahl(0, 5)(sterne), _text(2000)(text)
        except ValueError:
            raise LagerFehler("Die Notiz passt so nicht") from None
        if not sterne and not text:
            raise LagerFehler("Die Notiz ist leer")
        self.daten["notizen"].append({"id": self._nummer(), "sorte": sorte, "datum": jetzt(), "sterne": sterne, "text": text})

    def _notiz_loeschen(self, id: int) -> None:  # noqa: A002
        self.daten["notizen"].remove(self._finde("notizen", id, "Die Notiz"))

    # Drucke

    def _teil_zuordnen(self, druck: int, teil: int, rolle: int) -> None:
        eintrag = self._teil(druck, teil)
        ziel = self._finde("rollen", rolle, "Die Rolle")
        self._zurueckgeben(eintrag)
        self._buchen(eintrag, ziel)

    def _teil_nicht(self, druck: int, teil: int) -> None:
        eintrag = self._teil(druck, teil)
        self._zurueckgeben(eintrag)
        eintrag.update(stand=NICHT, rolle=None, vorher=None, nachher=None)

    def _buchungen(self) -> list[Daten]:
        return [t for d in self.daten["drucke"] for t in d["teile"] if t["stand"] == GEBUCHT]

    def _buchen(self, teil: Daten, rolle: Daten) -> None:
        folge = max((t["folge"] for t in self._buchungen()), default=0) + 1
        vorher = _stand(rolle)
        nachher = _minus(vorher, teil["gramm"])
        rolle.update(nachher)
        teil.update(stand=GEBUCHT, rolle=rolle["id"], folge=folge, vorher=vorher, nachher=nachher)

    def _zurueckgeben(self, teil: Daten) -> None:
        """Der Rolle zurückgeben, was `teil` abgezogen hat.

        Spätere Abzüge bleiben und werden neu gerechnet. Wurde Status oder
        Restmenge seitdem von Hand geändert, gilt dieser Stand.
        """
        rolle = next((r for r in self.daten["rollen"] if r["id"] == teil["rolle"]), None)
        if teil["stand"] != GEBUCHT or rolle is None:
            return
        spaeter = sorted((t for t in self._buchungen() if t["rolle"] == rolle["id"] and t["folge"] > teil["folge"]),
                         key=lambda t: t["folge"])
        kette = [teil, *spaeter]
        if any(a["nachher"] != b["vorher"] for a, b in zip(kette, spaeter)) or kette[-1]["nachher"] != _stand(rolle):
            return
        stand = teil["vorher"]
        for t in spaeter:
            nachher = _minus(stand, t["gramm"])
            t.update(vorher=stand, nachher=nachher)
            stand = nachher
        rolle.update(stand)


_BEFEHLE: dict[str, Callable[..., Any]] = {
    name: getattr(Lager, f"_{name}") for name in (
        "sorte_speichern", "sorte_loeschen", "rolle_neu", "rolle_loeschen", "rolle_status", "rolle_rest", "rolle_ort",
        "notiz_neu", "notiz_loeschen", "teil_zuordnen", "teil_nicht")
}
