"""Zugang für die Android-App „Filament-Regal“ und für OrcaSlicer.

Beide melden sich mit einem eigenen Schlüssel an, der nur hier gilt. Sie
bekommen keinen Zugang zu Home Assistant. Die App gleicht den Bestand ab,
OrcaSlicer darf nur lesen, was in den Slots steckt.
"""

from __future__ import annotations

from hashlib import sha256
from http import HTTPStatus
import secrets
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from . import fotos
from .bestand import BESTAND
from .const import DOMAIN
from .lager import FOTONAME, LagerFehler, jetzt

CODE_GILT = 60 * 60 * 1000
"""ms. So lange lässt sich ein neuer Code zum ersten Mal benutzen."""
FORMAT = 1
APP, ORCA = ARTEN = ("app", "orca")
"""Wofür ein Schlüssel gilt. Die von früher ohne Angabe sind für die App."""


class Apps:
    """Die verbundenen Programme. Gespeichert ist nur die Prüfsumme des Schlüssels."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.apps: list[dict[str, Any]] = []
        self._store: Store[list[dict[str, Any]]] = Store(hass, 1, f"{DOMAIN}.apps", private=True)

    async def async_laden(self) -> None:
        """Gespeicherte Zugänge holen."""
        self.apps = [{"art": APP, **a} for a in await self._store.async_load() or []]

    async def async_verbinden(self, art: str = APP) -> str:
        """Neuen Zugang anlegen, liefert den Code dafür. Ein alter, unbenutzter Code derselben Art gilt nicht mehr."""
        adresse = self._adresse(art)
        schluessel = secrets.token_urlsafe(32)
        self.apps = [a for a in self.apps if a["zuletzt"] or a["art"] != art]
        self.apps.append({"id": uuid4().hex, "art": art, "name": None, "pruefsumme": _pruefsumme(schluessel),
                          "angelegt": jetzt(), "zuletzt": None})
        await self._store.async_save(self.apps)
        return f"filamentregal://{ZIEL[art]}?" + urlencode({"adresse": adresse, "schluessel": schluessel})

    def _adresse(self, art: str) -> str:
        """Die App ist auch unterwegs, OrcaSlicer nur im Heimnetz."""
        try:
            if art == ORCA:
                return get_url(self.hass, allow_external=False, allow_cloud=False)
            return get_url(self.hass, allow_internal=False, allow_ip=False, require_ssl=True, prefer_cloud=True)
        except NoURLAvailableError as err:
            raise LagerFehler(
                "Home Assistant kennt seine Adresse im Heimnetz nicht. Trag sie unter „Einstellungen“ → „System“ → „Netzwerk“ ein"
                if art == ORCA else "Home Assistant ist von außen nicht über https erreichbar. "
                "Schalte dafür den Fernzugriff von Home Assistant Cloud ein") from err

    async def async_trennen(self, nummer: str) -> None:
        """Zugang sperren."""
        self.apps = [a for a in self.apps if a["id"] != nummer]
        await self._store.async_save(self.apps)

    @callback
    def anmelden(self, request: web.Request, art: str) -> dict[str, Any] | None:
        """Zugang zum Schlüssel einer Anfrage, None wenn er dafür nicht (mehr) gilt."""
        verfahren, _, schluessel = request.headers.get("Authorization", "").partition(" ")
        pruefsumme = _pruefsumme(schluessel)
        for app in self.apps:
            if verfahren == "Bearer" and app["art"] == art and secrets.compare_digest(app["pruefsumme"], pruefsumme):
                if app["zuletzt"] is None and jetzt() - app["angelegt"] > CODE_GILT:
                    return None
                return app
        return None

    @callback
    def gesehen(self, app: dict[str, Any], name: Any) -> None:
        """Merken, wann sich die App zuletzt gemeldet hat."""
        neu = app["zuletzt"] is None
        app["zuletzt"] = jetzt()
        app["name"] = str(name or "")[:60] or app["name"]
        # Die Uhrzeit allein muss nicht nach jeder Anfrage auf die Platte.
        self._store.async_delay_save(lambda: self.apps, 1 if neu else 600)


APPS: HassKey[Apps] = HassKey(f"{DOMAIN}.apps")
ZIEL = {APP: "verbinden", ORCA: "orca"}
"""Woran App und Plugin erkennen, dass der Code für sie ist."""


def _pruefsumme(schluessel: str) -> str:
    return sha256(schluessel.encode()).hexdigest()


class _AppView(HomeAssistantView):
    """Prüft den Schlüssel selbst.

    Ein falscher ist kein Anmeldeversuch bei Home Assistant: Nach „Trennen“
    würde sonst das eigene Handy gesperrt.
    """

    requires_auth = False
    art = APP

    def _anmelden(self, request: web.Request) -> dict[str, Any] | None:
        return request.app[KEY_HASS].data[APPS].anmelden(request, self.art)

    def _abgelehnt(self) -> web.Response:
        return self.json_message("Der Schlüssel gilt nicht (mehr)", HTTPStatus.UNAUTHORIZED)


class AbgleichView(_AppView):
    """Änderungen der App annehmen und den Bestand zurückgeben, wenn er für sie neu ist."""

    url = f"/api/{DOMAIN}/app/abgleich"
    name = f"api:{DOMAIN}:app:abgleich"

    async def post(self, request: web.Request) -> web.Response:
        """Ein Abgleich."""
        if (app := self._anmelden(request)) is None:
            return self._abgelehnt()
        hass = request.app[KEY_HASS]
        try:
            angaben = await request.json()
            stand, aenderungen, name = angaben.get("stand"), angaben.get("aenderungen"), angaben.get("name")
        except (ValueError, AttributeError):
            return self.json_message("Die Anfrage ist unlesbar", HTTPStatus.BAD_REQUEST)
        try:
            antwort = hass.data[BESTAND].abgleichen(stand, aenderungen)
        except LagerFehler as err:
            return self.json_message(str(err), HTTPStatus.BAD_REQUEST)
        hass.data[APPS].gesehen(app, name)
        return self.json({"format": FORMAT, **antwort})


class AppFotoView(_AppView):
    """Fotos in beide Richtungen."""

    url = f"/api/{DOMAIN}/app/foto/{{name}}"
    name = f"api:{DOMAIN}:app:foto"

    async def get(self, request: web.Request, name: str) -> web.StreamResponse:
        """Foto an die App."""
        if self._anmelden(request) is None:
            return self._abgelehnt()
        hass = request.app[KEY_HASS]
        datei = await hass.async_add_executor_job(fotos.pfad, hass.data[BESTAND].fotos, name, False)
        if datei is None:
            return self.json_message("Das Foto gibt es nicht", HTTPStatus.NOT_FOUND)
        return web.FileResponse(datei)

    async def put(self, request: web.Request, name: str) -> web.Response:
        """Foto aus der App. Der Name kommt von ihr, sein Inhalt ändert sich nie."""
        if self._anmelden(request) is None:
            return self._abgelehnt()
        hass = request.app[KEY_HASS]
        daten = await request.read()
        if not FOTONAME.fullmatch(name) or not await hass.async_add_executor_job(
                fotos.uebernehmen, name, daten, hass.data[BESTAND].fotos):
            return self.json_message("Das Bild lässt sich nicht lesen", HTTPStatus.UNPROCESSABLE_ENTITY)
        return self.json({})


class OrcaView(_AppView):
    """Was in den Slots steckt, für das Plugin in OrcaSlicer. Nur lesen."""

    url = f"/api/{DOMAIN}/orca/slots"
    name = f"api:{DOMAIN}:orca:slots"
    art = ORCA

    async def get(self, request: web.Request) -> web.Response:
        """Dasselbe Format wie die Slot-Datei der App, dazu der Rest."""
        if (app := self._anmelden(request)) is None:
            return self._abgelehnt()
        hass = request.app[KEY_HASS]
        hass.data[APPS].gesehen(app, "OrcaSlicer")
        return self.json({"filamentRegalSlots": 1, "slots": hass.data[BESTAND].lager.fuer_orca()})


async def async_vorbereiten(hass: HomeAssistant) -> None:
    """Zugänge laden und Adressen anlegen. Einmal je Start."""
    apps = hass.data[APPS] = Apps(hass)
    await apps.async_laden()
    for view in (AbgleichView, AppFotoView, OrcaView):
        hass.http.register_view(view)
