"""Zugriff auf den Drucker über PrusaLink: Status, Auftrag, Druckdatei.

Nur lesend. Die Anmeldung (Digest) ist selbst gebaut: Die Buddy-Firmware
kommt mit der Angabe ``algorithm`` nicht zurecht, die fertige Bausteine
mitschicken.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import hashlib
import re
from typing import Any
from urllib.parse import quote

import aiohttp
from yarl import URL

from .druckdatei import Inhalt, Leser

_KURZ = aiohttp.ClientTimeout(total=10)
_LANG = aiohttp.ClientTimeout(total=None, connect=10, sock_read=30)
_STUECK = 32 * 1024
_PAUSE = 0.05
"""Nach jedem Stück kurz warten: Der Drucker liest beim Drucken vom selben
USB-Stick."""


class DruckerFehler(Exception):
    """Der Drucker hat nicht wie erwartet geantwortet."""


class NichtErreichbar(DruckerFehler):
    """Aus oder nicht im Netz."""


class AnmeldungAbgelehnt(DruckerFehler):
    """Benutzer oder Passwort falsch."""


class DateiFehlt(DruckerFehler):
    """Die Datei liegt (noch) nicht auf dem USB-Stick."""


def _md5(*teile: str) -> str:
    return hashlib.md5(":".join(teile).encode(), usedforsecurity=False).hexdigest()


class Drucker:
    """Ein Drucker mit PrusaLink."""

    def __init__(self, sitzung: aiohttp.ClientSession, adresse: str,
                 benutzer: str, passwort: str) -> None:
        self._sitzung = sitzung
        self._bereich = self._kennung = ""
        self.zugang(adresse, benutzer, passwort)

    def zugang(self, adresse: str, benutzer: str, passwort: str) -> None:
        """Adresse und Anmeldung setzen."""
        self._adresse = adresse.rstrip("/")
        self._benutzer, self._passwort = benutzer, passwort

    async def status(self) -> dict[str, Any]:
        """Druckerzustand, während eines Drucks mit ``job``."""
        async with self._hole("/api/v1/status") as antwort:
            return await antwort.json(content_type=None)

    async def auftrag(self) -> dict[str, Any] | None:
        """Laufender Auftrag mit Dateiangaben, None ohne Druck."""
        async with self._hole("/api/v1/job") as antwort:
            if antwort.status == 204:
                return None
            return await antwort.json(content_type=None)

    async def datei(self, pfad: str) -> Inhalt | None:
        """Druckdatei lesen, soweit nötig. None = es stehen keine Gramm drin.

        Kommt die Datei über Prusa Connect, liegt sie bis zum Druckende als
        ``p`` in einem Ordner mit dem Dateinamen.
        """
        for versuch in (pfad, f"{pfad}/p"):
            try:
                async with self._hole(quote(versuch, safe="/~"), _LANG) as antwort:
                    leser = Leser()
                    async for stueck in antwort.content.iter_chunked(_STUECK):
                        leser.lies(stueck)
                        if leser.fertig:
                            break
                        await asyncio.sleep(_PAUSE)
                    return leser.ergebnis()
            except DateiFehlt:
                continue
        raise DateiFehlt(pfad)

    @asynccontextmanager
    async def _hole(self, pfad: str, frist: aiohttp.ClientTimeout = _KURZ
                    ) -> AsyncGenerator[aiohttp.ClientResponse]:
        url = URL(self._adresse + pfad, encoded=True)
        try:
            antwort = await self._sitzung.get(url, headers=self._anmeldung(pfad),
                                              timeout=frist)
            if antwort.status == 401:
                self._neue_kennung(antwort)
                antwort = await self._sitzung.get(url, headers=self._anmeldung(pfad),
                                                  timeout=frist)
            try:
                if antwort.status == 401:
                    raise AnmeldungAbgelehnt("PrusaLink lehnt die Anmeldung ab")
                if antwort.status == 404:
                    raise DateiFehlt(pfad)
                if antwort.status >= 400:
                    raise DruckerFehler(f"HTTP {antwort.status} für {pfad}")
                yield antwort
            finally:
                antwort.release()
        except (aiohttp.ClientError, TimeoutError, OSError) as err:
            raise NichtErreichbar(str(err) or type(err).__name__) from err
        except RuntimeError as err:
            if not self._sitzung.closed:
                raise
            raise NichtErreichbar("Home Assistant fährt herunter") from err

    def _neue_kennung(self, antwort: aiohttp.ClientResponse) -> None:
        kopf = antwort.headers.get("WWW-Authenticate", "")
        antwort.release()
        werte = dict(re.findall(r'(\w+)="([^"]*)"', kopf))
        self._bereich = werte.get("realm", "")
        self._kennung = werte.get("nonce", "")

    def _anmeldung(self, pfad: str) -> dict[str, str]:
        if not self._kennung:
            return {}
        antwort = _md5(_md5(self._benutzer, self._bereich, self._passwort),
                       self._kennung, _md5("GET", pfad))
        return {"Authorization":
                f'Digest username="{self._benutzer}", realm="{self._bereich}", '
                f'nonce="{self._kennung}", uri="{pfad}", response="{antwort}"'}
