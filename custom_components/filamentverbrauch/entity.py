"""Gemeinsame Basis der Entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .anlage import Anlage
from .const import DOMAIN


class VerbrauchEntity(Entity):
    """Entity am Gerät „Filamentverbrauch“."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, anlage: Anlage, key: str, name: str) -> None:
        self.anlage = anlage
        entry_id = anlage.entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_name = name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Filamentverbrauch",
            manufacturer="ha-filamentverbrauch",
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self.anlage.async_add_listener(self.async_write_ha_state))
