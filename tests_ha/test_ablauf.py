"""Ganzer Weg in Home Assistant: Drucker-Nachbau, Meldungen, Entities."""

import asyncio
from datetime import timedelta
import socket
from time import monotonic

from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    flush_store,
)

from custom_components.filamentverbrauch.const import CONF_DRUCKER, CONF_PORT, DOMAIN
from custom_components.filamentverbrauch.drucker import DateiFehlt

from .nachbau import BENUTZER, PASSWORT

LETZTER = "sensor.filamentverbrauch_letzter_druck"
MENGE = "sensor.filamentverbrauch_letzte_menge"
AKTIV = "sensor.filamentverbrauch_aktiver_slot"
MELDUNG = "sensor.filamentverbrauch_slot_meldung"
EREIGNIS = "event.filamentverbrauch_druck_beendet"

SLOT_2_30G = b"M73 P20 R9\nT1\nG1 X1 E1\n; filament used [g] = 0.00, 30.00, 0.00\n"
ZWEIFARBIG = b"M73 P0 R9\nT2\nT0\n; filament used [g] = 12.00, 0.00, 8.00\n"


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


async def test_druck_aus_anderem_slot(ablauf, drucker):
    """Datei für Slot 2 geschnitten, am Drucker Slot 4 gewählt."""
    drucker.drucke("vase.gcode", SLOT_2_30G)
    await ablauf.abfragen()
    await ablauf.mmu(">T3*11.")
    assert ablauf.zustand(AKTIV) == "Slot 4"
    await ablauf.abfragen(prozent=60)
    await ablauf.mmu(">U0*22.")
    assert ablauf.zustand(AKTIV) == "keiner"
    await ablauf.abfragen("FINISHED", 100)

    assert ablauf.zustand(LETZTER) == "30,0 g aus Slot 4"
    assert ablauf.zustand(MENGE) == "30.0"
    attribute = ablauf.attribute(LETZTER)
    assert attribute["datei"] == "vase.gcode"
    assert attribute["ergebnis"] == "fertig"
    assert attribute["slots"] == [{"slot": 4, "gramm": 30.0}]
    assert attribute["zuordnung"] == "gemeldet"
    assert len(attribute["verlauf"]) == 1


async def test_ereignis_je_druck(ablauf, drucker):
    assert ablauf.zustand(EREIGNIS) == "unknown"
    for erwartet in ("fertig", "abgebrochen"):
        drucker.drucke("vase.gcode", SLOT_2_30G)
        await ablauf.abfragen(prozent=60)
        await ablauf.abfragen("FINISHED" if erwartet == "fertig" else "STOPPED")
        attribute = ablauf.attribute(EREIGNIS)
        assert attribute["event_type"] == erwartet
        assert attribute["nummer"] == drucker.nummer
    assert attribute["slots"] == [{"slot": 2, "gramm": 15.0}]
    assert attribute["zuordnung"] == "datei"
    assert ablauf.zustand(LETZTER) == "15,0 g aus Slot 2 (laut Datei)"
    assert [d["ergebnis"] for d in ablauf.attribute(LETZTER)["verlauf"]] == [
        "abgebrochen", "fertig"]


async def test_mehrfarbig_mit_getauschten_slots(ablauf, drucker):
    drucker.drucke("bunt.gcode", ZWEIFARBIG)
    await ablauf.abfragen()
    await ablauf.mmu(">T4*11.", "<T4 P5*22.", "<T4 F0*22.")
    await ablauf.abfragen(prozent=50)
    await ablauf.mmu(">T0*11.")
    await ablauf.abfragen("FINISHED")
    assert ablauf.zustand(LETZTER) == "12,0 g aus Slot 1, 8,0 g aus Slot 5"


async def test_datei_kommt_noch_ueber_prusa_connect(ablauf, drucker):
    """Während der Übertragung wird nicht gelesen, danach aus dem Ordner."""
    drucker.drucke("vase.gcode", SLOT_2_30G)
    drucker.stick = {"/usb/VASE~1.GCO/p": SLOT_2_30G}
    drucker.uebertragung = True
    await ablauf.abfragen(prozent=10)
    assert not [a for a in drucker.abfragen if a.startswith("/usb/")]
    drucker.uebertragung = False
    await ablauf.abfragen(prozent=20)
    assert "/usb/VASE~1.GCO/p" in drucker.abfragen
    await ablauf.abfragen("FINISHED")
    assert ablauf.zustand(MENGE) == "30.0"


