"""Sensoren: letzter Druck, aktiver Slot, Slot-Meldung."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfMass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .anlage import AKTIV, KEINE, OHNE_SLOTS, Anlage
from .entity import VerbrauchEntity
from .meldungen import SLOTS


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback
                            ) -> None:
    anlage: Anlage = entry.runtime_data
    async_add_entities([
        LetzterDruck(anlage),
        LetzteMenge(anlage),
        AktiverSlot(anlage),
        SlotMeldung(anlage),
    ])


class LetzterDruck(VerbrauchEntity, SensorEntity):
    """Klartext, z. B. „28,4 g aus Slot 4“, dazu alle Einzelheiten."""

    _attr_icon = "mdi:printer-3d-nozzle"
    _unrecorded_attributes = frozenset({"verlauf"})

    def __init__(self, anlage: Anlage) -> None:
        super().__init__(anlage, "letzter_druck", "Letzter Druck")

    @property
    def native_value(self) -> str | None:
        druck = self.anlage.letzter
        return druck.text()[:255] if druck else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if (druck := self.anlage.letzter) is None:
            return None
        return {**druck.als_dict(),
                "verlauf": [{**d.als_dict(), "text": d.text()}
                            for d in self.anlage.verlauf]}


class LetzteMenge(VerbrauchEntity, SensorEntity):
    """Gramm des letzten Drucks als Zahl."""

    _attr_device_class = SensorDeviceClass.WEIGHT
    _attr_native_unit_of_measurement = UnitOfMass.GRAMS
    _attr_suggested_display_precision = 1

    def __init__(self, anlage: Anlage) -> None:
        super().__init__(anlage, "letzte_menge", "Letzte Menge")

    @property
    def native_value(self) -> float | None:
        druck = self.anlage.letzter
        return round(druck.gramm, 2) if druck and druck.gramm is not None else None


class AktiverSlot(VerbrauchEntity, SensorEntity):
    """Slot, dessen Filament gerade geladen ist."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_icon = "mdi:tray-full"
    _attr_options = ["keiner", *(f"Slot {n}" for n in range(1, SLOTS + 1))]

    def __init__(self, anlage: Anlage) -> None:
        super().__init__(anlage, "aktiver_slot", "Aktiver Slot")

    @property
    def native_value(self) -> str | None:
        if self.anlage.meldung != AKTIV:
            return None
        slot = self.anlage.verfolger.slot
        return f"Slot {slot}" if slot else "keiner"


class SlotMeldung(VerbrauchEntity, SensorEntity):
    """Diagnose: Kommen die Meldungen des Druckers an?"""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:lan-connect"
    _attr_options = [KEINE, OHNE_SLOTS, AKTIV]

    def __init__(self, anlage: Anlage) -> None:
        super().__init__(anlage, "slot_meldung", "Slot-Meldung")

    @property
    def native_value(self) -> str:
        return self.anlage.meldung
