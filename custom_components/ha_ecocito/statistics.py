"""Long-term statistics with the whole history of an Ecocito account."""

from __future__ import annotations

from datetime import UTC, datetime

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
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


async def async_import_history(
    hass: HomeAssistant, entry: ConfigEntry, data: EcocitoData
) -> None:
    """Write one statistics row per past month, at the start of the month.

    The recorder replaces rows that already exist, so the whole history is
    written again on every refresh. The running sum goes on from the last row
    before it, which an earlier import with a longer history may have left.
    """
    now = dt_util.now()
    # Home Assistant groups the rows by month in its own time zone.
    time_zone = dt_util.get_default_time_zone()
    for series in data.active_series():
        kind, material_id = series
        name = f"{entry.title} {KIND_NAMES[kind]}"
        if material_id != ALL_MATERIALS:
            name = f"{name} {data.materials[material_id]}"
        months = [
            (datetime(year, month, 1, tzinfo=time_zone), count)
            for year, counts in sorted(data.history[series].items())
            for month, count in enumerate(counts, start=1)
        ]
        months = [(start, count) for start, count in months if start <= now]
        if not months:
            # The portal's year can start before Home Assistant's.
            continue
        await _async_import_values(hass, statistic_id(entry, series), name, months)


async def _async_import_values(
    hass: HomeAssistant,
    statistic_id: str,
    name: str,
    values: list[tuple[datetime, int]],
) -> None:
    """Write a statistics row per dated value, oldest first."""
    total = await _async_sum_before(hass, statistic_id, values[0][0])
    rows: list[StatisticData] = []
    for start, value in values:
        total += value
        rows.append(StatisticData(start=start, state=value, sum=total))
    async_add_external_statistics(
        hass,
        StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            name=name,
            source=DOMAIN,
            statistic_id=statistic_id,
            unit_class=None,
            unit_of_measurement=None,
        ),
        rows,
    )


async def _async_sum_before(
    hass: HomeAssistant, statistic_id: str, start: datetime
) -> float:
    stats = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        datetime.fromtimestamp(0, UTC),
        start,
        {statistic_id},
        "hour",
        None,
        {"sum"},
    )
    rows = stats.get(statistic_id)
    if not rows:
        return 0
    return rows[-1]["sum"]
