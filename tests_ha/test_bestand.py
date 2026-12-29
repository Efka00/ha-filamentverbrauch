"""Bestand und Seite in Home Assistant: Befehle, Fotos, Backup, Abzug nach dem Druck."""

from copy import deepcopy
import io
import json
from pathlib import Path

from aiohttp import FormData
from homeassistant.components import frontend
from homeassistant.setup import async_setup_component
from PIL import Image
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.filamentverbrauch.bestand import BESTAND, Bestand
from custom_components.filamentverbrauch.const import DOMAIN
from custom_components.filamentverbrauch.seite import PFAD
from test_abgleich import BEISPIEL
from test_backup import DATEN, mit, zippen

from .test_ablauf import SLOT_2_30G

VERSION = json.loads((Path(__file__).parents[1] / "custom_components" / DOMAIN / "manifest.json").read_text())["version"]
ROT = {"hersteller": "Muster", "farbe": "Rot", "hex": "#C8102E"}


@pytest.fixture(autouse=True)
def eigener_ordner(hass, tmp_path):
    """Fotos landen im Testordner, nicht neben den Testdaten."""
    hass.config.config_dir = str(tmp_path)


@pytest.fixture
async def seite(hass, hass_ws_client):
    """Wie die Seite: erst abonnieren, dann Befehle."""
    assert await async_setup_component(hass, DOMAIN, {})
    return Seite(await hass_ws_client(hass))


class Seite:
    def __init__(self, ws) -> None:
        self.ws = ws
        self.marke = None

    async def __call__(self, typ: str, **angaben):
        await self.ws.send_json_auto_id({"type": f"{DOMAIN}/{typ}", **angaben})
        while (a := await self.ws.receive_json())["type"] != "result":
            pass
        if a["success"] and a["result"]:
            self.marke = a["result"]["marke"]
        return a

    async def tun(self, befehl: str, **angaben):
        a = await self("tun", befehl=befehl, angaben=angaben)
        return a["result"]["ergebnis"] if a["success"] else a["error"]["message"]


async def hochladen(client, inhalt: bytes, name="foto") -> str:
    r = await client.post("/api/file_upload", data=_formular(inhalt, name))
    assert r.status == 200
    return (await r.json())["file_id"]


def _formular(inhalt, name):
    f = FormData()
    f.add_field("file", inhalt, filename=name)
    return f


def bild(art="JPEG", modus="RGB", farbe=(200, 16, 46), groesse=(3000, 1000)) -> bytes:
    puffer = io.BytesIO()
    Image.new(modus, groesse, farbe).save(puffer, art)
    return puffer.getvalue()


async def test_abonnieren_und_aendern(hass, seite, hass_ws_client):
    zweite = await hass_ws_client(hass)
    await zweite.send_json_auto_id({"type": f"{DOMAIN}/abonnieren"})
    assert (await zweite.receive_json())["success"]
    assert (await zweite.receive_json())["event"]["daten"]["sorten"] == []
    nummer = await seite.tun("sorte_speichern", sorte=ROT)
    e = (await zweite.receive_json())["event"]
    assert (e["daten"]["sorten"][0]["id"], e["daten"]["sorten"][0]["farbe"], e["marke"]) == (nummer, "Rot", seite.marke)
    await zweite.close()
    await hass.async_block_till_done()
    assert await seite.tun("rolle_neu", sorte=nummer)


async def test_fehler_kommt_mit_text_und_rueckgaengig(hass, seite):
    assert await seite.tun("rolle_status", id=5, status="voll") == "Die Rolle gibt es nicht mehr"
    assert await seite.tun("rolle_status") == "Unvollständige Angaben"
    await seite.tun("sorte_speichern", sorte=ROT)
    alt = seite.marke
    await seite("rueckgaengig", marke=alt)
    assert hass.data[BESTAND].lager.daten["sorten"] == []
    a = await seite("rueckgaengig", marke=alt)
    assert (a["success"], a["error"]["code"]) == (False, "geht_nicht")


async def test_bestand_ueberlebt_den_neustart(hass, seite, hass_storage, freezer):
    await seite.tun("sorte_speichern", sorte=ROT)
    freezer.tick(5)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    neu = Bestand(hass)
    await neu.async_laden()
    assert neu.lager.daten == hass.data[BESTAND].lager.daten
    assert hass_storage[f"{DOMAIN}.bestand"]["data"]["sorten"][0]["farbe"] == "Rot"


async def test_foto_hochladen_und_ansehen(hass, seite, hass_client, hass_client_no_auth):
    client = await hass_client()
    name = (await seite("foto", datei=await hochladen(client, bild())))["result"]["ergebnis"]
    await seite.tun("sorte_speichern", sorte={**ROT, "foto": name})
    for zusatz, breite in (("", 1600), ("?klein", 192)):
        r = await client.get(f"/api/{DOMAIN}/foto/{name}{zusatz}")
        assert (r.status, r.content_type) == (200, "image/jpeg")
        assert Image.open(io.BytesIO(await r.read())).width == breite
    assert (await (await hass_client_no_auth()).get(f"/api/{DOMAIN}/foto/{name}")).status == 401
    for fremd in ("gibtsnicht.jpg", "..%2F..%2Fconfiguration.yaml", ".storage", "klein"):
        assert (await client.get(f"/api/{DOMAIN}/foto/{fremd}")).status in (400, 404), fremd


