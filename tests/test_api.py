"""Tests for the Ecocito portal client."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
import json

import aiohttp
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.ha_ecocito.api import (
    MONTHS,
    PORTAL_TIMEZONE,
    EcocitoClient,
    normalize_subdomain,
    parse_events,
    parse_last_event,
    parse_materials,
    parse_monthly_counts,
    year_bounds,
)
from custom_components.ha_ecocito.exceptions import (
    EcocitoAuthError,
    EcocitoConnectionError,
    EcocitoError,
)

from .conftest import HTML_HEADERS, JSON_HEADERS, MockPortal
from .const import LOGIN_URL, MATERIALS, MATERIALS_PAGE, SUBDOMAIN, USER_INPUT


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


def test_year_bounds_are_utc_dates() -> None:
    """Send the year in UTC dates, like the portal pages."""
    assert year_bounds(2026) == ("2026-01-01T00:00:00.000Z", "2026-12-31T23:59:59.000Z")


def _months(counts: list[object], names: tuple[str, ...] = MONTHS) -> list[dict]:
    return [
        {"Mois": name, "Nombre": count}
        for name, count in zip(names, counts, strict=False)
    ]


def test_parse_monthly_counts() -> None:
    """Read the twelve months in order."""
    counts = list(range(12))
    assert parse_monthly_counts(_months(counts)) == counts


def test_parse_monthly_counts_skips_previous_december() -> None:
    """Drop the December that a range starting on 31 December adds."""
    data = [{"Mois": "décembre", "Nombre": 4}, *_months(list(range(12)))]
    assert parse_monthly_counts(data) == list(range(12))


@pytest.mark.parametrize(
    "data",
    [
        _months([1] * 11),
        _months([1] * 12, ("january", *MONTHS[1:])),
        [{"Mois": month} for month in MONTHS],
        _months(["many"] * 12),
        {"data": []},
    ],
)
def test_parse_monthly_counts_rejects_other_formats(data: object) -> None:
    """Fail loudly when the portal changes its answer."""
    with pytest.raises(EcocitoError):
        parse_monthly_counts(data)


def test_parse_materials() -> None:
    """Read the material filter without the 'all materials' entry."""
    assert parse_materials(MATERIALS_PAGE) == MATERIALS


def test_parse_materials_without_filter() -> None:
    """Fail loudly when the page has no material filter."""
    with pytest.raises(EcocitoError):
        parse_materials("<html></html>")


def test_parse_last_event_in_portal_time() -> None:
    """Read the date of the first row as a time in France."""
    rows = [{"DATE_DONNEE": "2026-06-12T05:42:10"}]
    assert parse_last_event(rows) == datetime(
        2026, 6, 12, 5, 42, 10, tzinfo=PORTAL_TIMEZONE
    )


def test_parse_last_event_without_rows() -> None:
    """Return None when the account has no event in the range."""
    assert parse_last_event(parse_events({"data": [], "totalCount": 0})) is None


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"rows": []},
        {"data": None, "totalCount": 1},
        {"data": {}},
        {"data": ["2026-06-12T05:42:10"]},
        {"data": [{"DATE": "2026-06-12T05:42:10"}]},
        {"data": [{"DATE_DONNEE": "12/06/2026"}]},
        {"data": [{"DATE_DONNEE": None}]},
    ],
)
def test_parse_last_event_rejects_other_formats(data: object) -> None:
    """Fail loudly when the portal changes its event lists."""
    with pytest.raises(EcocitoError):
        parse_last_event(parse_events(data))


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


async def test_get_materials(client: EcocitoClient, mock_portal: MockPortal) -> None:
    """Read the materials from the collections page."""
    assert await client.async_get_materials() == MATERIALS


async def test_get_monthly_counts(
    client: EcocitoClient, aioclient_mock: AiohttpClientMocker, mock_portal: MockPortal
) -> None:
    """Ask for one year and one material, with the page's extra parameters."""
    counts = await client.async_get_monthly_counts("collections", 2026, 28)
    assert counts == [1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0]
    url = aioclient_mock.mock_calls[-1][1]
    assert url.query["dateDebut"] == "2026-01-01T00:00:00.000Z"
    assert url.query["dateFin"] == "2026-12-31T23:59:59.000Z"
    assert url.query["idMatiere"] == "28"

    await client.async_get_monthly_counts("recycling_centres", 2026)
    url = aioclient_mock.mock_calls[-1][1]
    assert url.query["idMatiere"] == "-1"
    assert url.query["afficherNbPassage"] == "1"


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
        ({"text": "<html></html>", "headers": HTML_HEADERS}, EcocitoError),
        ({"text": "{", "headers": JSON_HEADERS}, EcocitoError),
    ],
)
async def test_get_monthly_counts_errors(
    client: EcocitoClient,
    mock_portal: MockPortal,
    response: dict[str, object],
    error: type[Exception],
) -> None:
    """Turn every failure into an Ecocito error that says what went wrong."""
    mock_portal(**response)

    with pytest.raises(error):
        await client.async_get_monthly_counts("collections", 2026)


async def test_get_materials_rejects_json(
    client: EcocitoClient, mock_portal: MockPortal
) -> None:
    """Expect an HTML page for the materials."""
    mock_portal(json={}, headers=JSON_HEADERS)

    with pytest.raises(EcocitoError):
        await client.async_get_materials()


async def test_get_last_event(
    client: EcocitoClient, aioclient_mock: AiohttpClientMocker, mock_portal: MockPortal
) -> None:
    """Load the newest event between the first and the last year."""
    last_event = await client.async_get_last_event("collections", 2025, 2026)

    assert last_event == datetime(2026, 6, 12, 5, 42, 10, tzinfo=PORTAL_TIMEZONE)
    url = aioclient_mock.mock_calls[-1][1]
    assert url.path == "/Usager/Collecte/GetCollecte"
    assert url.query["dateDebut"] == "2025-01-01T00:00:00.000Z"
    assert url.query["dateFin"] == "2026-12-31T23:59:59.000Z"
    assert url.query["charger"] == "true"
    assert url.query["take"] == "1"
    assert json.loads(url.query["sort"]) == [{"selector": "DATE_DONNEE", "desc": True}]
