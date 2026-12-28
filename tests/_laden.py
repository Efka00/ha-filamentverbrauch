"""Lädt die reinen Module der Integration ohne Home Assistant.

Das Paket bekommt hier einen leeren Stellvertreter: Sein `__init__.py` (und
damit Home Assistant) wird nicht ausgeführt, Importe untereinander gehen.
"""

from __future__ import annotations

import importlib
from pathlib import Path
import sys
from types import ModuleType

PAKET = "filamentverbrauch_rein"

if PAKET not in sys.modules:
    paket = ModuleType(PAKET)
    paket.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "filamentverbrauch")]
    sys.modules[PAKET] = paket


def modul(name: str):
    return importlib.import_module(f"{PAKET}.{name}")
