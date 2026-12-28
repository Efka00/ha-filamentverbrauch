"""Zugang für OrcaSlicer: eigener Schlüssel, nur im Heimnetz, nur was in den Slots steckt."""

from copy import deepcopy
from urllib.parse import parse_qs, urlsplit

import pytest

from custom_components.filamentverbrauch.bestand import BESTAND
from custom_components.filamentverbrauch.const import DOMAIN
from test_abgleich import BEISPIEL

from .test_app import ABGLEICH, FOTO, Handy
from .test_bestand import Seite, bild, eigener_ordner, seite  # noqa: F401

SLOTS = f"/api/{DOMAIN}/orca/slots"


@pytest.fixture(autouse=True)
def adressen(hass):
    hass.config.internal_url = "http://192.0.2.10:8123"
    hass.config.external_url = "https://beispiel.example.com"


def zerlegt(code):
    teile = urlsplit(code)
    assert (teile.scheme, teile.netloc) == ("filamentregal", "orca")
    angaben = parse_qs(teile.query)
    return angaben["adresse"][0], {"Authorization": f"Bearer {angaben['schluessel'][0]}"}


@pytest.fixture
async def kopf(seite):  # noqa: F811
    return zerlegt((await seite("app_verbinden", art="orca"))["result"]["ergebnis"])[1]


async def test_code_nennt_die_adresse_im_heimnetz(seite):  # noqa: F811
    adresse, _ = zerlegt((await seite("app_verbinden", art="orca"))["result"]["ergebnis"])
    assert adresse == "http://192.0.2.10:8123"


async def test_ohne_adresse_im_heimnetz(hass, seite):  # noqa: F811
    hass.config.internal_url = None
    hass.config.api = None
    antwort = await seite("app_verbinden", art="orca")
    assert "Heimnetz" in antwort["error"]["message"]


async def test_nur_was_in_den_slots_steckt(hass, kopf, hass_client_no_auth):
    hass.data[BESTAND].lager.ersetzen(deepcopy(BEISPIEL["daten"]))
    client = await hass_client_no_auth()
    antwort = await client.get(SLOTS, headers=kopf)
    assert antwort.status == 200
    assert await antwort.json() == {"filamentRegalSlots": 1, "slots": [
        {"slot": 1, "manufacturer": "Muster", "productLine": "", "material": "PETG", "colorName": "Blau", "colorHex": "#1E4FBF", "remaining": 150, "estimated": True},
        {"slot": 3, "manufacturer": "Beispiel", "productLine": "PLA+", "material": "PLA", "colorName": "Rot", "colorHex": "#C8102E", "remaining": 438, "estimated": False}]}


async def test_schluessel_gelten_nur_fuer_ihren_zweck(hass, seite, kopf, hass_client_no_auth):  # noqa: F811
    client = await hass_client_no_auth()
    handy = Handy(client, (await seite("app_verbinden"))["result"]["ergebnis"])
    assert await handy.abgleich() is not None
    vorher = deepcopy(hass.data[BESTAND].lager.daten)
    # Der Code für die App hat den für Orca nicht ungültig gemacht, aber keiner öffnet die Tür des anderen.
    assert (await client.get(SLOTS, headers=kopf)).status == 200
    assert (await client.get(SLOTS, headers=handy.kopf)).status == 401
    assert (await client.post(ABGLEICH, headers=kopf, json={"aenderungen": BEISPIEL["aenderungen"]})).status == 401
    assert (await client.get(f"{FOTO}/a.jpg", headers=kopf)).status == 401
    assert (await client.put(f"{FOTO}/a.jpg", headers=kopf, data=bild())).status == 401
    assert (await client.get(SLOTS)).status == 401
    assert hass.data[BESTAND].lager.daten == vorher


async def test_liste_und_trennen(seite, kopf, hass_client_no_auth):  # noqa: F811
    client = await hass_client_no_auth()
    assert (await seite("apps"))["result"]["ergebnis"] == []
    await client.get(SLOTS, headers=kopf)
    [eintrag] = (await seite("apps"))["result"]["ergebnis"]
    assert (eintrag["name"], eintrag["art"]) == ("OrcaSlicer", "orca")
    await seite("app_trennen", app=eintrag["id"])
    assert (await client.get(SLOTS, headers=kopf)).status == 401


async def test_nur_administratoren(hass, hass_ws_client, hass_read_only_access_token, seite):  # noqa: F811
    gast = Seite(await hass_ws_client(hass, hass_read_only_access_token))
    assert (await gast("app_verbinden", art="orca"))["error"]["code"] == "unauthorized"
