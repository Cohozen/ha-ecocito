"""Diagnostics export of the Ecocito integration.

Users attach this file to public issues. It only holds fields picked one by
one: the account, the badge and the places visited never enter it. Nor do exact
times, which could point to a household on a collection round.
"""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .api import ALL_MATERIALS
from .coordinator import EcocitoConfigEntry, EcocitoCoordinator
from .exceptions import EcocitoError
from .models import series_key

VISITS_KIND = "recycling_centres"
MAX_VISITS = 20
# Tells whether a portal fills the weight and the cost of the visits.
VISIT_FIELDS = (
    "QUANTITE_BRUTE",
    "QUANTITE_VIDE",
    "QUANTITE_NETTE",
    "QUANTITE_FACTUREE",
    "LIBELLE_UNITE_QUANTIFICATION",
    "LibelleMatiere",
    "Tarif",
    "MontantDetailTtc",
)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EcocitoConfigEntry
) -> dict[str, Any]:
    """Return the data read from the portal, without personal data."""
    diagnostics: dict[str, Any] = {"state": entry.state.value}
    if entry.state is not ConfigEntryState.LOADED:
        return diagnostics

    coordinator = entry.runtime_data
    data = coordinator.data
    return {
        **diagnostics,
        "last_update_error": _error_name(coordinator.last_exception),
        "year": data.year,
        "materials": data.materials,
        "history": {
            series_key(series): years for series, years in data.history.items()
        },
        "last_event_months": {
            kind: None if moment is None else moment.strftime("%Y-%m")
            for kind, moment in data.last_events.items()
        },
        "recycling_centre_visits": await _async_get_visits(coordinator),
    }


async def _async_get_visits(coordinator: EcocitoCoordinator) -> dict[str, Any]:
    """Read the latest recycling centre visits, or tell why it failed."""
    data = coordinator.data
    first_year = min(data.history[VISITS_KIND, ALL_MATERIALS])
    try:
        await coordinator.client.async_login()
        rows = await coordinator.client.async_get_latest_events(
            VISITS_KIND, first_year, data.year, MAX_VISITS
        )
    except EcocitoError as err:
        return {"error": _error_name(err)}
    return {
        "rows": [
            {field: row[field] for field in VISIT_FIELDS if field in row}
            for row in rows
        ]
    }


def _error_name(err: BaseException | None) -> str | None:
    """Return the type of an error: its message may hold the portal name."""
    return None if err is None else type(err).__name__
