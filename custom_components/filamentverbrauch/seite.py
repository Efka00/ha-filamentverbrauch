"""Die Seite „Filament“ in der Seitenleiste und ihre Verbindung zum Bestand."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import Any

from aiohttp import web
import voluptuous as vol

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import KEY_HASS, HomeAssistantView, StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.loader import async_get_integration

from . import fotos
from .app import APP, APPS, ARTEN
from .bestand import BESTAND
from .const import DOMAIN
from .lager import LagerFehler

PFAD = "filament"
"""Adresse der Seite in Home Assistant."""


async def async_vorbereiten(hass: HomeAssistant) -> None:
    """Dateien, Fotos und Befehle bereitstellen. Einmal je Start."""
    await hass.http.async_register_static_paths([
        StaticPathConfig(await _adresse(hass), str(Path(__file__).parent / "seite"), cache_headers=True)])
    hass.http.register_view(FotoView)
    for befehl in (_abonnieren, _tun, _rueckgaengig, _foto, _einspielen, _apps, _app_verbinden, _app_trennen):
        websocket_api.async_register_command(hass, befehl)


async def async_anlegen(hass: HomeAssistant) -> None:
    """Seite in die Seitenleiste stellen, wenn sie dort noch fehlt."""
    if PFAD in hass.data.get(frontend.DATA_PANELS, {}):
        return
    await panel_custom.async_register_panel(
        hass, frontend_url_path=PFAD, webcomponent_name="filament-panel",
        sidebar_title="Filament", sidebar_icon="mdi:printer-3d-nozzle",
        module_url=f"{await _adresse(hass)}/panel.js", embed_iframe=False)


@callback
def entfernen(hass: HomeAssistant) -> None:
    """Seite aus der Seitenleiste nehmen."""
    frontend.async_remove_panel(hass, PFAD, warn_if_unknown=False)


async def _adresse(hass: HomeAssistant) -> str:
    """Mit Version, damit Browser nach einem Update nichts Altes zeigen."""
    return f"/{DOMAIN}_seite/{(await async_get_integration(hass, DOMAIN)).version}"


class FotoView(HomeAssistantView):
    """Fotos der Sorten, nur für angemeldete Nutzer."""

    url = f"/api/{DOMAIN}/foto/{{name}}"
    name = f"api:{DOMAIN}:foto"

    async def get(self, request: web.Request, name: str) -> web.StreamResponse:
        """Foto ausliefern, mit `?klein` das Vorschaubild."""
        hass = request.app[KEY_HASS]
        datei = await hass.async_add_executor_job(
            fotos.pfad, hass.data[BESTAND].fotos, name, "klein" in request.query)
        if datei is None:
            raise web.HTTPNotFound
        # Der Inhalt zu einem Namen ändert sich nie.
        return web.FileResponse(datei, headers={"Cache-Control": "private, max-age=31536000, immutable"})


# Befehle der Seite

type _Befehl = Callable[[HomeAssistant, websocket_api.ActiveConnection, dict[str, Any]], Any]


def _mit_antwort(los: _Befehl) -> _Befehl:
    """Ergebnis zurückschicken, Fehler mit Text für die Oberfläche."""
    @wraps(los)
    async def befehl(hass: HomeAssistant, verbindung: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        try:
            ergebnis = await los(hass, verbindung, msg)
        except LagerFehler as err:
            verbindung.send_error(msg["id"], "geht_nicht", str(err))
            return
        verbindung.send_result(msg["id"], {"ergebnis": ergebnis, "marke": hass.data[BESTAND].lager.marke})
    return befehl


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/abonnieren"})
@callback
def _abonnieren(hass: HomeAssistant, verbindung: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Bestand jetzt und nach jeder Änderung schicken."""
    bestand = hass.data[BESTAND]

    @callback
    def schicken() -> None:
        verbindung.send_message(websocket_api.event_message(msg["id"], bestand.stand()))

    verbindung.subscriptions[msg["id"]] = bestand.async_add_listener(schicken)
    verbindung.send_result(msg["id"])
    schicken()


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/tun", vol.Required("befehl"): str, vol.Required("angaben"): dict})
@websocket_api.async_response
@_mit_antwort
async def _tun(hass: HomeAssistant, verbindung: websocket_api.ActiveConnection, msg: dict[str, Any]) -> Any:
    return hass.data[BESTAND].tun(msg["befehl"], msg["angaben"])


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/rueckgaengig", vol.Required("marke"): int})
@websocket_api.async_response
@_mit_antwort
async def _rueckgaengig(hass: HomeAssistant, verbindung: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    hass.data[BESTAND].rueckgaengig(msg["marke"])


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/foto", vol.Required("datei"): str})
@websocket_api.async_response
@_mit_antwort
async def _foto(hass: HomeAssistant, verbindung: websocket_api.ActiveConnection, msg: dict[str, Any]) -> str:
    return await hass.data[BESTAND].async_foto(msg["datei"])


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/einspielen", vol.Required("datei"): str})
@websocket_api.require_admin
@websocket_api.async_response
@_mit_antwort
async def _einspielen(hass: HomeAssistant, verbindung: websocket_api.ActiveConnection, msg: dict[str, Any]) -> dict[str, int]:
    return await hass.data[BESTAND].async_einspielen(msg["datei"])


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/apps"})
@websocket_api.require_admin
@websocket_api.async_response
@_mit_antwort
async def _apps(hass: HomeAssistant, verbindung: websocket_api.ActiveConnection, msg: dict[str, Any]) -> list[dict[str, Any]]:
    """Was verbunden ist, ohne den noch offenen Code."""
    return [{f: a[f] for f in ("id", "art", "name", "zuletzt")} for a in hass.data[APPS].apps if a["zuletzt"]]


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/app_verbinden", vol.Optional("art", default=APP): vol.In(ARTEN)})
@websocket_api.require_admin
@websocket_api.async_response
@_mit_antwort
async def _app_verbinden(hass: HomeAssistant, verbindung: websocket_api.ActiveConnection, msg: dict[str, Any]) -> str:
    return await hass.data[APPS].async_verbinden(msg["art"])


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/app_trennen", vol.Required("app"): str})
@websocket_api.require_admin
@websocket_api.async_response
@_mit_antwort
async def _app_trennen(hass: HomeAssistant, verbindung: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    await hass.data[APPS].async_trennen(msg["app"])
