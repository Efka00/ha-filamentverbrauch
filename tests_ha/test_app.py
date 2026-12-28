"""Zugang für die Android-App: verbinden, abgleichen, Fotos, trennen."""

from copy import deepcopy
from urllib.parse import parse_qs, urlsplit

from homeassistant.setup import async_setup_component
import pytest

from custom_components.filamentverbrauch import app
from custom_components.filamentverbrauch.bestand import BESTAND
from custom_components.filamentverbrauch.const import DOMAIN
from test_abgleich import BEISPIEL

from .test_bestand import ROT, Seite, bild, eigener_ordner, seite  # noqa: F401

ABGLEICH = f"/api/{DOMAIN}/app/abgleich"
FOTO = f"/api/{DOMAIN}/app/foto"


@pytest.fixture(autouse=True)
def von_aussen(hass):
    hass.config.external_url = "https://beispiel.example.com"


class Handy:
    """Wie die App: Schlüssel aus dem Code, letzter Stand gemerkt."""

    def __init__(self, client, code: str) -> None:
        self.client = client
        teile = urlsplit(code)
        assert (teile.scheme, teile.netloc) == ("filamentregal", "verbinden")
        self.adresse, self.schluessel = (parse_qs(teile.query)[f][0] for f in ("adresse", "schluessel"))
        self.stand = None

    @property
    def kopf(self):
        return {"Authorization": f"Bearer {self.schluessel}"}

    async def abgleich(self, aenderungen=None, status=200):
        r = await self.client.post(ABGLEICH, headers=self.kopf, json={"stand": self.stand, "aenderungen": aenderungen, "name": "Testhandy"})
        assert r.status == status, await r.text()
        a = await r.json()
        if status == 200:
            assert a["format"] == 1
            self.stand = a["stand"]
            return a["daten"]
        return a["message"]


@pytest.fixture
async def handy(hass, seite, hass_client_no_auth):  # noqa: F811
    code = (await seite("app_verbinden"))["result"]["ergebnis"]
    return Handy(await hass_client_no_auth(), code)


async def test_beispiel_einmal_hin_und_zurueck(hass, seite, handy):  # noqa: F811
    hass.data[BESTAND].lager.ersetzen(deepcopy(BEISPIEL["daten"]))
    assert handy.adresse == "https://beispiel.example.com"
    assert await handy.abgleich() == BEISPIEL["daten"]
    assert await handy.abgleich() is None
    assert await handy.abgleich(BEISPIEL["aenderungen"]) == BEISPIEL["danach"]
    assert await handy.abgleich() is None
    await seite.tun("rolle_rest", id=3, rest=321)
    assert (await handy.abgleich())["rollen"][0]["rest"] == 321


async def test_seite_sieht_aenderungen_der_app_sofort(hass, seite, handy, hass_ws_client):  # noqa: F811
    hass.data[BESTAND].lager.ersetzen(deepcopy(BEISPIEL["daten"]))
    zweite = await hass_ws_client(hass)
    await zweite.send_json_auto_id({"type": f"{DOMAIN}/abonnieren"})
    for _ in range(2):
        await zweite.receive_json()
    await handy.abgleich(BEISPIEL["aenderungen"])
    assert (await zweite.receive_json())["event"]["daten"]["sorten"][1]["farbe"] == "Himmelblau"


async def test_nach_neustart_gilt_der_alte_stand_nicht_mehr(hass, seite, handy):  # noqa: F811
    await handy.abgleich()
    alt = hass.data[BESTAND]
    alt._start = "anders"
    assert await handy.abgleich() is not None


async def test_fotos_in_beide_richtungen(hass, seite, handy):  # noqa: F811
    jpg, png = bild(groesse=(500, 400)), bild("PNG", "RGBA", (1, 2, 3, 0), (300, 300))
    for name, inhalt in (("a-1.jpg", jpg), ("b-2.png", png), ("a-1.jpg", jpg)):
        assert (await handy.client.put(f"{FOTO}/{name}", headers=handy.kopf, data=inhalt)).status == 200
        r = await handy.client.get(f"{FOTO}/{name}", headers=handy.kopf)
        assert (r.status, await r.read()) == (200, inhalt)
    assert hass.data[BESTAND].fotos.joinpath("klein", "b-2.png").is_file()
    for name, inhalt, status in (("c.jpg", b"kein Bild", 422), ("..%2Fgeheim.jpg", jpg, (400, 404, 422)), ("a b.jpg", jpg, 422)):
        r = await handy.client.put(f"{FOTO}/{name}", headers=handy.kopf, data=inhalt)
        assert r.status in (status if isinstance(status, tuple) else (status,)), name
    assert (await handy.client.get(f"{FOTO}/fehlt.jpg", headers=handy.kopf)).status == 404


