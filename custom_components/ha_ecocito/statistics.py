"""Long-term statistics with the whole history of an Ecocito account."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .api import ALL_MATERIALS
from .const import DOMAIN
from .models import EcocitoData, Series, series_key

KIND_NAMES = {
    "collections": "collections",
    "drop_off_points": "drop-off point deposits",
    "recycling_centres": "recycling centre visits",
}


def statistic_id(entry: ConfigEntry, series: Series) -> str:
    """Return the external statistic id of a series."""
    return f"{DOMAIN}:{entry.entry_id.lower()}_{series_key(series)}"


@callback
def async_import_history(
    hass: HomeAssistant, entry: ConfigEntry, data: EcocitoData
) -> None:
    """Write one statistics row per past month, at the start of the month.

    The recorder replaces rows that already exist, so the whole history is
    written again on every refresh and the running sum stays consistent.
    """
    now = dt_util.now()
    # Home Assistant groups the rows by month in its own time zone.
    time_zone = dt_util.get_default_time_zone()
    for series in data.active_series():
        kind, material_id = series
        name = f"{entry.title} {KIND_NAMES[kind]}"
        if material_id != ALL_MATERIALS:
            name = f"{name} {data.materials[material_id]}"
        total = 0
        rows: list[StatisticData] = []
        for year, months in sorted(data.history[series].items()):
            for month, count in enumerate(months, start=1):
                start = datetime(year, month, 1, tzinfo=time_zone)
                if start > now:
                    break
                total += count
                rows.append(StatisticData(start=start, state=count, sum=total))
        async_add_external_statistics(
            hass,
            StatisticMetaData(
                mean_type=StatisticMeanType.NONE,
                has_sum=True,
                name=name,
                source=DOMAIN,
                statistic_id=statistic_id(entry, series),
                unit_class=None,
                unit_of_measurement=None,
            ),
            rows,
        )
