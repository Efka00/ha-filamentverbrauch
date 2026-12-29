"""Einrichten in der Oberfläche."""

from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.filamentverbrauch.const import (
    CONF_DRUCKER,
    CONF_HANDY,
    CONF_PORT,
    DOMAIN,
    STANDARD_PORT,
)


@pytest.fixture(autouse=True)
def ohne_start():
    with patch("custom_components.filamentverbrauch.async_setup_entry", return_value=True), \
         patch("custom_components.filamentverbrauch.async_unload_entry", return_value=True):
        yield


def prusalink(hass, titel="Drucker"):
    e = MockConfigEntry(domain="prusalink", title=titel, data={})
    e.add_to_hass(hass)
    return e


async def test_einrichten(hass):
    quelle = prusalink(hass)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert (r["type"], r["step_id"], r["errors"]) == (FlowResultType.FORM, "user", {})
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {CONF_DRUCKER: quelle.entry_id, CONF_PORT: 8514})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["title"] == "Filamentverbrauch"
    assert r["data"] == {CONF_DRUCKER: quelle.entry_id, CONF_PORT: STANDARD_PORT}


async def test_ohne_prusalink(hass):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert (r["type"], r["reason"]) == (FlowResultType.ABORT, "kein_prusalink")


async def test_nur_einmal(hass):
    prusalink(hass)
    MockConfigEntry(domain=DOMAIN, data={}).add_to_hass(hass)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert (r["type"], r["reason"]) == (FlowResultType.ABORT, "single_instance_allowed")


async def test_aendern(hass):
    alt, neu = prusalink(hass, "Alt"), prusalink(hass, "Neu")
    e = MockConfigEntry(domain=DOMAIN, data={CONF_DRUCKER: alt.entry_id, CONF_PORT: 8514})
    e.add_to_hass(hass)
    r = await e.start_reconfigure_flow(hass)
    assert (r["type"], r["step_id"]) == (FlowResultType.FORM, "reconfigure")
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {CONF_DRUCKER: neu.entry_id, CONF_PORT: 9000})
    assert (r["type"], r["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")
    assert e.data == {CONF_DRUCKER: neu.entry_id, CONF_PORT: 9000}


async def test_handy_waehlen_und_wieder_weglassen(hass):
    quelle = prusalink(hass)
    e = MockConfigEntry(domain=DOMAIN, data={CONF_DRUCKER: quelle.entry_id, CONF_PORT: 8514})
    e.add_to_hass(hass)
    for handy in ({CONF_HANDY: "notify.handy"}, {}):
        r = await e.start_reconfigure_flow(hass)
        r = await hass.config_entries.flow.async_configure(
            r["flow_id"], {CONF_DRUCKER: quelle.entry_id, CONF_PORT: 8514, **handy})
        assert r["reason"] == "reconfigure_successful"
        assert e.data == {CONF_DRUCKER: quelle.entry_id, CONF_PORT: 8514, **handy}


async def test_gewaehltes_handy_steht_im_formular(hass):
    quelle = prusalink(hass)
    e = MockConfigEntry(domain=DOMAIN, data={CONF_DRUCKER: quelle.entry_id, CONF_PORT: 8514, CONF_HANDY: "notify.handy"})
    e.add_to_hass(hass)
    r = await e.start_reconfigure_flow(hass)
    feld = next(f for f in r["data_schema"].schema if f == CONF_HANDY)
    assert feld.description == {"suggested_value": "notify.handy"}
