"""Shared fixtures for the Ecocito tests."""

from __future__ import annotations

from collections.abc import Callable

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)
from yarl import URL

from custom_components.ha_ecocito.api import MONTHS
from custom_components.ha_ecocito.const import DOMAIN

from .const import (
    EVENT_GRID_PATHS,
    LAST_EVENTS,
    LOGIN_URL,
    MATERIALS_PAGE,
    MATERIALS_URL,
    PORTAL_COUNTS,
    PORTAL_URL,
    PRIVATE_ROW_FIELDS,
    STATISTICS_PATHS,
    SUBDOMAIN,
    USER_INPUT,
    VISIT_QUANTITIES,
)

type MockPortal = Callable[..., None]

JSON_HEADERS = {"Content-Type": "application/json"}
HTML_HEADERS = {"Content-Type": "text/html"}


@pytest.fixture(autouse=True)
def auto_setup(
    recorder_mock: object,
    enable_custom_integrations: None,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Run every test with a recorder, the integration and a fixed date."""
    freezer.move_to("2026-06-15T10:00:00+00:00")


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a config entry for the fake account."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"Ecocito {SUBDOMAIN}",
        unique_id=f"{SUBDOMAIN}_{USER_INPUT['username']}",
        data=USER_INPUT,
    )


async def _answer_statistics(
    method: str, url: URL, data: object
) -> AiohttpClientMockResponse:
    kind = STATISTICS_PATHS[url.path]
    year = int(url.query["dateDebut"][:4])
    counts = PORTAL_COUNTS.get((kind, year, int(url.query["idMatiere"])), [0] * 12)
    return AiohttpClientMockResponse(
        method,
        url,
        json=[
            {"Mois": month, "Nombre": count}
            for month, count in zip(MONTHS, counts, strict=True)
        ],
        headers=JSON_HEADERS,
    )


async def _answer_event_grid(
    method: str, url: URL, data: object
) -> AiohttpClientMockResponse:
    last_event = LAST_EVENTS.get(EVENT_GRID_PATHS[url.path])
    rows = []
    if last_event is not None:
        rows = [{"DATE_DONNEE": last_event, **PRIVATE_ROW_FIELDS, **VISIT_QUANTITIES}]
    return AiohttpClientMockResponse(
        method,
        url,
        json={"data": rows, "totalCount": len(rows), "summary": None},
        headers=JSON_HEADERS,
    )


@pytest.fixture
def mock_portal(aioclient_mock: AiohttpClientMocker) -> MockPortal:
    """Return a function that sets how the fake portal answers.

    Without arguments the portal serves PORTAL_COUNTS; otherwise every page
    and statistics request gets the AiohttpClientMocker.get arguments given.
    """

    def answer(**response: object) -> None:
        aioclient_mock.clear_requests()
        aioclient_mock.post(LOGIN_URL, status=302)
        if response:
            aioclient_mock.get(MATERIALS_URL, **response)
            for path in (*STATISTICS_PATHS, *EVENT_GRID_PATHS):
                aioclient_mock.get(f"{PORTAL_URL}{path}", **response)
            return
        aioclient_mock.get(MATERIALS_URL, text=MATERIALS_PAGE, headers=HTML_HEADERS)
        for path in STATISTICS_PATHS:
            aioclient_mock.get(f"{PORTAL_URL}{path}", side_effect=_answer_statistics)
        for path in EVENT_GRID_PATHS:
            aioclient_mock.get(f"{PORTAL_URL}{path}", side_effect=_answer_event_grid)

    answer()
    return answer
