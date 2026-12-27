"""Ereignis nach jedem Druck, als Auslöser für Automationen."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .anlage import Anlage
from .entity import VerbrauchEntity
from .verfolgung import ABGEBROCHEN, FERTIG, Druck


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback
                            ) -> None:
    async_add_entities([DruckBeendet(entry.runtime_data)])


class DruckBeendet(VerbrauchEntity, EventEntity):
    """„fertig“ oder „abgebrochen“, mit Datei und Gramm je Slot."""

    _attr_event_types = [FERTIG, ABGEBROCHEN]
    _attr_icon = "mdi:printer-3d"

    def __init__(self, anlage: Anlage) -> None:
        super().__init__(anlage, "druck_beendet", "Druck beendet")

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.anlage.async_bei_druckende(self._beendet))

    @callback
    def _beendet(self, druck: Druck) -> None:
        daten = druck.als_dict()
        self._trigger_event(daten.pop("ergebnis"), daten)
        self.async_write_ha_state()
