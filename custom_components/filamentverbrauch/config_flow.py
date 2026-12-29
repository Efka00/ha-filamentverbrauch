"""Einrichten: Drucker aus PrusaLink wählen, Port für seine Meldungen, Handy für Warnungen."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector

from .const import CONF_DRUCKER, CONF_HANDY, CONF_PORT, DOMAIN, STANDARD_PORT


class FilamentverbrauchConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ein Formular, auch zum späteren Ändern."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None
                              ) -> ConfigFlowResult:
        """Neu einrichten."""
        if user_input is not None:
            return self.async_create_entry(title="Filamentverbrauch",
                                           data=_daten(user_input))
        return self._formular("user", {})

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None
                                     ) -> ConfigFlowResult:
        """Drucker, Port oder Handy ändern."""
        eintrag = self._get_reconfigure_entry()
        if user_input is not None:
            return self.async_update_reload_and_abort(eintrag, data=_daten(user_input))
        return self._formular("reconfigure", eintrag.data)

    def _formular(self, schritt: str, werte: Any) -> ConfigFlowResult:
        drucker = [selector.SelectOptionDict(value=e.entry_id, label=e.title)
                   for e in self.hass.config_entries.async_entries("prusalink")]
        if not drucker:
            return self.async_abort(reason="kein_prusalink")
        vorgabe = werte.get(CONF_DRUCKER)
        if vorgabe not in [d["value"] for d in drucker]:
            vorgabe = drucker[0]["value"]
        return self.async_show_form(step_id=schritt, errors={}, data_schema=vol.Schema({
            vol.Required(CONF_DRUCKER, default=vorgabe): selector.SelectSelector(
                selector.SelectSelectorConfig(options=drucker)),
            vol.Required(CONF_PORT, default=werte.get(CONF_PORT, STANDARD_PORT)):
                selector.NumberSelector(selector.NumberSelectorConfig(
                    min=1024, max=65535, step=1,
                    mode=selector.NumberSelectorMode.BOX)),
            # Als Vorschlag, nicht als Vorgabe: So lässt sich das Feld auch wieder leeren.
            vol.Optional(CONF_HANDY, description={"suggested_value": werte.get(CONF_HANDY)}):
                selector.EntitySelector(selector.EntitySelectorConfig(
                    filter={"integration": "mobile_app", "domain": "notify"})),
        }))


def _daten(eingabe: dict[str, Any]) -> dict[str, Any]:
    daten = {CONF_DRUCKER: eingabe[CONF_DRUCKER], CONF_PORT: int(eingabe[CONF_PORT])}
    if handy := eingabe.get(CONF_HANDY):
        daten[CONF_HANDY] = handy
    return daten
