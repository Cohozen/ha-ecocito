"""Sensors with the yearly counts of an Ecocito account."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import ALL_MATERIALS
from .const import DOMAIN
from .coordinator import EcocitoConfigEntry, EcocitoCoordinator
from .models import Series, series_key

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EcocitoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the total of each kind, and each material with activity.

    ponytail: a material first used after setup gets its sensor on the next
    reload of the entry.
    """
    coordinator = entry.runtime_data
    active = coordinator.data.active_series()
    async_add_entities(
        EcocitoCountSensor(coordinator, series)
        for series in coordinator.data.history
        if series[1] == ALL_MATERIALS or series in active
    )


class EcocitoCountSensor(CoordinatorEntity[EcocitoCoordinator], SensorEntity):
    """Number of events of a series since 1 January.

    No state class: the full history goes to external statistics instead, so
    the recorder does not keep a second, shorter copy.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: EcocitoCoordinator, series: Series) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        kind, material_id = series
        self._series = series
        self._attr_unique_id = f"{entry.entry_id}_{series_key(series)}"
        self._attr_translation_key = kind
        if material_id != ALL_MATERIALS:
            self._attr_translation_key = f"{kind}_material"
            self._attr_translation_placeholders = {
                "material": coordinator.data.materials[material_id]
            }
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Ecocito",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=coordinator.client.portal_url,
        )

    @property
    def native_value(self) -> int:
        """Return the count of the current year."""
        return self.coordinator.data.current_year_total(self._series)
