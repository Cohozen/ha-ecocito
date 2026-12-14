"""Data update coordinator for the Ecocito integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    ALL_MATERIALS,
    EVENT_GRIDS,
    PORTAL_TIMEZONE,
    STATISTICS_ENDPOINTS,
    EcocitoClient,
)
from .const import DOMAIN, MAX_HISTORY_YEARS, UPDATE_INTERVAL
from .exceptions import EcocitoAuthError, EcocitoError
from .models import EcocitoData, Series
from .statistics import async_import_history

_LOGGER = logging.getLogger(__name__)

# Recycling centre visits have no material filter on the portal.
KINDS_BY_MATERIAL = ("collections", "drop_off_points")

type EcocitoConfigEntry = ConfigEntry[EcocitoCoordinator]


class EcocitoCoordinator(DataUpdateCoordinator[EcocitoData]):
    """Fetch the Ecocito account data for all entities.

    The first refresh reads every past year with activity; the next ones only
    read the current year, and the previous one in January for late entries.
    """

    config_entry: EcocitoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: EcocitoConfigEntry,
        client: EcocitoClient,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> EcocitoData:
        today = dt_util.now(PORTAL_TIMEZONE)
        try:
            await self.client.async_login()
            if self.data is None:
                materials = await self.client.async_get_materials()
                history = await self._async_fetch_history(materials, today.year)
            else:
                materials = self.data.materials
                history = {
                    series: dict(years) for series, years in self.data.history.items()
                }
                years = (today.year,)
                if today.month == 1:
                    years = (today.year - 1, today.year)
                for year in years:
                    _store(history, year, await self._async_fetch_year(materials, year))
            last_events = {
                kind: await self.client.async_get_last_event(
                    kind,
                    _last_event_search_start(history, kind, today.year),
                    today.year,
                )
                for kind in EVENT_GRIDS
            }
        except EcocitoAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except EcocitoError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        data = EcocitoData(
            year=today.year,
            materials=materials,
            history=history,
            last_events=last_events,
        )
        await async_import_history(self.hass, self.config_entry, data)
        return data

    async def _async_fetch_history(
        self, materials: dict[int, str], current_year: int
    ) -> dict[Series, dict[int, list[int]]]:
        history: dict[Series, dict[int, list[int]]] = {}
        for year in range(current_year, current_year - MAX_HISTORY_YEARS, -1):
            counts = await self._async_fetch_year(materials, year)
            # ponytail: a whole year without activity ends the backfill, so
            # older years behind such a gap are skipped.
            if year < current_year and not any(map(any, counts.values())):
                break
            _store(history, year, counts)
        return history

    async def _async_fetch_year(
        self, materials: dict[int, str], year: int
    ) -> dict[Series, list[int]]:
        """Read every kind for a year; materials of a kind without events are zero."""
        counts: dict[Series, list[int]] = {}
        for kind in STATISTICS_ENDPOINTS:
            total = await self.client.async_get_monthly_counts(kind, year)
            counts[kind, ALL_MATERIALS] = total
            if kind not in KINDS_BY_MATERIAL:
                continue
            for material_id in materials:
                months = [0] * 12
                if any(total):
                    months = await self.client.async_get_monthly_counts(
                        kind, year, material_id
                    )
                counts[kind, material_id] = months
        return counts


def _store(
    history: dict[Series, dict[int, list[int]]],
    year: int,
    counts: dict[Series, list[int]],
) -> None:
    for series, months in counts.items():
        history.setdefault(series, {})[year] = months


def _last_event_search_start(
    history: dict[Series, dict[int, list[int]]], kind: str, current_year: int
) -> int:
    """Return where to start searching the last event of a kind.

    The latest year with events, and at least the previous year, where the
    portal may add a December event after the year changed.
    """
    years = history.get((kind, ALL_MATERIALS), {})
    active = [year for year, months in years.items() if any(months)]
    return min(max(active, default=current_year), current_year - 1)
