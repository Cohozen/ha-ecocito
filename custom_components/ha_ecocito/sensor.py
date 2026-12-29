"""Sensors of an Ecocito account."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import ALL_MATERIALS, EVENT_GRIDS
from .coordinator import EcocitoConfigEntry
from .count_sensor import EcocitoCountSensor
from .last_event_sensor import EcocitoLastEventSensor
from .last_invoice_sensor import EcocitoLastInvoiceSensor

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
            EcocitoLastInvoiceSensor(coordinator, "collections"),
        ]
    )

    added = {"collections"}

    @callback
    def add_invoice_sensors() -> None:
        """Add the other kinds once billed: few accounts have such invoices.

        Done on every refresh, as the invoices may be unreadable at setup.
        """
        kinds = [kind for kind in coordinator.data.billed_kinds() if kind not in added]
        added.update(kinds)
        async_add_entities(
            EcocitoLastInvoiceSensor(coordinator, kind) for kind in kinds
        )

    add_invoice_sensors()
    entry.async_on_unload(coordinator.async_add_listener(add_invoice_sensors))
