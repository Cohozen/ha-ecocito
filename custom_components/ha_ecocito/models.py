"""Data models for the Ecocito integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .api import ALL_MATERIALS
from .invoice import Invoice

# A statistics kind of the portal and a material id, or ALL_MATERIALS.
type Series = tuple[str, int]


def series_key(series: Series) -> str:
    """Return a stable identifier fragment for a series."""
    kind, material_id = series
    material = "all" if material_id == ALL_MATERIALS else str(material_id)
    return f"{kind}_{material}"


@dataclass(frozen=True, slots=True)
class EcocitoData:
    """Account data read from the portal."""

    year: int
    materials: dict[int, str]
    # Twelve monthly counts, January first, by series then by year.
    history: dict[Series, dict[int, list[int]]]
    # Date of the latest event by kind, None when there is none.
    last_events: dict[str, datetime | None]
    # Invoices by kind then by billed year, newest first. A kind that could not
    # be read is missing here and has its error type in invoice_errors.
    invoices: dict[str, dict[int, list[Invoice]]]
    invoice_errors: dict[str, str]

    def active_series(self) -> list[Series]:
        """Return the series with at least one event in their history."""
        return [
            series
            for series, years in self.history.items()
            if any(any(months) for months in years.values())
        ]

    def current_year_total(self, series: Series) -> int:
        """Return the number of events of a series this year."""
        return sum(self.history.get(series, {}).get(self.year, []))

    def latest_invoice(self, kind: str) -> Invoice | None:
        """Return the invoice of the latest billed period, None without any."""
        years = self.invoices[kind]
        billed = [year for year, invoices in years.items() if invoices]
        return years[max(billed)][0] if billed else None

    def billed_kinds(self) -> list[str]:
        """Return the kinds with at least one invoice."""
        return [kind for kind in self.invoices if self.latest_invoice(kind)]
