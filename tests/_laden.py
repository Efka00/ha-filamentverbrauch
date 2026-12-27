"""Lädt die reinen Module der Integration über den Dateipfad.

So wird das Paket (und damit Home Assistant) nicht importiert: Die Tests
laufen ohne HA.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

PAKET = Path(__file__).resolve().parents[1] / "custom_components" / "filamentverbrauch"


def modul(name: str):
    schluessel = f"filamentverbrauch_{name}"
    if schluessel in sys.modules:
        return sys.modules[schluessel]
    spec = importlib.util.spec_from_file_location(schluessel, PAKET / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[schluessel] = m
    spec.loader.exec_module(m)
    return m
