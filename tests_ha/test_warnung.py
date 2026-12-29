"""Meldung beim Druckstart, wenn die Rolle im Slot nicht reicht."""

from homeassistant.components import persistent_notification
from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
import pytest

from custom_components.filamentverbrauch.bestand import BESTAND
from custom_components.filamentverbrauch.const import CONF_HANDY

from .test_ablauf import SLOT_2_30G, ZWEIFARBIG

HANDY = "notify.handy"
SLOT_4 = "Slot 4 (Rot) braucht 30 g, es sind noch 20 g da."


class Handy(NotifyEntity):
    """Steht für den Notify-Eintrag eines Handys mit der App."""

    entity_id = HANDY
    _attr_supported_features = NotifyEntityFeature.TITLE

    def __init__(self) -> None:
        self.bekommen = []
        self.kaputt = False

    async def async_send_message(self, message, title=None):
        if self.kaputt:
            raise HomeAssistantError("nicht erreichbar")
        self.bekommen.append((title, message))


@pytest.fixture
async def handy(hass, eintrag):
    assert await async_setup_component(hass, "notify", {})
    h = Handy()
    await hass.data["notify"].async_add_entities([h])
    hass.config_entries.async_update_entry(eintrag, data={**eintrag.data, CONF_HANDY: HANDY})
    return h


@pytest.fixture
def in_ha(hass):
    """Benachrichtigungen, die in Home Assistant selbst stehen."""
    stand = {}

    @callback
    def merken(_art, neu):
        stand.update(neu)

    persistent_notification.async_register_callback(hass, merken)
    return stand


@pytest.fixture
def rot(hass, eintrag):
    """Eine rote Rolle mit 20 g in Slot 4."""
    b = hass.data[BESTAND]
    sorte = b.tun("sorte_speichern", {"sorte": {"farbe": "Rot"}})
    rolle = b.lager.daten["rollen"][-1]["id"]
    b.tun("rolle_ort", {"id": rolle, "slot": 4})
    b.tun("rolle_rest", {"id": rolle, "rest": 20})
    return sorte


async def drucken(ablauf, drucker, inhalt=SLOT_2_30G, slot=4):
    drucker.drucke("vase.gcode", inhalt)
    await ablauf.abfragen()
    await ablauf.mmu(f">T{slot - 1}*11.")
    await ablauf.abfragen(prozent=5)


async def test_meldung_aufs_handy_einmal_je_druck(ablauf, drucker, handy, rot, in_ha):
    """Datei für Slot 2 geschnitten, am Drucker Slot 4 gewählt."""
    await drucken(ablauf, drucker)
    assert handy.bekommen == [("Filament reicht nicht", SLOT_4)]
    await ablauf.abfragen(prozent=50)
    assert len(handy.bekommen) == 1
    await ablauf.abfragen("FINISHED", 100)
    await drucken(ablauf, drucker)
    assert len(handy.bekommen) == 2
    assert not in_ha


async def test_rolle_reicht(ablauf, drucker, handy, rot, hass):
    bestand = hass.data[BESTAND]
    bestand.tun("rolle_rest", {"id": bestand.lager.daten["rollen"][0]["id"], "rest": 30})
    await drucken(ablauf, drucker)
    assert handy.bekommen == []


async def test_datei_kommt_erst_nach_der_slot_meldung(ablauf, drucker, handy, rot):
    drucker.uebertragung = True
    await drucken(ablauf, drucker)
    assert handy.bekommen == []
    drucker.uebertragung = False
    await ablauf.abfragen(prozent=10)
    await ablauf.abfragen(prozent=10)
    assert handy.bekommen == [("Filament reicht nicht", SLOT_4)]


async def test_ohne_handy_steht_sie_in_home_assistant(ablauf, drucker, rot, in_ha):
    await drucken(ablauf, drucker)
    assert [(n["title"], n["message"]) for n in in_ha.values()] == [("Filament reicht nicht", SLOT_4)]


@pytest.mark.parametrize("grund", ["weg", "nicht_erreichbar", "fehler"])
async def test_handy_geht_nicht(hass, ablauf, drucker, handy, rot, in_ha, grund):
    if grund == "weg":
        await handy.async_remove()
    elif grund == "nicht_erreichbar":
        handy._attr_available = False
        handy.async_write_ha_state()
    else:
        handy.kaputt = True
    await drucken(ablauf, drucker)
    assert handy.bekommen == []
    assert [n["message"] for n in in_ha.values()] == [SLOT_4]


async def test_getauschte_farben_wenn_sie_dran_sind(ablauf, drucker, handy, rot):
    """12 g aus Werkzeug 1 und 8 g aus Werkzeug 3; Slot 5 zuerst, dann der rote mit 20 g."""
    await drucken(ablauf, drucker, ZWEIFARBIG.replace(b"12.00", b"62.00"), slot=5)
    assert handy.bekommen == []
    await ablauf.mmu(">T3*11.")
    await ablauf.abfragen(prozent=50)
    assert handy.bekommen == [("Filament reicht nicht", "Slot 4 (Rot) braucht 62 g, es sind noch 20 g da.")]


async def test_nach_neustart_nicht_noch_einmal(hass, ablauf, drucker, handy, rot, eintrag):
    await drucken(ablauf, drucker)
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    await ablauf.abfragen(prozent=50)
    assert len(handy.bekommen) == 1