async def test_freigestelltes_foto_bleibt_durchsichtig(hass, seite, hass_client):
    client = await hass_client()
    name = (await seite("foto", datei=await hochladen(client, bild("PNG", "RGBA", (1, 2, 3, 0), (300, 300)))))["result"]["ergebnis"]
    assert name.endswith(".png")
    b = Image.open(io.BytesIO(await (await client.get(f"/api/{DOMAIN}/foto/{name}")).read()))
    assert (b.size, b.getpixel((5, 5))[3]) == ((300, 300), 0)


async def test_kein_bild_und_keine_datei(seite, hass_client):
    client = await hass_client()
    a = await seite("foto", datei=await hochladen(client, b"kein bild"))
    assert a["error"]["message"].startswith("Das Bild lässt sich nicht lesen")
    a = await seite("foto", datei="gibtsnicht")
    assert a["error"]["message"].startswith("Die Datei ist nicht angekommen")


async def test_backup_einspielen(hass, seite, hass_client):
    client = await hass_client()
    await seite.tun("sorte_speichern", sorte={**ROT, "farbe": "Alt"})
    vorher = hass.data[BESTAND].lager.daten
    foto = bild("PNG", "RGBA", (9, 9, 9, 128), (400, 200))
    a = await seite("einspielen", datei=await hochladen(client, zippen(fotos=(("photos/a-1.png", foto),)).getvalue(), "backup.zip"))
    assert a["result"]["ergebnis"] == {"sorten": 2, "rollen": 3, "notizen": 1, "fotos": 1, "erstellt": DATEN["createdAt"]}
    assert [s["farbe"] for s in hass.data[BESTAND].lager.daten["sorten"]] == ["Rot", "Blau"]
    assert await (await client.get(f"/api/{DOMAIN}/foto/a-1.png")).read() == foto
    assert (await client.get(f"/api/{DOMAIN}/foto/a-1.png?klein")).status == 200
    assert (await seite("rueckgaengig", marke=seite.marke))["success"]
    assert {**hass.data[BESTAND].lager.daten, "naechste": 0} == {**vorher, "naechste": 0}


async def test_backup_mit_kaputtem_foto(hass, seite, hass_client):
    a = await seite("einspielen", datei=await hochladen(await hass_client(), zippen().getvalue(), "backup.zip"))
    assert a["result"]["ergebnis"]["fotos"] == 0
    assert hass.data[BESTAND].lager.daten["sorten"][0]["foto"] is None


async def test_falsche_datei_aendert_nichts(hass, seite, hass_client):
    client = await hass_client()
    await seite.tun("sorte_speichern", sorte=ROT)
    vorher = repr(hass.data[BESTAND].lager.daten)
    for inhalt, text in ((b"kein zip", "Die Datei ist kein lesbares ZIP"), (zippen(mit(filamentRegalBackup=2)).getvalue(), "Das Backup stammt aus einer neueren App")):
        a = await seite("einspielen", datei=await hochladen(client, inhalt, "x.zip"))
        assert a["error"]["message"].startswith(text)
    assert repr(hass.data[BESTAND].lager.daten) == vorher


async def test_einspielen_nur_fuer_admins(hass, hass_ws_client, hass_read_only_access_token):
    assert await async_setup_component(hass, DOMAIN, {})
    a = await Seite(await hass_ws_client(hass, hass_read_only_access_token))("einspielen", datei="x")
    assert a["error"]["code"] == "unauthorized"


async def test_unbenutzte_fotos_gehen_beim_start_weg(hass, seite, hass_client):
    client = await hass_client()
    behalten, weg = [(await seite("foto", datei=await hochladen(client, bild())))["result"]["ergebnis"] for _ in range(2)]
    await seite.tun("sorte_speichern", sorte={**ROT, "foto": behalten})
    b = hass.data[BESTAND]
    await b._store.async_save(b.lager.daten)
    await b.async_laden()
    assert (await client.get(f"/api/{DOMAIN}/foto/{behalten}")).status == 200
    assert (await client.get(f"/api/{DOMAIN}/foto/{weg}")).status == 404
    assert (await client.get(f"/api/{DOMAIN}/foto/{weg}?klein")).status == 404


async def test_seite_haengt_am_eintrag(hass, eintrag):
    panel = hass.data[frontend.DATA_PANELS][PFAD]
    assert (panel.sidebar_title, panel.require_admin) == ("Filament", False)
    adresse = panel.config["_panel_custom"]["module_url"]
    assert adresse.endswith("/panel.js") and VERSION in adresse
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert PFAD in hass.data[frontend.DATA_PANELS]
    await hass.config_entries.async_remove(eintrag.entry_id)
    await hass.async_block_till_done()
    assert PFAD not in hass.data[frontend.DATA_PANELS]


