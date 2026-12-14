"""Sensor with the yearly count of a series."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity

from .api import ALL_MATERIALS
from .coordinator import EcocitoCoordinator
from .entity import EcocitoEntity
from .models import Series, series_key


class EcocitoCountSensor(EcocitoEntity, SensorEntity):
    """Number of events of a series since 1 January.

    No state class: the full history goes to external statistics instead, so
    the recorder does not keep a second, shorter copy.
    """

    def __init__(self, coordinator: EcocitoCoordinator, series: Series) -> None:
        super().__init__(coordinator, series_key(series))
        kind, material_id = series
        self._series = series
        self._attr_translation_key = kind
        if material_id != ALL_MATERIALS:
            self._attr_translation_key = f"{kind}_material"
            self._attr_translation_placeholders = {
                "material": coordinator.data.materials[material_id]
            }

    @property
    def native_value(self) -> int:
        """Return the count of the current year."""
        return self.coordinator.data.current_year_total(self._series)
