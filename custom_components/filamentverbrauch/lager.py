"""Bestand: Sorten, Rollen, Slots und Drucke. Ohne Home Assistant.

Die Regeln sind dieselben wie in der App „Filament-Regal“. Alle Änderungen
laufen über `Lager.tun` (von der Seite), `Lager.abgleichen` (von der App) oder
`Lager.druck_eintragen` (nach einem Druck).
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable
from copy import deepcopy
from datetime import date, datetime, tzinfo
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
ADRESSE = re.compile(r"https?://[^\s/]+\.\S+")
LAENGE = {"hersteller": 100, "linie": 100, "material": 40, "farbe": 100, "kommentar": 10000}

ORTE = 30
"""Mehr Lagerorte nimmt die Seite nicht an."""

MONATE = 24
"""Längste Frist zum Trocknen."""

APP_NUMMERN = 10**12
"""Ab hier vergibt die App Nummern für Neues, darunter `Lager`. So treffen sie sich nie."""

type Daten = dict[str, Any]


class LagerFehler(Exception):
    """Die Änderung geht nicht. Der Text ist für die Oberfläche."""


def jetzt() -> int:
    """Millisekunden, wie in der App."""
    return int(time() * 1000)


def leer() -> Daten:
    """Ein Bestand ohne Inhalt.

    `backup` = Zeitpunkt des eingespielten Backups, `verbrauch` = was nach
    Drucken abgezogen wurde (Statistik), `fruehere` = gelöschte Sorten, die
    darin noch vorkommen. `trocknen` = Frist je Material in Monaten, was fehlt,
    ist aus. `notizen` ist seit 0.4.1 immer leer, siehe
    `Lager._notizen_einarbeiten`.
    """
    return {"sorten": [], "rollen": [], "notizen": [], "drucke": [], "naechste": 1, "backup": None,
            "orte": [], "trocknen": {"PETG": 3}, "verbrauch": [], "fruehere": []}


FUER_DIE_APP = ("sorten", "rollen", "orte", "trocknen", "notizen", "drucke", "naechste", "backup", "verbrauch", "fruehere")
NICHT_IM_BACKUP = ("lager", "von_hand", "getrocknet")
"""Angaben an der Rolle, die im Backup der App fehlen können."""


def naechste(nummern: Iterable[int]) -> int:
    """Erste freie eigene Nummer. Nummern aus der App zählen nicht mit."""
    return max((n for n in nummern if n < APP_NUMMERN), default=0) + 1


def adresse(text: Any) -> str:
    """Kauflink aus einem Text. Aus dem Shop geteilt, steht oft der Titel des Artikels davor."""
    return (ADRESSE.findall(str(text or "")) or [""])[-1]


# Angaben prüfen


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


def _datum(wert: Any) -> str | None:
    if wert is not None and not (isinstance(wert, str) and date.fromisoformat(wert).isoformat() == wert):
        raise ValueError
    return wert


def _foto(wert: Any) -> str | None:
    if wert is not None and not (isinstance(wert, str) and FOTONAME.fullmatch(wert)):
        raise ValueError
    return wert


SORTE: dict[str, tuple[str, Any, Callable[[Any], Any]]] = {
    # Feld: (Bezeichnung, Vorgabe, Prüfung)
    "hersteller": ("Hersteller", "", _text(LAENGE["hersteller"])),
    "linie": ("Produktlinie", "", _text(LAENGE["linie"])),
    "material": ("Material", "PLA", _text(LAENGE["material"], pflicht=True)),
    "farbe": ("Farbname", "", _text(LAENGE["farbe"], pflicht=True)),
    "hex": ("Farbe", "#9E9E9E", _muster(r"#[0-9A-Fa-f]{6}", leer_erlaubt=False)),
    "durchmesser": ("Durchmesser", 1.75, _zahl(0.5, 5, float)),
    "duese": ("Düse", None, _zahl(0, 600, leer_erlaubt=True)),
    "bett": ("Bett", None, _zahl(0, 300, leer_erlaubt=True)),
    "gewicht": ("Volle Rolle", 1000, _zahl(1, 50000, leer_erlaubt=True)),
    "leergewicht": ("Leere Spule", None, _zahl(0, HOECHSTENS, leer_erlaubt=True)),
    "link": ("Kauflink", "", _muster(r"https?://\S{1,2000}")),
    "foto": ("Foto", None, _foto),
    "nicht_mehr": ("Nicht mehr kaufen", False, _schalter),
    "min_voll": ("Mindestbestand", 0, _zahl(0, MIN_VOLL_MAX)),
    "kommentar": ("Kommentar", "", _text(LAENGE["kommentar"])),
    "datenbank": ("Link zur Datenbank", "", _muster(r"https?://\S{1,2000}")),
}
"""`datenbank` gibt es nur auf der Seite, die App kennt den Link nicht. Ohne `leergewicht` gilt die Vorgabe des Herstellers."""


def _aus(erlaubt: tuple[str, ...]) -> Callable[[Any], str]:
    def pruefen(wert: Any) -> str:
        if wert not in erlaubt:
            raise ValueError
        return wert
    return pruefen


def _tag(wert: Any) -> str | None:
    if wert is not None and not (isinstance(wert, str) and re.fullmatch(r"[0-9A-Za-z]{1,64}", wert)):
        raise ValueError
    return wert


BENUTZT = ("zuerst", "zuletzt")
"""Tage, an denen eine Rolle benutzt wurde, „JJJJ-MM-TT“ oder None."""

ROLLE: dict[str, Callable[[Any], Any]] = {
    "status": _aus(STATUS),
    "rest": _zahl(0, HOECHSTENS, leer_erlaubt=True),
    "slot": _zahl(1, SLOTS, leer_erlaubt=True),
    "tag": _tag,
    "angelegt": _zahl(1, 2**53),
    **dict.fromkeys(BENUTZT, _datum),
    "getrocknet": _datum,
}


def _stand_oder_leer(wert: Any) -> Daten | None:
    if wert is None:
        return None
    return {"status": ROLLE["status"](wert["status"]), "rest": ROLLE["rest"](wert["rest"])}


TEIL: dict[str, Callable[[Any], Any]] = {
    "stand": _aus((OFFEN, GEBUCHT, NICHT)),
    "rolle": _zahl(1, 2**53, leer_erlaubt=True),
    "folge": _zahl(0, 2**53),
    "vorher": _stand_oder_leer,
    "nachher": _stand_oder_leer,
}
"""Was ein Druck an einem Slot verbucht hat."""


NOTIZ: dict[str, Callable[[Any], Any]] = {
    "datum": _zahl(0, 10**14),
    "text": lambda text: str(text or "").strip(),
}
"""Notizen gab es bis 0.4.0 und in der App bis Build 18."""


def brauchbar(regeln: dict[str, Callable[[Any], Any]], angaben: Daten) -> Daten:
    """Was passt, der Rest fehlt. Für Angaben der App, bei denen niemand mehr nachbessern kann."""
    fertig = {}
    for feld, pruefen in regeln.items():
        if feld in angaben:
            try:
                fertig[feld] = pruefen(angaben[feld])
            except ValueError:
                pass
    return fertig


def _sorte_der_app(angaben: Daten) -> Daten:
    angaben = {f: w.strip()[:LAENGE[f]] if f in LAENGE and isinstance(w, str) else w for f, w in angaben.items()}
    if "link" in angaben:
        angaben["link"] = adresse(angaben["link"])
    return brauchbar({feld: pruefen for feld, (_, _, pruefen) in SORTE.items()}, angaben)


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


def _erkennung(sorte: Daten) -> tuple[Any, ...]:
    """Woran sich eine Sorte im Backup wiedererkennen lässt. Die Nummer allein kann inzwischen eine andere haben."""
    return tuple(sorte[f] for f in ("id", "hersteller", "linie", "farbe"))


# Rechnen


def _stand(rolle: Daten) -> Daten:
    return {"status": rolle["status"], "rest": rolle["rest"]}


def _minus(stand: Daten, gramm: int) -> Daten:
    """Stand nach einem Verbrauch.

    Der Status passt sich an, wird dabei aber nie besser. „Leer“ und
    „Nachschub nötig“ setzt nur der Mensch; sie stehen in STATUS hinter „Fast
    leer“ und bleiben deshalb.
    """
    rest = stand["rest"] if stand["rest"] is not None else VORGABE[stand["status"]]
    if rest is None:
        return stand
    rest = max(0, rest - gramm)
    passend = ANGEBROCHEN if rest > 650 else HALB if rest > 250 else FAST_LEER
    return {"status": max(stand["status"], passend, key=STATUS.index), "rest": rest}


class Lager:
    """Der Bestand mit allen Änderungen."""

    def __init__(self, daten: Daten | None = None, zone: tzinfo | None = None) -> None:
        self.daten: Daten = {**leer(), **(daten or {})}
        self._zone = zone
        self.marke = 0
        """Zählt jede Änderung. Damit lässt sich genau die letzte zurücknehmen."""
        self._frueher: deque[tuple[int, Daten]] = deque(maxlen=SCHRITTE)
        self._ergaenzen()
        self._notizen_einarbeiten()
        self._nachfuehren([])

    # Änderungen

    def tun(self, befehl: str, angaben: Daten) -> Any:
        """Befehl ausführen. Geht etwas nicht, bleibt der Bestand, wie er war."""
        if (los := _BEFEHLE.get(befehl)) is None:
            raise LagerFehler(f"Unbekannter Befehl: {befehl}")
        return self._aendern(lambda: los(self, **angaben))

    def abgleichen(self, aenderungen: Daten) -> None:
        """Änderungen der App übernehmen: Neues, einzelne geänderte Felder, Gelöschtes.

        Was die App nicht geändert hat, schickt sie nicht. Bei demselben Feld
        gilt ihr Wert. Was es hier nicht mehr gibt, bleibt weg. Dieselben
        Änderungen noch einmal zu schicken, schadet nicht.
        """
        try:
            self._aendern(lambda: self._uebernehmen(**aenderungen))
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            raise LagerFehler("Unvollständige Angaben") from err

    def ersetzen(self, daten: Daten) -> None:
        """Ganzen Bestand austauschen (Backup)."""
        def los() -> None:
            # Nummern steigen weiter, sonst träfe „Rückgängig“ die falschen. Was im Backup fehlt, bleibt, wie es hier ist.
            alt = self.daten
            self.daten = {**alt, **daten, "naechste": max(daten["naechste"], alt["naechste"])}
            vorher = {(r["id"], r["sorte"]): r for r in alt["rollen"]}
            geblieben = set()
            for rolle in self.daten["rollen"]:
                if gleiche := vorher.get((rolle["id"], rolle["sorte"])):
                    geblieben.add(rolle["id"])
                    rolle.update({f: gleiche[f] for f in NICHT_IM_BACKUP if f in gleiche and f not in rolle})
            bekannt = {_erkennung(s): s for s in alt["sorten"]}
            for sorte in self.daten["sorten"]:
                if gleiche := bekannt.get(_erkennung(sorte)):
                    sorte.setdefault("datenbank", gleiche["datenbank"])
                    if sorte.get("leergewicht") is None:
                        sorte["leergewicht"] = gleiche["leergewicht"]
            for v in self.daten["verbrauch"]:
                if v["rolle"] not in geblieben:
                    v["rolle"] = None
            self._ergaenzen()
            self._notizen_einarbeiten()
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
                    self._buchen(neu, teil, rolle)
            del self.daten["drucke"][DRUCKE:]
        self._aendern(los)
        return True

    def _aendern(self, los: Callable[[], Any]) -> Any:
        vorher = deepcopy(self.daten)
        try:
            ergebnis = los()
            self._nachfuehren(vorher["sorten"])
        except TypeError as err:
            self.daten = vorher
            raise LagerFehler("Unvollständige Angaben") from err
        except Exception:
            self.daten = vorher
            raise
        self.marke += 1
        self._frueher.append((self.marke, vorher))
        return ergebnis

    # Was sich aus den Drucken ergibt

    def _nachfuehren(self, sorten_vorher: list[Daten]) -> None:
        self._statistik_nachfuehren(sorten_vorher)
        self._benutzt_nachfuehren()

    def _benutzt_nachfuehren(self) -> None:
        """Zuerst und zuletzt benutzt: von Hand eingetragen (`von_hand`), sonst aus den Drucken."""
        tage: dict[int, list[str]] = {}
        for v in self.daten["verbrauch"]:
            tage.setdefault(v["rolle"], []).append(v["tag"])
        for rolle in self.daten["rollen"]:
            gedruckt = tage.get(rolle["id"], ())
            benutzt = dict(zip(BENUTZT, (min(gedruckt, default=None), max(gedruckt, default=None))))
            # Bucht die App um, schickt sie die Daten mit. Was die Drucke ohnehin sagen, ist keine Handarbeit.
            hand = {f: t for f, t in rolle.pop("von_hand", {}).items() if t != benutzt[f]}
            rolle.update(benutzt | hand)
            if hand:
                rolle["von_hand"] = hand

    def _statistik_nachfuehren(self, sorten_vorher: list[Daten]) -> None:
        """Verbrauch je Sorte und Rolle an die Drucke anpassen.

        Solange ein Druck in der Liste steht, kann sich noch ändern, von
        welcher Rolle er kam. Danach bleibt sein Verbrauch, wie er ist, ebenso
        wenn Rolle oder Sorte gelöscht werden.
        """
        d = self.daten
        sorte_von = {r["id"]: r["sorte"] for r in d["rollen"]}
        gemerkt = {(v["druck"], v["teil"]): v["sorte"] for v in d["verbrauch"]}
        in_der_liste = {druck["schluessel"] for druck in d["drucke"]}
        verbrauch = [{"rolle": None, **v} for v in d["verbrauch"] if v["druck"] not in in_der_liste]
        for druck in d["drucke"]:
            for i, teil in enumerate(druck["teile"]):
                sorte = sorte_von.get(teil["rolle"]) or gemerkt.get((druck["schluessel"], i))
                if teil["stand"] == GEBUCHT and sorte is not None:
                    verbrauch.append({"druck": druck["schluessel"], "teil": i, "tag": druck["ende"][:10],
                                      "sorte": sorte, "rolle": teil["rolle"], "gramm": teil["gramm"]})
        d["verbrauch"] = verbrauch

        da = {s["id"] for s in d["sorten"]}
        fehlt = {v["sorte"] for v in verbrauch} - da
        bekannt = {s["id"]: s for s in (*sorten_vorher, *d["fruehere"])}
        d["fruehere"] = [{f: bekannt[n][f] for f in ("id", "hersteller", "linie", "farbe", "hex")} for n in sorted(fehlt) if n in bekannt]

    # Nachschlagen

    def fuer_app(self) -> Daten:
        """Was die App bekommt. Links zur Datenbank und von Hand gesetzte Tage kennt sie nicht."""
        return {**{k: self.daten[k] for k in FUER_DIE_APP},
                "sorten": [{k: w for k, w in s.items() if k != "datenbank"} for s in self.daten["sorten"]],
                "rollen": [{**{k: w for k, w in r.items() if k != "von_hand"}, "lager": r.get("lager")} for r in self.daten["rollen"]]}

    def fuer_orca(self) -> list[Daten]:
        """Was in den Slots steckt, im Format der Slot-Datei der App, dazu der Rest in g.

        Ist der Rest einer der Werte, die der Status setzt, gilt er als
        geschätzt. „Voll“ zählt nicht dazu, da stimmt er.
        """
        sorten = {s["id"]: s for s in self.daten["sorten"]}
        felder = {"manufacturer": "hersteller", "productLine": "linie", "material": "material", "colorName": "farbe", "colorHex": "hex"}
        slots = []
        for rolle in sorted((r for r in self.daten["rollen"] if r["slot"]), key=lambda r: r["slot"]):
            rest = VORGABE[rolle["status"]] if rolle["rest"] is None else rolle["rest"]
            slots.append({"slot": rolle["slot"], **{k: sorten[rolle["sorte"]][f] for k, f in felder.items()},
                          "remaining": rest, "estimated": rest in VORGABE.values() and rest != VORGABE[VOLL]})
        return slots

    def reicht_nicht(self, bedarf: dict[int, float]) -> list[str]:
        """Eine Zeile je Slot, dessen Rolle für `bedarf` (g je Slot) zu wenig hat. Gerechnet wird wie im Orca-Plugin."""
        zeilen = []
        for s in self.fuer_orca():
            gramm, rest = round(bedarf.get(s["slot"], 0)), s["remaining"]
            if rest is not None and gramm > rest:
                zeilen.append(f"Slot {s['slot']} ({s['colorName']}) braucht {gramm} g, es sind noch {'ca. ' if s['estimated'] else ''}{rest} g da.")
        return zeilen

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

    def _notizen_einarbeiten(self) -> None:
        """Notizen aus alten Ständen in den Kommentar der Sorte schreiben, die älteste zuerst.

        Die Liste selbst bleibt leer stehen, die App bis Build 18 erwartet sie.
        """
        for notiz in sorted(self.daten["notizen"], key=lambda n: (n["datum"], n["id"])):
            self._notiz_anhaengen(notiz)
        self.daten["notizen"] = []

    def _notiz_anhaengen(self, angaben: Daten) -> None:
        """Eine Notiz als „TT.MM.JJJJ: Text“ in den Kommentar, wenn sie dort noch nicht steht."""
        sorte = self._suche("sorten", angaben.get("sorte"))
        notiz = {"datum": 0, "text": ""} | brauchbar(NOTIZ, angaben)
        if sorte is None or not (zeile := notiz["text"]):
            return
        if notiz["datum"]:
            zeile = f"{datetime.fromtimestamp(notiz['datum'] / 1000, self._zone):%d.%m.%Y}: {zeile}"
        if f"\n{zeile}\n" not in f"\n{sorte['kommentar']}\n":
            sorte["kommentar"] = f"{sorte['kommentar']}\n{zeile}".strip()[:LAENGE["kommentar"]]

    def _ergaenzen(self) -> None:
        """Felder, die es in älteren Ständen noch nicht gab."""
        for sorte in self.daten["sorten"]:
            for feld in ("kommentar", "datenbank", "leergewicht"):
                sorte.setdefault(feld, SORTE[feld][1])
        for rolle in self.daten["rollen"]:
            rolle.setdefault("getrocknet", None)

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
                                     "slot": None, "tag": None, "angelegt": jetzt(), "zuerst": None, "zuletzt": None, "getrocknet": None})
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

    def _rolle_wiegen(self, id: int, gewogen: int, leer: int) -> None:  # noqa: A002
        """Restmenge aus dem Gewicht samt Spule. Das Gewicht der leeren Spule merkt sich die Sorte."""
        rolle = self._finde("rollen", id, "Die Rolle")
        try:
            gewogen, leer = _zahl(0, 2 * HOECHSTENS)(gewogen), _zahl(0, HOECHSTENS)(leer)
        except ValueError:
            raise LagerFehler("Das Gewicht passt so nicht") from None
        self._rolle_rest(id, max(0, gewogen - leer))
        self._finde("sorten", rolle["sorte"], "Die Sorte")["leergewicht"] = leer

    def _rolle_daten(self, id: int, **daten: Any) -> None:  # noqa: A002
        """„angelegt“ (ms), „zuerst“, „zuletzt“ und „getrocknet“ (Tag) von Hand.

        „zuerst“ und „zuletzt“ kommen mit None wieder aus den Drucken.
        """
        rolle = self._finde("rollen", id, "Die Rolle")
        if not daten.keys() <= {"angelegt", *BENUTZT, "getrocknet"}:
            raise TypeError
        try:
            daten = {feld: ROLLE[feld](wert) for feld, wert in daten.items()}
        except ValueError:
            raise LagerFehler("Das Datum passt so nicht") from None
        self._rolle_aendern(rolle, daten)

    def _rolle_aendern(self, rolle: Daten, angaben: Daten) -> None:
        """Geprüfte Angaben übernehmen. Wann sie benutzt wurde, gilt dann als von Hand eingetragen."""
        hand = rolle.setdefault("von_hand", {})
        for feld, wert in angaben.items():
            if feld not in BENUTZT:
                rolle[feld] = wert
            elif wert is None:
                hand.pop(feld, None)
            else:
                hand[feld] = wert

    def _rolle_ort(self, id: int, slot: int | None, alte: str = "regal", **mehr: int | None) -> None:  # noqa: A002
        """In einen Slot legen, mit None zurück an ihren Lagerort.

        `alte` sagt, was mit der Rolle passiert, die schon dort steckt:
        „regal“ (an ihren Lagerort), „leer“ oder „tausch“ (kommt dahin, wo die
        neue war). `lager` ändert den Lagerort, None ist das Regal.
        """
        rolle = self._finde("rollen", id, "Die Rolle")
        if "lager" in mehr:
            self._hinlegen(rolle, mehr.pop("lager"))
        if mehr:
            raise TypeError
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

    def _trocknen_frist(self, material: str, monate: int) -> None:
        """Nach so vielen Monaten ans Trocknen erinnern, 0 = nie."""
        try:
            material, monate = _text(LAENGE["material"], pflicht=True)(material).upper(), _zahl(0, MONATE)(monate)
        except ValueError:
            raise LagerFehler("Die Frist passt so nicht") from None
        self.daten["trocknen"].pop(material, None)
        if monate:
            self.daten["trocknen"][material] = monate

    # Lagerorte. Ohne Eintrag liegt eine Rolle im Regal, das gibt es immer.

    def _hinlegen(self, rolle: Daten, ort: Any) -> None:
        """Lagerort der Rolle ändern, None ist das Regal."""
        if ort is None:
            rolle.pop("lager", None)
        else:
            rolle["lager"] = self._finde("orte", ort, "Den Lagerort")["id"]

    def _ort_name(self, name: Any, eigener: int | None = None) -> str:
        try:
            name = _text(40, pflicht=True)(name)
        except ValueError:
            raise LagerFehler("Der Name passt so nicht, höchstens 40 Zeichen") from None
        vergeben = {o["name"].casefold() for o in self.daten["orte"] if o["id"] != eigener}
        if name.casefold() in vergeben | {"regal", "drucker"} or re.fullmatch(r"slot \d", name.casefold()):
            raise LagerFehler(f"„{name}“ gibt es schon")
        return name

    def _ort_neu(self, name: str) -> int:
        name = self._ort_name(name)
        if len(self.daten["orte"]) >= ORTE:
            raise LagerFehler(f"Mehr als {ORTE} Lagerorte gehen nicht")
        nummer = self._nummer()
        self.daten["orte"].append({"id": nummer, "name": name})
        return nummer

    def _ort_umbenennen(self, id: int, name: str) -> None:  # noqa: A002
        self._finde("orte", id, "Den Lagerort")["name"] = self._ort_name(name, id)

    def _ort_loeschen(self, id: int) -> None:  # noqa: A002
        self.daten["orte"].remove(self._finde("orte", id, "Den Lagerort"))
        for rolle in self.daten["rollen"]:
            if rolle.get("lager") == id:
                del rolle["lager"]

    # Abgleich mit der App

    def _uebernehmen(self, neu: Daten | None = None, geaendert: Daten | None = None, weg: Daten | None = None) -> None:
        neu, geaendert, weg = ({**(teil if teil is not None else {})} for teil in (neu, geaendert, weg))

        for e in neu.get("sorten", ()):
            if (sorte := self._suche("sorten", e["id"])) is None:
                sorte = self._neu_aus_app("sorten", e, {f: vorgabe for f, (_, vorgabe, _) in SORTE.items()} | {"farbe": "Ohne Namen"})
            sorte.update(_sorte_der_app(e))
        for e in geaendert.get("sorten", ()):
            if sorte := self._suche("sorten", e["id"]):
                sorte.update(_sorte_der_app(e))

        umgelegt: dict[str, list[Daten]] = {"slot": [], "tag": []}
        for e in neu.get("rollen", ()):
            if self._suche("rollen", e["id"]) is None and self._suche("sorten", e.get("sorte")):
                self._neu_aus_app("rollen", e, {"sorte": e["sorte"], "status": VOLL, "rest": None, "slot": None, "tag": None, "getrocknet": None})
        for e in [*neu.get("rollen", ()), *geaendert.get("rollen", ())]:
            if (rolle := self._suche("rollen", e["id"])) is None:
                continue
            angaben = brauchbar(ROLLE, e)
            self._rolle_aendern(rolle, {**angaben, "sorte": self._sorte_oder(e, rolle)})
            # Einen Ort, den es hier nicht (mehr) gibt, übergehen: Dann liegt sie, wo sie lag.
            ort = brauchbar({"lager": _zahl(1, 2**53, leer_erlaubt=True)}, e)
            if ort and (ort["lager"] is None or self._suche("orte", ort["lager"])):
                self._hinlegen(rolle, ort["lager"])
            for feld, rollen in umgelegt.items():
                if feld in angaben:
                    rollen.append(rolle)
        for feld, rollen in umgelegt.items():
            self._nur_einmal(feld, rollen)

        for e in neu.get("notizen", ()):
            self._notiz_anhaengen(e)

        for e in geaendert.get("drucke", ()):
            druck = next((d for d in self.daten["drucke"] if d["schluessel"] == e["schluessel"]), None)
            if druck is not None and len(druck["teile"]) == len(e["teile"]):
                neue = [brauchbar(TEIL, {**teil}) for teil in e["teile"]]
                if all(len(teil) == len(TEIL) for teil in neue):
                    for teil, stand in zip(druck["teile"], neue):
                        teil.update(stand)

        for liste, los in (("rollen", self._rolle_loeschen), ("sorten", self._sorte_loeschen)):
            for nummer in weg.get(liste, ()):
                if self._suche(liste, nummer):
                    los(nummer)

    def _sorte_oder(self, angaben: Daten, eintrag: Daten) -> int:
        """Sorte aus den Angaben, wenn es sie gibt."""
        return angaben["sorte"] if self._suche("sorten", angaben.get("sorte")) else eintrag["sorte"]

    def _suche(self, liste: str, nummer: Any) -> Daten | None:
        return next((e for e in self.daten[liste] if e["id"] == nummer), None)

    def _neu_aus_app(self, liste: str, angaben: Daten, vorgabe: Daten) -> Daten:
        nummer = _zahl(1, 2**53)(angaben["id"])
        angelegt = brauchbar({"angelegt": _zahl(1, 2**53)}, angaben).get("angelegt", jetzt())
        eintrag = {"id": nummer, **vorgabe, "angelegt": angelegt}
        self.daten[liste].append(eintrag)
        self.daten["naechste"] = max(self.daten["naechste"], naechste([nummer]))
        return eintrag

    def _nur_einmal(self, feld: str, zuerst: list[Daten]) -> None:
        """Slot und Tag gibt es je nur an einer Rolle. Die aus der App haben Vorrang."""
        vergeben = set()
        for rolle in [*zuerst, *(r for r in self.daten["rollen"] if r not in zuerst)]:
            if rolle[feld] in vergeben:
                rolle[feld] = None
            elif rolle[feld] is not None:
                vergeben.add(rolle[feld])

    # Drucke

    def _teil_zuordnen(self, druck: int, teil: int, rolle: int) -> None:
        eintrag = self._teil(druck, teil)
        ziel = self._finde("rollen", rolle, "Die Rolle")
        self._zurueckgeben(eintrag)
        self._buchen(self._suche("drucke", druck), eintrag, ziel)

    def _teil_nicht(self, druck: int, teil: int) -> None:
        eintrag = self._teil(druck, teil)
        self._zurueckgeben(eintrag)
        eintrag.update(stand=NICHT, rolle=None, vorher=None, nachher=None)

    def _buchungen(self) -> list[Daten]:
        return [t for d in self.daten["drucke"] for t in d["teile"] if t["stand"] == GEBUCHT]

    def _buchen(self, druck: Daten, teil: Daten, rolle: Daten) -> None:
        folge = max((t["folge"] for t in self._buchungen()), default=0) + 1
        vorher = _stand(rolle)
        nachher = _minus(vorher, teil["gramm"])
        rolle.update(nachher)
        teil.update(stand=GEBUCHT, rolle=rolle["id"], folge=folge, vorher=vorher, nachher=nachher)
        hand = rolle.get("von_hand", {})
        if "zuletzt" in hand and hand["zuletzt"] <= druck["ende"][:10]:
            del hand["zuletzt"]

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
        "sorte_speichern", "sorte_loeschen", "rolle_neu", "rolle_loeschen", "rolle_status", "rolle_rest", "rolle_wiegen", "rolle_ort",
        "rolle_daten", "trocknen_frist", "teil_zuordnen", "teil_nicht", "ort_neu", "ort_umbenennen", "ort_loeschen")
}
