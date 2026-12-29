"""Verbindung zu Home Assistant: Abfrage, Slot-Meldungen, Speicher."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from time import monotonic
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import warnung
from .const import CONF_DRUCKER, CONF_PORT, DOMAIN
from .druckdatei import Inhalt
from .drucker import Drucker, DruckerFehler
from .meldungen import auswerten
from .verfolgung import Auftrag, Druck, Verfolger, abrechnen

_LOGGER = logging.getLogger(__name__)

ABFRAGE = timedelta(seconds=15)
WARTEN_AUF_DATEI = 60
"""Sekunden bis zum nächsten Versuch, wenn die Datei nicht lesbar war."""
VERSUCHE_NACH_DRUCKENDE = 5
STILLE = 120
"""Nach so vielen Sekunden ohne Paket gilt „Drucker meldet nichts“."""
VERLAUF = 20
SPEICHERN_ALLE = 300
"""Sekunden. Der reine Fortschritt muss nicht bei jeder Abfrage auf die Platte."""

KEINE, OHNE_SLOTS, AKTIV = "keine", "ohne Slots", "aktiv"


def speicher(hass: HomeAssistant, entry: ConfigEntry) -> Store[dict[str, Any]]:
    """Laufender Druck und Verlauf, über Neustarts hinweg."""
    return Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")


class _Empfang(asyncio.DatagramProtocol):
    """Reicht UDP-Pakete weiter."""

    def __init__(self, neu: Callable[[bytes], None]) -> None:
        self._neu = neu
        self.geschlossen = asyncio.Event()

    def datagram_received(self, data: bytes, addr: Any) -> None:
        self._neu(data)

    def connection_lost(self, exc: Exception | None) -> None:
        self.geschlossen.set()


class Anlage:
    """Fragt den Drucker ab, hört auf seine Meldungen und führt Buch."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.verfolger = Verfolger()
        self.verlauf: list[Druck] = []
        self._drucker = Drucker(async_get_clientsession(hass), *self._zugang())
        self._store = speicher(hass, entry)
        self._inhalte: dict[int, Inhalt] = {}
        """Gelesene Dateien je Auftragsnummer, bis der Druck abgerechnet ist."""
        self._lesen: asyncio.Task[None] | None = None
        self._naechster_versuch = 0.0
        self._fragt = False
        self._gespeichert = 0.0
        self._letztes_paket = self._letzte_mmu = float("-inf")
        self._udp: tuple[asyncio.DatagramTransport, _Empfang] | None = None
        self._takt: CALLBACK_TYPE | None = None
        self._zuhoerer: list[CALLBACK_TYPE] = []
        self._bei_druckende: list[Callable[[Druck], None]] = []

    # Für die Entities

    @property
    def letzter(self) -> Druck | None:
        """Der zuletzt beendete Druck."""
        return self.verlauf[0] if self.verlauf else None

    @property
    def meldung(self) -> str:
        """Was der Drucker gerade von sich aus meldet."""
        jetzt = monotonic()
        if jetzt - self._letztes_paket > STILLE:
            return KEINE
        return OHNE_SLOTS if jetzt - self._letzte_mmu > STILLE else AKTIV

    @callback
    def async_add_listener(self, zuhoerer: CALLBACK_TYPE) -> CALLBACK_TYPE:
        """Bei jeder Änderung aufrufen."""
        self._zuhoerer.append(zuhoerer)
        return lambda: self._zuhoerer.remove(zuhoerer)

    @callback
    def async_bei_druckende(self, zuhoerer: Callable[[Druck], None]) -> CALLBACK_TYPE:
        """Nach jedem abgerechneten Druck aufrufen."""
        self._bei_druckende.append(zuhoerer)
        return lambda: self._bei_druckende.remove(zuhoerer)

    # Start und Ende

    async def async_laden(self) -> None:
        """Gespeicherten Stand holen."""
        daten = await self._store.async_load() or {}
        self.verfolger = Verfolger(daten.get("verfolger"))
        self.verlauf = [Druck.aus_dict(d) for d in daten.get("verlauf", [])]
        if (a := self.verfolger.auftrag) is not None and daten.get("inhalt"):
            self._inhalte[a.nummer] = Inhalt.aus_dict(daten["inhalt"])

    async def async_start(self) -> None:
        """Port öffnen und mit dem Abfragen beginnen."""
        port = int(self.entry.data[CONF_PORT])
        try:
            self._udp = await self.hass.loop.create_datagram_endpoint(
                lambda: _Empfang(self._paket), local_addr=("0.0.0.0", port))
        except OSError as err:
            raise ConfigEntryNotReady(
                f"UDP-Port {port} lässt sich nicht öffnen: {err.strerror or err}"
            ) from err
        self._takt = async_track_time_interval(
            self.hass, self.async_abfragen, ABFRAGE, name=f"{DOMAIN} Abfrage")

    async def async_stop(self) -> None:
        """Alles schließen, Stand speichern."""
        if self._takt is not None:
            self._takt()
            self._takt = None
        if self._udp is not None:
            transport, empfang = self._udp
            transport.close()
            # Der Port wird erst danach frei, sonst scheitert das Neuladen.
            await empfang.geschlossen.wait()
            self._udp = None
        await self._store.async_save(self._daten())

    # Abfrage

    async def async_abfragen(self, _jetzt: datetime | None = None) -> None:
        """Druckerstatus holen und verarbeiten."""
        if self._fragt:
            return
        self._fragt = True
        try:
            self._drucker.zugang(*self._zugang())
            status = await self._drucker.status()
            vorher = self.verfolger.auftrag
            beendet = self.verfolger.status(
                dt_util.now(), status["printer"]["state"], status.get("job"))
            if beendet is not None:
                self.entry.async_create_background_task(
                    self.hass, self._abschliessen(beendet), f"{DOMAIN} Abrechnung")
            auftrag = self.verfolger.auftrag
            if auftrag is not vorher:
                self._naechster_versuch = 0
                self._speichern()
            elif auftrag and monotonic() - self._gespeichert > SPEICHERN_ALLE:
                self._speichern()
            if auftrag is not None:
                await self._auftrag_ergaenzen(auftrag, "transfer" in status)
                self._rest_pruefen(auftrag)
        except ConfigEntryError:
            _LOGGER.debug("PrusaLink ist nicht mehr eingerichtet")
        except (DruckerFehler, KeyError, TypeError, ValueError) as err:
            # Der Drucker ist meistens einfach aus.
            _LOGGER.debug("Abfrage fehlgeschlagen: %r", err)
        finally:
            self._fragt = False
            self._melden()

    async def _auftrag_ergaenzen(self, a: Auftrag, uebertragung: bool) -> None:
        """Dateiangaben holen und die Datei einmal lesen."""
        if not a.pfad:
            job = await self._drucker.auftrag()
            if job is None:
                return
            datei = job["file"]
            if not self.verfolger.datei(
                    job["id"], datei.get("display_name") or datei["name"],
                    datei["refs"]["download"]):
                return
            _LOGGER.debug("Auftrag %s: %s (%s)", a.nummer, a.datei, a.pfad)
            self._speichern()
        liest = self._lesen is not None and not self._lesen.done()
        if (a.nummer not in self._inhalte and not liest and not uebertragung
                and monotonic() >= self._naechster_versuch):
            self._naechster_versuch = monotonic() + WARTEN_AUF_DATEI
            self._lesen = self.entry.async_create_background_task(
                self.hass, self._datei_lesen(a), f"{DOMAIN} Datei lesen")

    @callback
    def _rest_pruefen(self, a: Auftrag) -> None:
        """Melden, wenn eine Rolle nicht reicht, sobald Datei und Slot bekannt sind."""
        inhalt = self._inhalte.get(a.nummer)
        if inhalt is None or not (bedarf := self.verfolger.neuer_bedarf(inhalt)):
            return
        _LOGGER.debug("Auftrag %s braucht %s", a.nummer, bedarf)
        self._speichern()
        self.entry.async_create_background_task(
            self.hass, warnung.async_pruefen(self.hass, self.entry, bedarf), f"{DOMAIN} Warnung")

    async def _datei_lesen(self, a: Auftrag) -> None:
        try:
            inhalt = await self._drucker.datei(a.pfad)
            _LOGGER.debug("Auftrag %s: %s", a.nummer, inhalt)
            if inhalt is not None:
                self._inhalte[a.nummer] = inhalt
                self._speichern()
        except DruckerFehler as err:
            _LOGGER.debug("Datei %s nicht lesbar: %r", a.pfad, err)

    async def _abschliessen(self, a: Auftrag) -> None:
        """Beendeten Druck abrechnen, sobald sein Inhalt bekannt ist."""
        if self._lesen is not None:
            await asyncio.wait({self._lesen})
        for versuch in range(VERSUCHE_NACH_DRUCKENDE):
            if a.nummer in self._inhalte or not a.pfad:
                break
            if versuch:
                await asyncio.sleep(WARTEN_AUF_DATEI)
            await self._datei_lesen(a)
        druck = abrechnen(a, self._inhalte.pop(a.nummer, None))
        _LOGGER.debug("Auftrag %s beendet: %s -> %s", a.nummer, a, druck)
        if druck is not None:
            self.verlauf = [druck, *self.verlauf][:VERLAUF]
            for zuhoerer in list(self._bei_druckende):
                zuhoerer(druck)
        self._melden()
        self._speichern()

    # Meldungen des Druckers

    @callback
    def _paket(self, daten: bytes) -> None:
        paket = auswerten(daten)
        if paket is None:
            return
        vorher = (self.meldung, self.verfolger.slot)
        self._letztes_paket = monotonic()
        if paket.mmu:
            self._letzte_mmu = self._letztes_paket
            self.verfolger.mmu_meldet()
        for meldung in paket.meldungen:
            self.verfolger.meldung(meldung)
        if (self.meldung, self.verfolger.slot) != vorher:
            _LOGGER.debug("Slot-Meldung: %s, Slot %s", self.meldung, self.verfolger.slot)
            self._melden()
            self._speichern()

    # Hilfen

    def _zugang(self) -> tuple[str, str, str]:
        """Adresse und Anmeldung aus dem PrusaLink-Eintrag."""
        quelle = self.hass.config_entries.async_get_entry(self.entry.data[CONF_DRUCKER])
        if quelle is None:
            raise ConfigEntryError(
                "Der gewählte PrusaLink-Drucker ist nicht mehr eingerichtet. "
                "Bitte über „Neu konfigurieren“ einen anderen wählen.")
        return (quelle.data[CONF_HOST], quelle.data[CONF_USERNAME],
                quelle.data[CONF_PASSWORD])

    @callback
    def _melden(self) -> None:
        for zuhoerer in list(self._zuhoerer):
            zuhoerer()

    @callback
    def _speichern(self) -> None:
        self._gespeichert = monotonic()
        self._store.async_delay_save(self._daten, 5)

    def _daten(self) -> dict[str, Any]:
        a = self.verfolger.auftrag
        inhalt = self._inhalte.get(a.nummer) if a else None
        return {"verfolger": self.verfolger.als_dict(),
                "inhalt": inhalt.als_dict() if inhalt else None,
                "verlauf": [d.als_dict() for d in self.verlauf]}
