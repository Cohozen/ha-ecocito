"""Tests for the Ecocito portal client."""

from __future__ import annotations

from collections.abc import AsyncIterator

import aiohttp
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.ha_ecocito.api import (
    EcocitoClient,
    normalize_subdomain,
    year_bounds,
)
from custom_components.ha_ecocito.exceptions import (
    EcocitoAuthError,
    EcocitoConnectionError,
    EcocitoError,
)

from .conftest import MockPortal
from .const import LOGIN_URL, STATISTICS_PATHS, SUBDOMAIN, USER_INPUT


@pytest.mark.parametrize(
    "value",
    [
        "mytown",
        " MyTown ",
        "mytown.ecocito.com",
        "mytown.ecocito.com/Usager/Collecte",
        "https://mytown.ecocito.com",
        "https://MyTown.ecocito.com/Usager/Profil/Connexion?ReturnUrl=%2F",
    ],
)
def test_normalize_subdomain(value: str) -> None:
    """Accept a bare name, a host name or a portal URL."""
    assert normalize_subdomain(value) == "mytown"


@pytest.mark.parametrize(
    "value",
    [
        "",
        "my town",
        "-mytown",
        "evil.com",
        "https://evil.com",
        "mytown.evil.com",
        "a.mytown.ecocito.com",
        "https://mytown.ecocito.com.evil.com",
        "https://evil.com/mytown.ecocito.com",
        "user@evil.com",
    ],
)
def test_normalize_subdomain_rejects_other_hosts(value: str) -> None:
    """Reject anything that is not a single label under ecocito.com."""
    with pytest.raises(ValueError):
        normalize_subdomain(value)


def test_year_bounds_match_the_portal() -> None:
    """Send the year limits in UTC as the portal pages do."""
    assert year_bounds(2026) == ("2025-12-31T23:00:00.000Z", "2026-12-31T22:59:59.000Z")


@pytest.fixture
async def client(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> AsyncIterator[EcocitoClient]:
    """Return a client on the mocked portal."""
    session = aioclient_mock.create_session(hass.loop)
    yield EcocitoClient(
        session, SUBDOMAIN, USER_INPUT["username"], USER_INPUT["password"]
    )
    await session.close()


async def test_login_posts_the_form(
    client: EcocitoClient, aioclient_mock: AiohttpClientMocker, mock_portal: MockPortal
) -> None:
    """Send the credentials to the login form."""
    await client.async_login()

    method, url, data, _ = aioclient_mock.mock_calls[0]
    assert (method, str(url)) == ("POST", LOGIN_URL)
    assert data["Identifiant"] == USER_INPUT["username"]
    assert data["MotDePasse"] == USER_INPUT["password"]


async def test_get_statistics(
    client: EcocitoClient, aioclient_mock: AiohttpClientMocker, mock_portal: MockPortal
) -> None:
    """Read every statistics endpoint for the whole year and every material."""
    data = await client.async_get_statistics(2026)

    assert data == {key: {key: []} for key in STATISTICS_PATHS}
    for _, url, _, _ in aioclient_mock.mock_calls:
        assert url.query["dateDebut"] == "2025-12-31T23:00:00.000Z"
        assert url.query["dateFin"] == "2026-12-31T22:59:59.000Z"
        assert url.query["idMatiere"] == "-1"
    recycling_url = aioclient_mock.mock_calls[2][1]
    assert recycling_url.query["afficherNbPassage"] == "1"


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (
            {
                "status": 302,
                "headers": {"Location": "/Usager/Profil/Connexion?ReturnUrl=%2F"},
            },
            EcocitoAuthError,
        ),
        (
            {"status": 302, "headers": {"Location": "/Maintenance"}},
            EcocitoConnectionError,
        ),
        ({"status": 500}, EcocitoConnectionError),
        ({"exc": aiohttp.ClientConnectionError()}, EcocitoConnectionError),
        ({"exc": TimeoutError()}, EcocitoConnectionError),
        (
            {"text": "<html></html>", "headers": {"Content-Type": "text/html"}},
            EcocitoError,
        ),
        (
            {"text": "{", "headers": {"Content-Type": "application/json"}},
            EcocitoError,
        ),
    ],
)
async def test_get_statistics_errors(
    client: EcocitoClient,
    mock_portal: MockPortal,
    response: dict[str, object],
    error: type[Exception],
) -> None:
    """Turn every failure into an Ecocito error that says what went wrong."""
    mock_portal(**response)

    with pytest.raises(error):
        await client.async_get_statistics(2026)
