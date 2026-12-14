"""Sensors of an Ecocito account."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import ALL_MATERIALS, EVENT_GRIDS
from .coordinator import EcocitoConfigEntry
from .count_sensor import EcocitoCountSensor
from .last_event_sensor import EcocitoLastEventSensor

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EcocitoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the yearly counts, by material when it has activity, and last dates.

    ponytail: a material first used after setup gets its sensor on the next
    reload of the entry.
    """
    coordinator = entry.runtime_data
    active = coordinator.data.active_series()
    async_add_entities(
        [
            *(
                EcocitoCountSensor(coordinator, series)
                for series in coordinator.data.history
                if series[1] == ALL_MATERIALS or series in active
            ),
            *(EcocitoLastEventSensor(coordinator, kind) for kind in EVENT_GRIDS),
        ]
    )
