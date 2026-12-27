"""Gemeinsames für die Tests gegen echtes Home Assistant."""

import pytest
import pytest_socket

from .nachbau import Nachbau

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
