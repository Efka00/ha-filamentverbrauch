"""Meldung aufs Handy, wenn eine Rolle für den laufenden Druck nicht reicht."""

from __future__ import annotations

import logging

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .bestand import BESTAND
from .const import CONF_HANDY

_LOGGER = logging.getLogger(__name__)

TITEL = "Filament reicht nicht"


async def async_pruefen(hass: HomeAssistant, entry: ConfigEntry, bedarf: dict[int, float]) -> None:
    """Bedarf (g je Slot) mit den Rollen vergleichen und melden, was nicht reicht."""
    if not (zeilen := hass.data[BESTAND].lager.reicht_nicht(bedarf)):
        return
    text = "\n".join(zeilen)
    if not await _ans_handy(hass, entry.data.get(CONF_HANDY), text):
        persistent_notification.async_create(hass, text, TITEL)


async def _ans_handy(hass: HomeAssistant, handy: str | None, text: str) -> bool:
    """False = keins gewählt oder es hat nicht geklappt."""
    if handy is None:
        return False
    # Fehlt der Eintrag oder ist er nicht erreichbar, übergeht ihn die Aktion, ohne einen Fehler zu melden.
    stand = hass.states.get(handy)
    if stand is None or stand.state == STATE_UNAVAILABLE:
        _LOGGER.warning("%s ist nicht erreichbar", handy)
        return False
    try:
        await hass.services.async_call(
            "notify", "send_message", {"entity_id": handy, "title": TITEL, "message": text}, blocking=True)
    except HomeAssistantError as err:
        _LOGGER.warning("Meldung an %s hat nicht geklappt: %s", handy, err)
        return False
    return True
