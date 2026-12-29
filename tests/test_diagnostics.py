"""Tests for the Ecocito diagnostics export."""

from __future__ import annotations

import json

import aiohttp
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    _get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from .conftest import MockPortal
from .const import (
    LAST_EVENTS,
    MATERIALS,
    PRIVATE_ROW_FIELDS,
    SUBDOMAIN,
    USER_INPUT,
    VISIT_QUANTITIES,
)

UNREACHABLE = {"exc": aiohttp.ClientConnectionError()}
REJECTED = {"status": 302, "headers": {"Location": "/Usager/Profil/Connexion"}}


async def _download(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, entry: MockConfigEntry
) -> dict:
    """Return the integration data, after checking the whole file is anonymous."""
    export = await _get_diagnostics_for_config_entry(hass, hass_client, entry)
    text = json.dumps(export, ensure_ascii=False).lower()
    private = [
        SUBDOMAIN,
        entry.title,
        entry.unique_id,
        *USER_INPUT.values(),
        *PRIVATE_ROW_FIELDS.values(),
        *(moment[:10] for moment in LAST_EVENTS.values()),
    ]
    assert [value for value in private if str(value).lower() in text] == []
    return export["data"]


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Export the counts and the visit quantities, without personal data."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    data = await _download(hass, hass_client, mock_config_entry)

    assert data["state"] == "loaded"
    assert data["last_update_error"] is None
    assert data["year"] == 2026
    assert data["materials"] == {str(key): name for key, name in MATERIALS.items()}
    assert data["history"]["collections_28"]["2025"] == [1] * 12
    assert data["last_event_months"] == {
        "collections": "2026-06",
        "drop_off_points": None,
        "recycling_centres": "2026-02",
    }
    assert data["recycling_centre_visits"] == {"rows": [VISIT_QUANTITIES]}
    url = aioclient_mock.mock_calls[-1][1]
    assert url.query["take"] == "20"
    assert url.query["dateDebut"] == "2025-01-01T00:00:00.000Z"


async def test_diagnostics_after_failed_update(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Name the errors, whose messages hold the portal name."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    mock_portal(**UNREACHABLE)
    await mock_config_entry.runtime_data.async_refresh()

    data = await _download(hass, hass_client, mock_config_entry)

    assert data["last_update_error"] == "UpdateFailed"
    assert data["recycling_centre_visits"] == {"error": "EcocitoConnectionError"}


@pytest.mark.parametrize(
    ("response", "state"), [(UNREACHABLE, "setup_retry"), (REJECTED, "setup_error")]
)
async def test_diagnostics_without_setup(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
    response: dict[str, object],
    state: str,
) -> None:
    """Export the state of an entry that could not be set up."""
    mock_portal(**response)
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)

    assert await _download(hass, hass_client, mock_config_entry) == {"state": state}
