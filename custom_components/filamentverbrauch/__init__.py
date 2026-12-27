"""Filamentverbrauch – Gramm je Druck und MMU-Slot für Prusa-Drucker."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .anlage import Anlage, speicher

PLATFORMS: list[Platform] = [Platform.EVENT, Platform.SENSOR]

type FilamentverbrauchConfigEntry = ConfigEntry[Anlage]


async def async_setup_entry(hass: HomeAssistant,
                            entry: FilamentverbrauchConfigEntry) -> bool:
    """Drucker einrichten."""
    anlage = Anlage(hass, entry)
    await anlage.async_laden()
    await anlage.async_start()
    entry.runtime_data = anlage
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant,
                             entry: FilamentverbrauchConfigEntry) -> bool:
    """Entladen. Ein laufender Druck ist gespeichert und geht danach weiter."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_stop()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Integration entfernt: Der gespeicherte Stand geht mit."""
    await speicher(hass, entry).async_remove()
