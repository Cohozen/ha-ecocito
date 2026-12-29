"""Sensor with the amount of the latest invoice of a kind."""

from __future__ import annotations

from decimal import Decimal

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity

from .const import CURRENCY
from .coordinator import EcocitoCoordinator
from .entity import EcocitoEntity


class EcocitoLastInvoiceSensor(EcocitoEntity, SensorEntity):
    """Amount of the invoice of the latest billed period.

    Unavailable while the invoices cannot be read, unknown without any invoice.
    """

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = CURRENCY
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: EcocitoCoordinator, kind: str) -> None:
        super().__init__(coordinator, f"last_invoice_{kind}")
        self._kind = kind
        self._attr_translation_key = f"last_invoice_{kind}"

    @property
    def available(self) -> bool:
        """Return whether the invoices of this kind could be read."""
        return super().available and self._kind in self.coordinator.data.invoices

    @property
    def native_value(self) -> Decimal | None:
        """Return the amount of the latest invoice, if any."""
        invoice = self.coordinator.data.latest_invoice(self._kind)
        return None if invoice is None else invoice.amount

    @property
    def extra_state_attributes(self) -> dict[str, str] | None:
        """Return the billed period, as the portal names it."""
        invoice = self.coordinator.data.latest_invoice(self._kind)
        return None if invoice is None else {"period": invoice.period}
