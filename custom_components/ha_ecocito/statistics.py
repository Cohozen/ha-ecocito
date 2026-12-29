"""Long-term statistics with the whole history of an Ecocito account."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .api import ALL_MATERIALS
from .const import CURRENCY, DOMAIN
from .models import EcocitoData, series_key

KIND_NAMES = {
    "collections": "collections",
    "drop_off_points": "drop-off point deposits",
    "recycling_centres": "recycling centre visits",
}
INVOICE_NAMES = {
    "collections": "collection invoices",
    "recycling_centres": "recycling centre invoices",
}


def statistic_id(entry: ConfigEntry, key: str) -> str:
    """Return the external statistic id of a series or invoice key."""
    return f"{DOMAIN}:{entry.entry_id.lower()}_{key}"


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
        await _async_import_values(
            hass, statistic_id(entry, series_key(series)), name, months
        )


async def async_import_invoices(
    hass: HomeAssistant, entry: ConfigEntry, data: EcocitoData
) -> None:
    """Write the total of every billed year at its start, like the history.

    A kind never billed has no statistic. Once it has one, it is still written
    without any invoice left, to clear the cost of a withdrawn invoice.
    """
    now = dt_util.now()
    time_zone = dt_util.get_default_time_zone()
    billed = data.billed_kinds()
    for kind, invoices_by_year in data.invoices.items():
        invoices_id = statistic_id(entry, f"invoices_{kind}")
        if kind not in billed and not await _async_has_rows(hass, invoices_id):
            continue
        years = [
            (
                datetime(year, 1, 1, tzinfo=time_zone),
                sum((invoice.amount for invoice in invoices), Decimal(0)),
            )
            for year, invoices in sorted(invoices_by_year.items())
        ]
        await _async_import_values(
            hass,
            invoices_id,
            f"{entry.title} {INVOICE_NAMES[kind]}",
            [(start, amount) for start, amount in years if start <= now],
            CURRENCY,
        )


async def _async_import_values(
    hass: HomeAssistant,
    statistic_id: str,
    name: str,
    values: Sequence[tuple[datetime, int | Decimal]],
    unit: str | None = None,
) -> None:
    """Write a statistics row per dated value, oldest first."""
    # Decimal, so that adding amounts does not drift.
    total = Decimal(str(await _async_sum_before(hass, statistic_id, values[0][0])))
    rows: list[StatisticData] = []
    for start, value in values:
        total += value
        rows.append(StatisticData(start=start, state=float(value), sum=float(total)))
    async_add_external_statistics(
        hass,
        StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            name=name,
            source=DOMAIN,
            statistic_id=statistic_id,
            unit_class=None,
            unit_of_measurement=unit,
        ),
        rows,
    )


async def _async_has_rows(hass: HomeAssistant, statistic_id: str) -> bool:
    stats = await get_instance(hass).async_add_executor_job(
        get_last_statistics, hass, 1, statistic_id, False, {"state"}
    )
    return bool(stats)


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
