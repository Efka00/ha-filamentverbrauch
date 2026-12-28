"""Zugriff auf den Drucker über PrusaLink."""

import aiohttp
import pytest

from custom_components.filamentverbrauch import drucker as d

from .nachbau import BENUTZER, PASSWORT

GCODE = b"M73 P3 R9\nT1\nG1 X1 E1\n" + b"G1 X2 E1\n" * 20000 + b"; filament used [g] = 0.00, 28.40\n"


@pytest.fixture
async def sitzung():
    async with aiohttp.ClientSession() as s:
        yield s


@pytest.fixture
def zugriff(sitzung, drucker):
    return d.Drucker(sitzung, drucker.adresse, BENUTZER, PASSWORT)


async def test_status_ohne_druck(zugriff):
    status = await zugriff.status()
    assert status["printer"]["state"] == "IDLE"
    assert "job" not in status
    assert await zugriff.auftrag() is None


async def test_status_mit_druck(zugriff, drucker):
    drucker.drucke("Vase ä.gcode", GCODE)
    assert (await zugriff.status())["job"]["id"] == 42
    assert (await zugriff.auftrag())["file"]["display_name"] == "Vase ä.gcode"


async def test_anmeldung_wird_wiederverwendet_und_erneuert(zugriff, drucker):
    """Die Kennung der Firmware läuft ab, dann kommt mit 401 eine neue."""
    await zugriff.status()
    drucker.kennung = "8899aabbccddeeff"
    await zugriff.status()
    assert drucker.abfragen == ["/api/v1/status"] * 2


async def test_falsches_passwort(sitzung, drucker):
    zugriff = d.Drucker(sitzung, drucker.adresse, BENUTZER, "falsch")
    with pytest.raises(d.AnmeldungAbgelehnt):
        await zugriff.status()


async def test_drucker_aus(zugriff, drucker):
    await drucker.stop()
    with pytest.raises(d.NichtErreichbar):
        await zugriff.status()


async def test_datei_lesen(zugriff, drucker):
    drucker.stick["/usb/VASE~1.GCO"] = GCODE
    inhalt = await zugriff.datei("/usb/VASE~1.GCO")
    assert (inhalt.gramm, inhalt.reihenfolge, inhalt.start) == ([0.0, 28.4], [1], 3)


async def test_datei_mit_sonderzeichen_im_pfad(zugriff, drucker):
    drucker.stick["/usb/EIN ORDNER/A&B#1~1.GCO"] = GCODE
    assert (await zugriff.datei("/usb/EIN ORDNER/A&B#1~1.GCO")).gramm == [0.0, 28.4]


async def test_datei_waehrend_des_drucks_ueber_prusa_connect(zugriff, drucker):
    """Bis zum Druckende liegt die Datei als „p“ in einem Ordner."""
    drucker.stick["/usb/VASE~1.GCO/p"] = GCODE
    assert (await zugriff.datei("/usb/VASE~1.GCO")).gramm == [0.0, 28.4]


async def test_datei_fehlt(zugriff):
    with pytest.raises(d.DateiFehlt):
        await zugriff.datei("/usb/WEG.GCO")


async def test_datei_ohne_gramm(zugriff, drucker):
    drucker.stick["/usb/A.GCO"] = b"G28\n"
    assert await zugriff.datei("/usb/A.GCO") is None


async def test_home_assistant_faehrt_herunter(sitzung, zugriff):
    """Die gemeinsame Sitzung ist dann schon zu, das ist kein Fehler fürs Protokoll."""
    await zugriff.status()
    await sitzung.close()
    with pytest.raises(d.NichtErreichbar):
        await zugriff.status()
