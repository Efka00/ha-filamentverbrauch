"""Bestand in Home Assistant: speichern, Fotos ablegen, Änderungen melden."""

from __future__ import annotations

from collections.abc import Callable
import logging
from pathlib import Path
from typing import Any
from uuid import uuid4

from homeassistant.components.file_upload import process_uploaded_file
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from . import backup, fotos
from .const import DOMAIN
from .lager import Lager, LagerFehler
from .verfolgung import Druck

_LOGGER = logging.getLogger(__name__)


class Bestand:
    """Hält den Bestand, solange Home Assistant läuft.

    Er hängt nicht am Drucker: Die Seite geht auch, wenn der aus oder nicht
    eingerichtet ist.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.lager = Lager()
        self.fotos = Path(hass.config.path(DOMAIN, "fotos"))
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.bestand")
        self._zuhoerer: list[CALLBACK_TYPE] = []
        self._start = uuid4().hex[:8]
        """`marke` beginnt nach jedem Start neu, zusammen sind beide eindeutig."""

    async def async_laden(self) -> None:
        """Gespeicherten Bestand holen."""
        self.lager = Lager(await self._store.async_load(), dt_util.get_default_time_zone())
        await self.hass.async_add_executor_job(fotos.aufraeumen, self.fotos, self.lager.fotos())

    @callback
    def async_add_listener(self, zuhoerer: CALLBACK_TYPE) -> CALLBACK_TYPE:
        """Nach jeder Änderung aufrufen."""
        self._zuhoerer.append(zuhoerer)
        return lambda: self._zuhoerer.remove(zuhoerer)

    @callback
    def stand(self) -> dict[str, Any]:
        """Alles, was die Seite braucht."""
        return {"daten": self.lager.daten, "marke": self.lager.marke}

    # Änderungen

    @callback
    def tun(self, befehl: str, angaben: dict[str, Any]) -> Any:
        """Befehl der Seite ausführen."""
        ergebnis = self.lager.tun(befehl, angaben)
        self._geaendert()
        return ergebnis

    @callback
    def abgleichen(self, stand: Any, aenderungen: Any) -> dict[str, Any]:
        """Änderungen der App übernehmen. Kennt sie danach den Stand schon, bleibt `daten` leer."""
        if aenderungen:
            self.lager.abgleichen(aenderungen)
            self._geaendert()
        neu = f"{self._start}-{self.lager.marke}"
        return {"stand": neu, "daten": None if neu == stand else self.lager.fuer_app()}

    @callback
    def rueckgaengig(self, marke: int) -> None:
        """Letzte Änderung zurücknehmen."""
        self.lager.rueckgaengig(marke)
        self._geaendert()

    @callback
    def druck(self, druck: Druck) -> None:
        """Beendeten Druck von den Rollen abziehen."""
        if self.lager.druck_eintragen(druck.als_dict()):
            self._geaendert()

    async def async_foto(self, datei: str) -> str:
        """Hochgeladenes Foto ablegen, liefert den Namen für die Sorte."""
        return await self._hochgeladen(datei, lambda pfad: fotos.neu(pfad.read_bytes(), self.fotos))

    async def async_einspielen(self, datei: str) -> dict[str, int]:
        """Bestand durch ein Backup der App ersetzen."""
        def lesen(pfad: Path) -> backup.Backup:
            b = backup.lesen(pfad)
            kaputt = {n for n, inhalt in b.fotos.items() if not fotos.uebernehmen(n, inhalt, self.fotos)}
            for sorte in b.daten["sorten"]:
                if sorte["foto"] in kaputt:
                    sorte["foto"] = None
            return b

        b = await self._hochgeladen(datei, lesen)
        self.lager.ersetzen(b.daten)
        self._geaendert()
        _LOGGER.info("Backup eingespielt: %s Sorten, %s Rollen", len(b.daten["sorten"]), len(b.daten["rollen"]))
        return {"sorten": len(b.daten["sorten"]), "rollen": len(b.daten["rollen"]), "notizen": len(b.daten["notizen"]),
                "fotos": sum(s["foto"] is not None for s in b.daten["sorten"]), "erstellt": b.erstellt}

    # Hilfen

    async def _hochgeladen[T](self, datei: str, los: Callable[[Path], T]) -> T:
        """Datei aus dem Hochladen von Home Assistant verarbeiten."""
        def arbeiten() -> T:
            with process_uploaded_file(self.hass, datei) as pfad:
                return los(pfad)

        try:
            return await self.hass.async_add_executor_job(arbeiten)
        except (backup.BackupFehler, fotos.FotoFehler) as err:
            raise LagerFehler(str(err)) from err
        except ValueError as err:
            raise LagerFehler("Die Datei ist nicht angekommen, bitte noch einmal versuchen") from err
        except OSError as err:
            _LOGGER.exception("Datei lässt sich nicht verarbeiten")
            raise LagerFehler("Home Assistant kann die Datei nicht speichern") from err

    @callback
    def _geaendert(self) -> None:
        self._store.async_delay_save(lambda: self.lager.daten, 2)
        for zuhoerer in list(self._zuhoerer):
            zuhoerer()


BESTAND: HassKey[Bestand] = HassKey(DOMAIN)
