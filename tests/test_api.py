"""Tests for the Ecocito portal client."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
from decimal import Decimal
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
    parse_amount,
    parse_events,
    parse_invoices,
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
from custom_components.ha_ecocito.invoice import Invoice

from .conftest import HTML_HEADERS, JSON_HEADERS, MockPortal
from .const import (
    INVOICE_ID,
    INVOICE_NUMBER,
    INVOICES_URL,
    LOGIN_URL,
    MATERIALS,
    MATERIALS_PAGE,
    PORTAL_INVOICES,
    SUBDOMAIN,
    USER_INPUT,
    invoice_page,
)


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


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("12,34€ TTC", "12.34"),
        (" 12,34 € ", "12.34"),
        ("0,10€ TTC", "0.10"),
        ("12,5€", "12.5"),
        ("12€ TTC", "12"),
        ("1234,56€ TTC", "1234.56"),
        ("1 234,56€ TTC", "1234.56"),
        ("1\u00a0234\u00a0567,89\u00a0€\u00a0TTC", "1234567.89"),
        ("1\u202f234,56€ TTC", "1234.56"),
        ("-12,34€ TTC", "-12.34"),
    ],
)
def test_parse_amount(text: str, amount: str) -> None:
    """Read French amounts exactly, with grouped thousands."""
    assert parse_amount(text) == Decimal(amount)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "€",
        "12,34",
        "12.34€",
        "1.234,56€",
        "12,345€",
        "12 34,56€",
        "12,34$",
        "12,34€ HT",
        "1 example street",
    ],
)
def test_parse_amount_rejects_other_formats(text: str) -> None:
    """Fail on anything ambiguous, without repeating the text."""
    with pytest.raises(EcocitoError) as error:
        parse_amount(text)
    assert not text or text not in str(error.value)


def test_parse_invoices() -> None:
    """Read the amount and the period only, in the order of the portal."""
    invoices = PORTAL_INVOICES[2, 2025]
    assert parse_invoices(invoice_page(2, invoices), 2) == invoices


def test_parse_invoices_unescapes_the_period() -> None:
    """Decode the HTML entities of the period."""
    page = invoice_page(2, [Invoice(Decimal("1.00"), " 2025 - Ann&#233;e ")])
    assert parse_invoices(page, 2) == [Invoice(Decimal("1.00"), "2025 - Année")]


def test_parse_invoices_of_an_empty_year() -> None:
    """Return no invoice when the portal says so."""
    assert parse_invoices(invoice_page(1, []), 1) == []


INVOICES_2025 = invoice_page(2, PORTAL_INVOICES[2, 2025])


@pytest.mark.parametrize(
    "page",
    [
        "",
        "<html><body>Maintenance</body></html>",
        invoice_page(1, []),
        INVOICES_2025.replace('id="sous-titre-1"', 'id="montant"', 1),
        INVOICES_2025.replace('id="sous-titre-2"', 'id="periode"', 1),
        INVOICES_2025.replace("2025 - 2nd semestre", " "),
        INVOICES_2025.replace("2025 - 2nd semestre", "&nbsp;"),
        INVOICES_2025.replace("€", "$"),
        INVOICES_2025.replace("</article>", "", 1),
        INVOICES_2025.replace("</article>", ""),
    ],
)
def test_parse_invoices_rejects_other_formats(page: str) -> None:
    """Never take an unreadable page for a year without invoices."""
    with pytest.raises(EcocitoError) as error:
        parse_invoices(page, 2)
    assert INVOICE_NUMBER not in str(error.value)
    assert INVOICE_ID not in str(error.value)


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


async def test_get_invoices(
    client: EcocitoClient, aioclient_mock: AiohttpClientMocker, mock_portal: MockPortal
) -> None:
    """Post the year and the portal type of the kind."""
    assert (
        await client.async_get_invoices("collections", 2025) == PORTAL_INVOICES[2, 2025]
    )
    method, url, data, headers = aioclient_mock.mock_calls[-1]
    assert (method, str(url)) == ("POST", INVOICES_URL)
    assert data == {"annee": "2025", "typeFacture": "2"}
    assert headers == {"X-Requested-With": "XMLHttpRequest"}

    assert await client.async_get_invoices("recycling_centres", 2025) == []
    assert aioclient_mock.mock_calls[-1][2]["typeFacture"] == "1"


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (
            {"status": 302, "headers": {"Location": "/Usager/Profil/Connexion"}},
            EcocitoAuthError,
        ),
        ({"status": 404}, EcocitoConnectionError),
        ({"json": {}, "headers": JSON_HEADERS}, EcocitoError),
        ({"content": b"\xff", "headers": HTML_HEADERS}, EcocitoError),
    ],
)
async def test_get_invoices_errors(
    client: EcocitoClient,
    mock_portal: MockPortal,
    response: dict[str, object],
    error: type[Exception],
) -> None:
    """Turn every failure into an Ecocito error."""
    mock_portal(invoices=response)

    with pytest.raises(error):
        await client.async_get_invoices("collections", 2025)
