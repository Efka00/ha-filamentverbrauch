"""Nachbau eines Prusa-Druckers für die Tests.

Verhält sich an den Stellen, auf die es ankommt, wie die Buddy-Firmware 8.0:
Anmeldung ohne ``qop``, Auftrag nur solange gedruckt wird, Datei während der
Übertragung als Ordner mit der Teildatei ``p``, Slot-Meldungen per UDP.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import socket
from typing import Any

from aiohttp import web

BENUTZER, PASSWORT, BEREICH = "maker", "geheim", "Printer API"
MIT_AUFTRAG = ("PRINTING", "PAUSED", "ATTENTION")


def _md5(*teile: str) -> str:
    return hashlib.md5(":".join(teile).encode()).hexdigest()


class Nachbau:
    """Ein Drucker mit USB-Stick, den der Test von Hand steuert."""

    def __init__(self) -> None:
        self.zustand = "IDLE"
        self.nummer = 41
        self.prozent = 0.0
        self.dauer = 0
        self.name = ""
        self.pfad = ""
        self.stick: dict[str, bytes] = {}
        self.uebertragung = False
        self.bremse: asyncio.Event | None = None
        self.kennung = "0011223344556677"
        self.abfragen: list[str] = []
        self._server: web.AppRunner | None = None
        self.port = 0
        self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._paket = 0

    @property
    def adresse(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    async def start(self, port: int = 0) -> None:
        app = web.Application()
        app.router.add_route("*", "/{rest:.*}", self._antwort)
        self._server = web.AppRunner(app)
        await self._server.setup()
        stelle = web.TCPSite(self._server, "127.0.0.1", port or self.port)
        await stelle.start()
        self.port = stelle._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """Ausschalten."""
        if self._server is not None:
            await self._server.cleanup()
            self._server = None

    def drucke(self, name: str, inhalt: bytes, pfad: str = "/usb/VASE~1.GCO") -> None:
        """Neuer Druck: Die Auftragsnummer steigt, wie bei der Firmware."""
        self.nummer += 1
        self.name, self.pfad = name, pfad
        self.stick[pfad] = inhalt
        self.zustand, self.prozent, self.dauer = "PRINTING", 0.0, 0

    def melde(self, port: int, *werte: str) -> None:
        """Netzwerkmeldung schicken, z. B. ``mmu_comm v=">T1*52."``."""
        self._paket += 1
        kopf = (f"<14>1 - 00:00:5e:00:53:01 buddy - - - "
                f"msg={self._paket},tm=1000,v=4 ")
        text = kopf + "".join(f"{w} 1200\n" for w in werte)
        self._udp.sendto(text.encode(), ("127.0.0.1", port))

    # Webserver

    async def _antwort(self, anfrage: web.Request) -> web.StreamResponse:
        pfad = anfrage.raw_path
        if not self._angemeldet(anfrage):
            return web.Response(status=401, text="401: Unauthorized", headers={
                "WWW-Authenticate": f'Digest realm="{BEREICH}", '
                                    f'nonce="{self.kennung}", stale=false'})
        self.abfragen.append(pfad)
        if pfad.startswith("/usb/"):
            if self.bremse is not None:
                await self.bremse.wait()
            return self._datei(anfrage)
        antworten = {"/api/v1/status": self._status, "/api/v1/job": self._job,
                     "/api/v1/info": self._info, "/api/version": self._version,
                     "/api/printer": self._printer}
        if (funktion := antworten.get(pfad)) is None:
            return web.Response(status=404)
        daten = funktion()
        return web.Response(status=204) if daten is None else web.json_response(daten)

    def _angemeldet(self, anfrage: web.Request) -> bool:
        kopf = anfrage.headers.get("Authorization", "")
        werte = dict(re.findall(r'(\w+)="([^"]*)"', kopf))
        if werte.get("nonce") != self.kennung or "algorithm" in kopf:
            return False
        ha1 = _md5(BENUTZER, BEREICH, PASSWORT)
        ha2 = _md5(anfrage.method, anfrage.raw_path)
        return werte.get("response") == _md5(ha1, self.kennung, ha2)

    def _datei(self, anfrage: web.Request) -> web.StreamResponse:
        inhalt = self.stick.get(anfrage.path)
        if inhalt is None:
            return web.Response(status=404)
        return web.Response(body=inhalt, content_type="text/x.gcode")

    def _auftrag(self) -> dict[str, Any] | None:
        if self.zustand not in MIT_AUFTRAG:
            return None
        return {"id": self.nummer, "progress": self.prozent,
                "time_remaining": 60, "time_printing": self.dauer}

    def _status(self) -> dict[str, Any]:
        daten: dict[str, Any] = {}
        if (job := self._auftrag()) is not None:
            daten["job"] = job
        daten["storage"] = {"path": "/usb/", "name": "usb", "read_only": False}
        if self.uebertragung:
            daten["transfer"] = {"id": 5, "time_transferring": 3, "progress": 10.0,
                                 "transferred": 1000}
        daten["printer"] = {
            "state": self.zustand, "temp_bed": 25.0, "target_bed": 0.0,
            "temp_nozzle": 25.0, "target_nozzle": 0.0, "axis_z": 1.0, "flow": 100,
            "speed": 100, "fan_hotend": 0, "fan_print": 0}
        return daten

    def _job(self) -> dict[str, Any] | None:
        if (job := self._auftrag()) is None:
            return None
        ordner, _, kurz = self.pfad.rpartition("/")
        return {**job, "state": self.zustand, "file": {
            "refs": {"icon": f"/thumb/s{self.pfad}", "thumbnail": f"/thumb/l{self.pfad}",
                     "download": self.pfad},
            "name": kurz, "display_name": self.name, "path": ordner,
            "size": len(self.stick.get(self.pfad, b"")), "m_timestamp": 1800000000}}

    def _info(self) -> dict[str, Any]:
        return {"nozzle_diameter": 0.4, "mmu": True, "serial": "TEST-1",
                "hostname": "testdrucker", "min_extrusion_temp": 170}

    def _version(self) -> dict[str, Any]:
        return {"api": "2.0.0", "server": "2.1.2", "nozzle_diameter": 0.4,
                "text": "PrusaLink", "hostname": "testdrucker", "firmware": "8.0.0",
                "printer": "1.4.1", "capabilities": {"upload-by-put": True}}

    def _printer(self) -> dict[str, Any]:
        druckt = self.zustand in MIT_AUFTRAG
        return {"telemetry": {"temp-bed": 25.0, "temp-nozzle": 25.0, "print-speed": 100,
                              "z-height": 1.0, "material": "PLA" if druckt else "---"},
                "temperature": {
                    "tool0": {"actual": 25.0, "target": 0.0, "display": 0.0, "offset": 0},
                    "bed": {"actual": 25.0, "target": 0.0, "offset": 0}},
                "state": {"text": "Printing" if druckt else "Operational", "flags": {
                    "link_state": self.zustand, "operational": not druckt, "paused": False,
                    "printing": druckt, "cancelling": False, "pausing": False,
                    "error": False, "sdReady": False, "closedOnError": False,
                    "ready": not druckt, "busy": False}}}
