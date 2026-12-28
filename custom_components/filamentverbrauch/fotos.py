"""Fotos der Sorten: prüfen, verkleinern, ablegen. Läuft im Hintergrund-Thread."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

from .lager import FOTONAME

KANTE = 1600
KANTE_KLEIN = 192
KLEIN = "klein"
"""Unterordner mit den kleinen Bildern für die Listen."""


class FotoFehler(Exception):
    """Das ist kein brauchbares Bild. Der Text ist für die Oberfläche."""


def _oeffnen(daten: bytes) -> Image.Image:
    try:
        bild = Image.open(BytesIO(daten), formats=("JPEG", "PNG", "WEBP"))
        return ImageOps.exif_transpose(bild)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError) as err:
        raise FotoFehler("Das Bild lässt sich nicht lesen. Es gehen JPEG, PNG und WebP") from err


def _schreiben(bild: Image.Image, ziel: Path, kante: int) -> None:
    bild = bild.copy()
    bild.thumbnail((kante, kante))
    ziel.parent.mkdir(parents=True, exist_ok=True)
    if ziel.suffix == ".png":
        bild.save(ziel, "PNG")
    else:
        bild.convert("RGB").save(ziel, "JPEG", quality=88)


def neu(daten: bytes, ordner: Path) -> str:
    """Hochgeladenes Bild ablegen, Freigestelltes bleibt durchsichtig."""
    bild = _oeffnen(daten)
    durchsichtig = bild.has_transparency_data
    if durchsichtig:
        bild = bild.convert("RGBA")
    name = f"{uuid4()}.{'png' if durchsichtig else 'jpg'}"
    _schreiben(bild, ordner / name, KANTE)
    _schreiben(bild, ordner / KLEIN / name, KANTE_KLEIN)
    return name


def uebernehmen(name: str, daten: bytes, ordner: Path) -> bool:
    """Foto aus einem Backup unverändert ablegen. Falsch, wenn es kaputt ist."""
    try:
        bild = _oeffnen(daten)
        if bild.has_transparency_data:
            bild = bild.convert("RGBA")
        _schreiben(bild, ordner / KLEIN / name, KANTE_KLEIN)
    except (FotoFehler, OSError):
        return False
    (ordner / name).write_bytes(daten)
    return True


def pfad(ordner: Path, name: str, klein: bool) -> Path | None:
    """Datei zu einem Foto, None wenn es sie nicht gibt."""
    if not FOTONAME.fullmatch(name):
        return None
    datei = ordner / KLEIN / name if klein else ordner / name
    return datei if datei.is_file() else None


def aufraeumen(ordner: Path, benutzt: set[str]) -> None:
    """Fotos löschen, die keine Sorte mehr hat."""
    for datei in [*ordner.glob("*"), *(ordner / KLEIN).glob("*")]:
        if datei.is_file() and datei.name not in benutzt:
            datei.unlink()
