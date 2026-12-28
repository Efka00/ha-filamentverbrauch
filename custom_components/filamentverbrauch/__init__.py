"""Filamentverbrauch – Gramm je Druck und MMU-Slot für Prusa-Drucker, mit Bestand."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from . import app, seite
from .anlage import Anlage, speicher
from .bestand import BESTAND, Bestand
from .const import DOMAIN

PLATFORMS: list[Platform] = [Platform.EVENT, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type FilamentverbrauchConfigEntry = ConfigEntry[Anlage]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Bestand laden, er gehört nicht zum Drucker."""
    bestand = hass.data[BESTAND] = Bestand(hass)
    await bestand.async_laden()
    await app.async_vorbereiten(hass)
    await seite.async_vorbereiten(hass)
    return True


async def async_setup_entry(hass: HomeAssistant,
                            entry: FilamentverbrauchConfigEntry) -> bool:
    """Drucker einrichten."""
    await seite.async_anlegen(hass)
    anlage = Anlage(hass, entry)
    await anlage.async_laden()
    entry.async_on_unload(anlage.async_bei_druckende(hass.data[BESTAND].druck))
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
    """Integration entfernt: Der laufende Druck geht mit, der Bestand bleibt.

    Wer sie neu einrichtet, hat seine Rollen wieder.
    """
    seite.entfernen(hass)
    await speicher(hass, entry).async_remove()