async def test_datei_wird_je_druck_nur_einmal_gelesen(ablauf, drucker):
    drucker.drucke("vase.gcode", SLOT_2_30G)
    for prozent in (0, 20, 40, 60):
        await ablauf.abfragen(prozent=prozent)
    await ablauf.abfragen("FINISHED")
    assert len([a for a in drucker.abfragen if a.startswith("/usb/")]) == 1


async def test_zwei_drucke_direkt_nacheinander(ablauf, drucker):
    """Der zweite wartet nicht auf die Pause nach einem Leseversuch."""
    for _ in range(2):
        drucker.drucke("vase.gcode", SLOT_2_30G)
        await ablauf.abfragen(prozent=10)
        assert drucker.nummer in ablauf.e.runtime_data._inhalte


async def test_nach_einem_fehlversuch_wird_wieder_gelesen(ablauf, drucker, monkeypatch):
    """Auch wenn der Versuch sofort scheitert, ohne auf das Netz zu warten."""
    anlage = ablauf.e.runtime_data

    async def kaputt(pfad):
        raise DateiFehlt(pfad)

    with monkeypatch.context() as m:
        m.setattr(anlage._drucker, "datei", kaputt)
        drucker.drucke("vase.gcode", SLOT_2_30G)
        await ablauf.abfragen(prozent=10)
    drucker.drucke("vase.gcode", SLOT_2_30G)
    await ablauf.abfragen(prozent=20)
    assert drucker.nummer in anlage._inhalte


async def test_entfernen_loescht_den_speicher(hass, hass_storage, eintrag):
    schluessel = f"{DOMAIN}.{eintrag.entry_id}"
    await hass.config_entries.async_unload(eintrag.entry_id)
    assert schluessel in hass_storage
    await hass.config_entries.async_remove(eintrag.entry_id)
    assert schluessel not in hass_storage


async def test_fertig_waehrend_die_datei_noch_gelesen_wird(hass, ablauf, drucker):
    drucker.bremse = asyncio.Event()
    drucker.drucke("vase.gcode", SLOT_2_30G)
    anlage = ablauf.e.runtime_data
    await anlage.async_abfragen()
    await asyncio.sleep(0.05)
    drucker.zustand = "FINISHED"
    await anlage.async_abfragen()
    await asyncio.sleep(0.05)
    assert anlage.letzter is None
    drucker.bremse.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ablauf.zustand(MENGE) == "30.0"
    assert len([a for a in drucker.abfragen if a.startswith("/usb/")]) == 1


async def test_datei_ohne_gramm_wird_nicht_dauernd_gelesen(ablauf, drucker):
    drucker.drucke("vase.gcode", b"G28\n")
    for prozent in (0, 10, 20, 30):
        await ablauf.abfragen(prozent=prozent)
    assert len([a for a in drucker.abfragen if a.startswith("/usb/")]) == 1


async def test_datei_nicht_lesbar(ablauf, drucker, monkeypatch):
    """Drucker nach dem Druck gleich ausgeschaltet: Slot bleibt bekannt."""
    monkeypatch.setattr(
        "custom_components.filamentverbrauch.anlage.WARTEN_AUF_DATEI", 0)
    drucker.drucke("vase.gcode", SLOT_2_30G)
    drucker.stick.clear()
    await ablauf.abfragen()
    await ablauf.mmu(">T3*11.")
    await ablauf.abfragen(prozent=99)
    await ablauf.abfragen("FINISHED")
    assert ablauf.zustand(LETZTER) == "Gramm unbekannt, Slot 4"
    assert ablauf.zustand(MENGE) == "unknown"
    assert ablauf.attribute(EREIGNIS)["event_type"] == "fertig"


async def test_abbruch_beim_heizen_ist_kein_druck(ablauf, drucker):
    drucker.drucke("vase.gcode", SLOT_2_30G)
    await ablauf.abfragen(prozent=5)
    await ablauf.mmu(">Q0*ea.")
    await ablauf.abfragen("STOPPED")
    assert ablauf.zustand(LETZTER) == "unknown"
    assert ablauf.zustand(EREIGNIS) == "unknown"


async def test_anzeige_der_slot_meldung(ablauf, monkeypatch):
    """Hilft beim Einrichten am Drucker."""
    assert ablauf.zustand(MELDUNG) == "keine"
    await ablauf.melde('filament v="PLA"', "heap v=1i")
    assert ablauf.zustand(MELDUNG) == "ohne Slots"
    assert ablauf.zustand(AKTIV) == "unknown"
    await ablauf.mmu(">Q0*ea.")
    assert ablauf.zustand(MELDUNG) == "aktiv"
    assert ablauf.zustand(AKTIV) == "keiner"
    monkeypatch.setattr("custom_components.filamentverbrauch.anlage.monotonic",
                        lambda: monotonic() + 300)
    await ablauf.abfragen()
    assert ablauf.zustand(MELDUNG) == "keine"
    assert ablauf.zustand(AKTIV) == "unknown"


