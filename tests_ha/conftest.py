"""Gemeinsames für die Tests gegen echtes Home Assistant."""

import asyncio
import socket

from homeassistant.config_entries import ConfigEntryState
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import pytest_socket

from custom_components.filamentverbrauch.const import CONF_DRUCKER, CONF_PORT, DOMAIN

from .nachbau import BENUTZER, PASSWORT, Nachbau

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True)
def lokales_netz():
    """Der Drucker-Nachbau läuft auf 127.0.0.1."""
    pytest_socket.enable_socket()
    pytest_socket.socket_allow_hosts(["127.0.0.1", "localhost", "0.0.0.0"])
    yield


@pytest.fixture
async def drucker(lokales_netz):
    nachbau = Nachbau()
    await nachbau.start()
    yield nachbau
    await nachbau.stop()


def freier_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
async def quelle(hass, drucker):
    """Eintrag der eingebauten Integration PrusaLink (nicht geladen)."""
    eintrag = MockConfigEntry(
        domain="prusalink", title="testdrucker", version=1, minor_version=2,
        data={"host": drucker.adresse, "username": BENUTZER, "password": PASSWORT})
    eintrag.add_to_hass(hass)
    return eintrag


@pytest.fixture
async def eintrag(hass, quelle):
    e = MockConfigEntry(domain=DOMAIN, title="Filamentverbrauch",
                        data={CONF_DRUCKER: quelle.entry_id, CONF_PORT: freier_port()})
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    yield e
    if e.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(e.entry_id)
        await hass.async_block_till_done()


class Druckt:
    """Kurzschreibweise für den Ablauf eines Drucks."""

    def __init__(self, hass, drucker, eintrag) -> None:
        self.hass, self.d, self.e = hass, drucker, eintrag

    async def abfragen(self, zustand=None, prozent=None) -> None:
        if zustand:
            self.d.zustand = zustand
        if prozent is not None:
            self.d.prozent = prozent
        await self.e.runtime_data.async_abfragen()
        await self.hass.async_block_till_done(wait_background_tasks=True)

    async def mmu(self, *texte: str) -> None:
        await self.melde(*(f'mmu_comm v="{t}"' for t in texte))

    async def melde(self, *werte: str) -> None:
        self.d.melde(self.e.data[CONF_PORT], *werte)
        await asyncio.sleep(0.05)
        await self.hass.async_block_till_done()

    def zustand(self, entity: str) -> str:
        return self.hass.states.get(entity).state

    def attribute(self, entity: str) -> dict:
        return self.hass.states.get(entity).attributes


@pytest.fixture
def ablauf(hass, drucker, eintrag):
    return Druckt(hass, drucker, eintrag)
