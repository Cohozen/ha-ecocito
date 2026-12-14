"""Data models for the Ecocito integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .api import ALL_MATERIALS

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