async def test_ohne_gueltigen_schluessel_geht_nichts(hass, seite, handy, hass_client_no_auth, hass_access_token):  # noqa: F811
    fremd = await hass_client_no_auth()
    vorher = deepcopy(hass.data[BESTAND].lager.daten)
    for kopf in ({}, {"Authorization": "Bearer falsch"}, {"Authorization": f"Basic {handy.schluessel}"}, {"Authorization": handy.schluessel},
                 {"Authorization": f"Bearer {hass_access_token}"}):
        for r in (await fremd.post(ABGLEICH, headers=kopf, json={"aenderungen": BEISPIEL["aenderungen"]}),
                  await fremd.get(f"{FOTO}/a.jpg", headers=kopf), await fremd.put(f"{FOTO}/a.jpg", headers=kopf, data=bild())):
            assert r.status == 401
    assert hass.data[BESTAND].lager.daten == vorher
    assert not hass.data[BESTAND].fotos.exists()
    # Falsche Schlüssel lösen keine Meldung „Anmeldeversuch fehlgeschlagen“ aus.
    assert not hass.states.async_all("persistent_notification")
    # Umgekehrt öffnet der Schlüssel sonst nichts.
    assert (await fremd.post("/api/file_upload", headers=handy.kopf)).status == 401
    assert (await fremd.get(f"/api/{DOMAIN}/foto/a.jpg", headers=handy.kopf)).status == 401


async def test_liste_und_trennen(hass, seite, handy, hass_storage):  # noqa: F811
    assert (await seite("apps"))["result"]["ergebnis"] == []
    await handy.abgleich()
    [eintrag] = (await seite("apps"))["result"]["ergebnis"]
    assert eintrag["name"] == "Testhandy" and eintrag["zuletzt"] and set(eintrag) == {"id", "art", "name", "zuletzt"}
    assert handy.schluessel not in str(hass_storage[f"{DOMAIN}.apps"])
    await seite("app_trennen", app=eintrag["id"])
    assert "Schlüssel" in await handy.abgleich(status=401)


async def test_verbindung_ueberlebt_den_neustart(hass, seite, handy):  # noqa: F811
    await handy.abgleich()
    neu = app.Apps(hass)
    await hass.data[app.APPS]._store.async_save(hass.data[app.APPS].apps)
    await neu.async_laden()
    hass.data[app.APPS] = neu
    await handy.abgleich()


async def test_neuer_code_ersetzt_den_unbenutzten_und_laeuft_ab(hass, seite, handy, hass_client_no_auth, freezer):  # noqa: F811
    zweites = Handy(await hass_client_no_auth(), (await seite("app_verbinden"))["result"]["ergebnis"])
    await handy.abgleich(status=401)
    freezer.tick(3 * 3600)
    await zweites.abgleich(status=401)
    drittes = Handy(zweites.client, (await seite("app_verbinden"))["result"]["ergebnis"])
    await drittes.abgleich()
    freezer.tick(30 * 24 * 3600)
    await drittes.abgleich()


async def test_ohne_https_von_aussen(hass, seite):  # noqa: F811
    hass.config.external_url = None
    a = await seite("app_verbinden")
    assert "Fernzugriff" in a["error"]["message"]


async def test_nur_administratoren(hass, hass_ws_client, hass_read_only_access_token):
    assert await async_setup_component(hass, DOMAIN, {})
    gast = Seite(await hass_ws_client(hass, hass_read_only_access_token))
    for befehl, angaben in (("apps", {}), ("app_verbinden", {}), ("app_trennen", {"app": "x"})):
        assert (await gast(befehl, **angaben))["error"]["code"] == "unauthorized"


async def test_unlesbare_anfragen(hass, seite, handy):  # noqa: F811
    await seite.tun("sorte_speichern", sorte=ROT)
    vorher = deepcopy(hass.data[BESTAND].lager.daten)
    for inhalt in (b"", b"kein json", b"[]", b'"x"', b'{"aenderungen": 5}', b'{"aenderungen": {"neu": 5}}', b'{"aenderungen": {"quatsch": {}}}'):
        r = await handy.client.post(ABGLEICH, headers=handy.kopf, data=inhalt)
        assert r.status == 400, inhalt
    assert hass.data[BESTAND].lager.daten == vorher


async def test_app_von_vor_0_4_2_bleibt_verbunden(hass, seite, handy, hass_client_no_auth):  # noqa: F811
    await handy.abgleich()
    alt = [{f: w for f, w in a.items() if f != "art"} for a in hass.data[app.APPS].apps]
    await hass.data[app.APPS]._store.async_save(alt)
    hass.data[app.APPS] = neu = app.Apps(hass)
    await neu.async_laden()
    await handy.abgleich()
    assert (await seite("apps"))["result"]["ergebnis"][0]["art"] == "app"
