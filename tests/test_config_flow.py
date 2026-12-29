"""Tests for the Ecocito config flow."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import AsyncMock, patch

import aiohttp
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_create_clientsession
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_ecocito.const import CONF_SUBDOMAIN, DOMAIN

from .conftest import HTML_HEADERS, MockPortal
from .const import SUBDOMAIN, USER_INPUT

AUTH_REDIRECT = {"status": 302, "headers": {"Location": "/Usager/Profil/Connexion"}}
FAILED_LOGINS = [
    (AUTH_REDIRECT, "invalid_auth"),
    ({"exc": aiohttp.ClientConnectionError()}, "cannot_connect"),
    ({"text": "<html></html>", "headers": HTML_HEADERS}, "unknown"),
]


@pytest.fixture(autouse=True)
def mock_setup_entry() -> Iterator[AsyncMock]:
    """Keep the flow tests from setting up the created entry."""
    with patch(
        "custom_components.ha_ecocito.async_setup_entry", return_value=True
    ) as mock_setup:
        yield mock_setup


async def test_user_flow(hass: HomeAssistant, mock_portal: MockPortal) -> None:
    """Create an entry for the portal given as a URL."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {**USER_INPUT, CONF_SUBDOMAIN: f"https://{SUBDOMAIN}.ecocito.com/Usager"},
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"Ecocito {SUBDOMAIN}"
    assert result["data"] == USER_INPUT
    assert result["result"].unique_id == f"{SUBDOMAIN}_{USER_INPUT['username']}"


@pytest.mark.parametrize(("response", "error"), FAILED_LOGINS)
async def test_user_flow_errors(
    hass: HomeAssistant,
    mock_portal: MockPortal,
    response: dict[str, object],
    error: str,
) -> None:
    """Show the error, then create the entry once the portal answers."""
    mock_portal(**response)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_portal()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize("response", [{}, *(login[0] for login in FAILED_LOGINS)])
async def test_login_session_is_detached(
    hass: HomeAssistant, mock_portal: MockPortal, response: dict[str, object]
) -> None:
    """Detach the session after the login: Home Assistant forbids closing it."""
    mock_portal(**response)
    sessions: list[aiohttp.ClientSession] = []

    def create_session(*args: object, **kwargs: object) -> aiohttp.ClientSession:
        assert kwargs == {"auto_cleanup": False}
        sessions.append(async_create_clientsession(*args, **kwargs))
        return sessions[-1]

    with (
        patch(
            "custom_components.ha_ecocito.config_flow.async_create_clientsession",
            side_effect=create_session,
        ),
        patch.object(aiohttp.ClientSession, "close") as mock_close,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    mock_close.assert_not_called()
    assert [session.closed for session in sessions] == [True]


async def test_user_flow_invalid_subdomain(
    hass: HomeAssistant, mock_portal: MockPortal
) -> None:
    """Refuse a portal outside ecocito.com without contacting it."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, CONF_SUBDOMAIN: "https://evil.example.com"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_SUBDOMAIN: "invalid_subdomain"}


async def test_user_flow_already_configured(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Abort when the account is already set up, whatever the e-mail case."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, "username": "User@Example.com"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_flow(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Store the new password after a failed attempt."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    mock_portal(**AUTH_REDIRECT)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    mock_portal()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new-secret"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data == {**USER_INPUT, CONF_PASSWORD: "new-secret"}
