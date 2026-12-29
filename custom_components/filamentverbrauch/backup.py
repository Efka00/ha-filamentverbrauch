"""ZIP-Backup der App „Filament-Regal“ lesen. Ohne Home Assistant.

Aufbau: `data.json` (Sorten, Rollen, bis Build 18 auch Notizen) und
`photos/<datei>`. Unklare Einträge werden behandelt wie in der App.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, BinaryIO
import zipfile

from . import lager

KENNUNG = "filamentRegalBackup"
FORMAT = 1
STATUS = {"VOLL": lager.VOLL, "ANGEBROCHEN": lager.ANGEBROCHEN, "HALB_VOLL": lager.HALB, "FAST_LEER": lager.FAST_LEER,
          "LEER": lager.LEER, "NACHKAUFEN": lager.NACHKAUFEN}
GROESSTE_DATEI = 50 * 1024 * 1024
FELDER = {"hersteller": "manufacturer", "linie": "productLine", "material": "material", "farbe": "colorName", "hex": "colorHex",
          "durchmesser": "diameter", "duese": "nozzleTemp", "bett": "bedTemp", "gewicht": "spoolWeight", "leergewicht": "emptyWeight", "link": "buyUrl",
          "foto": "photo", "nicht_mehr": "noRebuy", "kommentar": "comment"}
OHNE_ANGABE = {"gewicht": None}
BENUTZT = {"zuerst": "firstUsed", "zuletzt": "lastUsed"}


class BackupFehler(Exception):
    """Die Datei lässt sich nicht einspielen. Der Text ist für die Oberfläche."""


@dataclass
class Backup:
    """Inhalt eines Backups."""

    daten: dict[str, Any]
    fotos: dict[str, bytes]
    erstellt: int


def lesen(datei: Path | BinaryIO) -> Backup:
    """Backup prüfen und umrechnen."""
    try:
        with zipfile.ZipFile(datei) as z:
            inhalt = {i.filename: i for i in z.infolist()}
            if "data.json" not in inhalt:
                raise BackupFehler("Das ist kein Backup aus Filament-Regal (data.json fehlt)")
            wurzel = json.loads(_auspacken(z, inhalt["data.json"]))
            fotos = {}
            for name, info in inhalt.items():
                kurz = name.removeprefix("photos/")
                if name.startswith("photos/") and lager.FOTONAME.fullmatch(kurz):
                    fotos[kurz] = _auspacken(z, info)
        return _umrechnen(wurzel, fotos)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError) as err:
        raise BackupFehler("Die Datei ist kein lesbares ZIP") from err
    except (ValueError, TypeError, KeyError, AttributeError) as err:
        raise BackupFehler("Das Backup ist beschädigt") from err


def _auspacken(z: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
    if info.file_size > GROESSTE_DATEI:
        raise BackupFehler(f"{info.filename} ist zu groß")
    return z.read(info)


def _umrechnen(wurzel: dict[str, Any], fotos: dict[str, bytes]) -> Backup:
    if KENNUNG not in wurzel:
        raise BackupFehler("Das ist kein Backup aus Filament-Regal")
    if wurzel[KENNUNG] > FORMAT:
        raise BackupFehler("Das Backup stammt aus einer neueren App. Bitte erst die Integration aktualisieren")
    sorten: dict[int, dict[str, Any]] = {}
    for o in wurzel.get("filaments") or []:
        sorten.setdefault(int(o["id"]), _sorte(o, fotos))

    rollen: dict[int, dict[str, Any]] = {}
    slots: set[int] = set()
    tags: set[str] = set()
    for o in wurzel.get("spools") or []:
        if o["filamentId"] not in sorten or o["id"] in rollen:
            continue
        slot, tag, rest = o.get("slot"), o.get("nfcId") or None, o.get("remainingWeight")
        slot = slot if slot in range(1, lager.SLOTS + 1) and slot not in slots else None
        tag = tag if tag not in tags else None
        slots.add(slot)
        tags.add(tag)
        rollen[o["id"]] = {"id": int(o["id"]), "sorte": o["filamentId"], "status": STATUS.get(o.get("status"), lager.VOLL),
                           "rest": None if rest is None else max(0, int(rest)), "slot": slot, "tag": tag, "angelegt": o.get("createdAt") or 0}
        benutzt = lager.brauchbar({f: lager.ROLLE[f] for f in BENUTZT}, {f: o.get(feld) for f, feld in BENUTZT.items()})
        if hand := {f: tag_ for f, tag_ in benutzt.items() if tag_}:
            rollen[o["id"]]["von_hand"] = hand
        # Backups bis Build 23 kennen es nicht. Fehlt es, bleibt, was hier an der Rolle steht.
        if tag_ := lager.brauchbar({"getrocknet": lager.ROLLE["getrocknet"]}, {"getrocknet": o.get("driedOn")}).get("getrocknet"):
            rollen[o["id"]]["getrocknet"] = tag_

    notizen: dict[int, dict[str, Any]] = {}
    for o in wurzel.get("notes") or []:
        if o["filamentId"] in sorten:
            notizen.setdefault(o["id"], {"id": int(o["id"]), "sorte": o["filamentId"], "datum": o.get("date") or 0,
                                         "sterne": min(5, max(0, int(o.get("rating") or 0))), "text": str(o.get("text") or "")})

    erstellt = int(wurzel.get("createdAt") or 0)
    # Lagerorte, Fristen und Statistik fehlen hier mit Absicht: `Lager.ersetzen` lässt sie dann stehen.
    daten = {"sorten": list(sorten.values()), "rollen": list(rollen.values()), "notizen": list(notizen.values()), "drucke": [],
             "naechste": lager.naechste([*sorten, *rollen, *notizen]), "backup": erstellt}
    benutzt = {s["foto"] for s in sorten.values()}
    return Backup(daten, {n: b for n, b in fotos.items() if n in benutzt}, erstellt)


def _sorte(o: dict[str, Any], fotos: dict[str, bytes]) -> dict[str, Any]:
    """Felder übernehmen; was nicht passt, bekommt die Vorgabe."""
    sorte: dict[str, Any] = {"id": int(o["id"])}
    for feld, (_, vorgabe, pruefen) in lager.SORTE.items():
        if feld not in FELDER:
            continue
        wert = o.get(FELDER[feld], OHNE_ANGABE.get(feld, vorgabe))
        if feld == "link":
            wert = lager.adresse(wert)
        try:
            sorte[feld] = pruefen(wert)
        except ValueError:
            sorte[feld] = vorgabe
    if sorte["foto"] not in fotos:
        sorte["foto"] = None
    sorte["min_voll"] = min(lager.MIN_VOLL_MAX, max(0, int(o.get("minFull") or 0)))
    sorte["farbe"] = sorte["farbe"] or "Ohne Namen"
    sorte["angelegt"] = o.get("createdAt") or 0
    return sorte