async def test_fremde_pakete_stoeren_nicht(ablauf, drucker):
    drucker._udp.sendto(b"\xff\x00quatsch", ("127.0.0.1", ablauf.e.data[CONF_PORT]))
    await ablauf.melde()
    assert ablauf.zustand(MELDUNG) == "ohne Slots"


async def test_neustart_mitten_im_druck(hass, ablauf, drucker, eintrag):
    drucker.drucke("vase.gcode", SLOT_2_30G)
    await ablauf.abfragen()
    await ablauf.mmu(">T3*11.")
    await ablauf.abfragen(prozent=40)
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    await ablauf.abfragen("FINISHED")
    assert ablauf.zustand(LETZTER) == "30,0 g aus Slot 4"
    assert len([a for a in drucker.abfragen if a.startswith("/usb/")]) == 1


async def test_absturz_mitten_im_druck(hass, hass_storage, ablauf, drucker, eintrag):
    """Auftrag, Inhalt und Slot warten nach der Änderung aufs Speichern."""
    drucker.drucke("vase.gcode", SLOT_2_30G)
    await ablauf.abfragen()
    await ablauf.mmu(">T3*11.")
    await flush_store(eintrag.runtime_data._store)
    daten = hass_storage[f"{DOMAIN}.{eintrag.entry_id}"]["data"]
    assert daten["verfolger"]["auftrag"]["folge"] == [4]
    assert daten["verfolger"]["auftrag"]["datei"] == "vase.gcode"
    assert daten["inhalt"]["gramm"] == [0.0, 30.0, 0.0]


async def test_letzter_druck_nach_neustart(hass, ablauf, drucker, eintrag):
    drucker.drucke("vase.gcode", SLOT_2_30G)
    await ablauf.abfragen(prozent=50)
    await ablauf.abfragen("FINISHED")
    await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert ablauf.zustand(MENGE) == "30.0"
    assert ablauf.attribute(LETZTER)["datei"] == "vase.gcode"


async def test_drucker_aus(hass, ablauf, drucker, caplog):
    """Der Drucker ist meistens aus, das darf nichts ins Protokoll schreiben."""
    await drucker.stop()
    await ablauf.abfragen()
    await ablauf.abfragen()
    assert "filamentverbrauch" not in "".join(
        r.getMessage() + r.name for r in caplog.records if r.levelname in ("WARNING", "ERROR"))
    await drucker.start()
    drucker.drucke("vase.gcode", SLOT_2_30G)
    await ablauf.abfragen(prozent=50)
    await ablauf.abfragen("FINISHED")
    assert ablauf.zustand(MENGE) == "30.0"


async def test_neues_passwort_in_prusalink(hass, ablauf, drucker, quelle):
    hass.config_entries.async_update_entry(quelle, data={**quelle.data, "password": "falsch"})
    drucker.kennung = "8899aabbccddeeff"
    drucker.drucke("vase.gcode", SLOT_2_30G)
    await ablauf.abfragen(prozent=10)
    assert ablauf.e.runtime_data.verfolger.auftrag is None
    hass.config_entries.async_update_entry(quelle, data={**quelle.data, "password": PASSWORT})
    await ablauf.abfragen(prozent=20)
    assert ablauf.e.runtime_data.verfolger.auftrag is not None


async def test_fragt_von_selbst_ab(hass, ablauf, drucker):
    drucker.drucke("vase.gcode", SLOT_2_30G)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=16))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert ablauf.e.runtime_data.verfolger.auftrag is not None


async def test_port_belegt(hass, quelle):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("0.0.0.0", 0))
        e = MockConfigEntry(domain=DOMAIN, data={
            CONF_DRUCKER: quelle.entry_id, CONF_PORT: s.getsockname()[1]})
        e.add_to_hass(hass)
        assert not await hass.config_entries.async_setup(e.entry_id)
        assert e.state is ConfigEntryState.SETUP_RETRY
        assert "UDP-Port" in e.reason


async def test_prusalink_geloescht(hass, eintrag, quelle):
    await hass.config_entries.async_unload(eintrag.entry_id)
    await hass.config_entries.async_remove(quelle.entry_id)
    assert not await hass.config_entries.async_setup(eintrag.entry_id)
    assert eintrag.state is ConfigEntryState.SETUP_ERROR


async def test_entladen_gibt_den_port_frei(hass, eintrag):
    assert await hass.config_entries.async_unload(eintrag.entry_id)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("0.0.0.0", eintrag.data[CONF_PORT]))