async def test_seite_liegt_bereit(hass, eintrag, hass_client):
    client = await hass_client()
    basis = hass.data[frontend.DATA_PANELS][PFAD].config["_panel_custom"]["module_url"].removesuffix("panel.js")
    for datei in ("panel.js", "filament-seite.js", "regeln.js", "leergewichte.js", "lit.js", "plex-400.woff2"):
        assert (await client.get(basis + datei)).status == 200, datei


async def test_druck_wird_von_der_rolle_abgezogen(hass, ablauf, drucker):
    lager = hass.data[BESTAND].lager
    nummer = hass.data[BESTAND].tun("sorte_speichern", {"sorte": ROT})
    rolle = next(r for r in lager.daten["rollen"] if r["sorte"] == nummer)
    hass.data[BESTAND].tun("rolle_ort", {"id": rolle["id"], "slot": 4})
    drucker.drucke("Teil.gcode", SLOT_2_30G, "/usb/TEIL.GCO")
    drucker.stick = {"/usb/TEIL.GCO": SLOT_2_30G}
    await ablauf.abfragen("PRINTING", 0)
    await ablauf.mmu(">T3*11.", "<T3 P5*22.")
    await ablauf.abfragen(prozent=100)
    await ablauf.abfragen("FINISHED")
    assert (lager.daten["rollen"][0]["rest"], lager.daten["rollen"][0]["status"]) == (970, "angebrochen")
    assert lager.daten["drucke"][0]["datei"] == "Teil.gcode"


async def test_bestand_aus_0_3_0_bekommt_statistik_und_behaelt_alles(hass, hass_storage):
    alt = deepcopy(BEISPIEL["daten"])
    verbrauch = alt["verbrauch"]
    for neu in ("orte", "verbrauch", "fruehere"):
        del alt[neu]
    for rolle in alt["rollen"]:
        del rolle["lager"]
    hass_storage[f"{DOMAIN}.bestand"] = {"version": 1, "minor_version": 1, "key": f"{DOMAIN}.bestand", "data": deepcopy(alt)}
    assert await async_setup_component(hass, DOMAIN, {})
    lager = hass.data[BESTAND].lager
    assert lager.fuer_app() == {**alt, "orte": [], "verbrauch": verbrauch, "fruehere": [], "rollen": [{**r, "lager": None} for r in alt["rollen"]]}
    assert [(v["sorte"], v["gramm"], v["tag"]) for v in lager.daten["verbrauch"]] == [(1, 62, "2026-12-28")]
    assert lager.daten["orte"] == []


async def test_lagerorte_ueber_die_seite_und_in_der_app(hass, seite):
    await seite.tun("sorte_speichern", sorte=ROT)
    rolle = hass.data[BESTAND].lager.daten["rollen"][0]["id"]
    ort = await seite.tun("ort_neu", name="Keller")
    await seite.tun("rolle_ort", id=rolle, slot=None, lager=ort)
    assert hass.data[BESTAND].lager.daten["rollen"][0]["lager"] == ort
    antwort = hass.data[BESTAND].abgleichen(None, None)["daten"]
    assert antwort["orte"] == [{"id": ort, "name": "Keller"}] and antwort["rollen"][0]["lager"] == ort


async def test_wiegen_und_trocknen_ueber_die_seite_und_in_der_app(hass, seite):
    await seite.tun("sorte_speichern", sorte=ROT)
    rolle = hass.data[BESTAND].lager.daten["rollen"][0]["id"]
    await seite.tun("rolle_wiegen", id=rolle, gewogen=619, leer=189)
    await seite.tun("rolle_daten", id=rolle, getrocknet="2026-12-20")
    await seite.tun("trocknen_frist", material="PLA", monate=6)
    antwort = hass.data[BESTAND].abgleichen(None, None)["daten"]
    assert (antwort["rollen"][0]["rest"], antwort["rollen"][0]["getrocknet"]) == (430, "2026-12-20")
    assert antwort["sorten"][0]["leergewicht"] == 189
    assert antwort["trocknen"] == {"PETG": 3, "PLA": 6}


async def test_bestand_aus_0_4_4_bekommt_leergewicht_und_trocknen(hass, hass_storage):
    alt = deepcopy(BEISPIEL["daten"])
    del alt["trocknen"]
    for sorte in alt["sorten"]:
        del sorte["leergewicht"]
    for rolle in alt["rollen"]:
        del rolle["getrocknet"]
    hass_storage[f"{DOMAIN}.bestand"] = {"version": 1, "minor_version": 1, "key": f"{DOMAIN}.bestand", "data": deepcopy(alt)}
    assert await async_setup_component(hass, DOMAIN, {})
    assert hass.data[BESTAND].lager.fuer_app() == {
        **alt, "trocknen": {"PETG": 3}, "sorten": [{**s, "leergewicht": None} for s in alt["sorten"]],
        "rollen": [{**r, "getrocknet": None} for r in alt["rollen"]]}
