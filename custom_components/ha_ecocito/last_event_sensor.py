"""Sensor with the date of the latest event of a kind."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity

from .coordinator import EcocitoCoordinator
from .entity import EcocitoEntity


class EcocitoLastEventSensor(EcocitoEntity, SensorEntity):
    """Date of the latest collection, deposit or visit of the account."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: EcocitoCoordinator, kind: str) -> None:
        super().__init__(coordinator, f"last_{kind}")
        self._kind = kind
        self._attr_translation_key = f"last_{kind}"

    @property
    def native_value(self) -> datetime | None:
        """Return the date of the latest event, if any."""
        return self.coordinator.data.last_events[self._kind]
