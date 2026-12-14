"""Tests for the Ecocito setup and its coordinator."""

from __future__ import annotations

import aiohttp
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_ecocito.const import DOMAIN

from .conftest import MockPortal
from .const import STATISTICS_PATHS


async def test_setup_and_unload(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Load the year's statistics, then unload the entry."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert mock_config_entry.runtime_data.data == {
        key: {key: []} for key in STATISTICS_PATHS
    }

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_rejected_credentials(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Start reauthentication when the portal sends back to the login page."""
    mock_portal(status=302, headers={"Location": "/Usager/Profil/Connexion"})
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_setup_portal_unreachable(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Retry later when the portal cannot be reached."""
    mock_portal(exc=aiohttp.ClientConnectionError())
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
