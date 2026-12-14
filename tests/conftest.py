"""Shared fixtures for the Ecocito tests."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.ha_ecocito.const import DOMAIN

from .const import LOGIN_URL, PORTAL_URL, STATISTICS_PATHS, SUBDOMAIN, USER_INPUT

type MockPortal = Callable[..., None]

JSON_HEADERS = {"Content-Type": "application/json"}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components in every test."""


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a config entry for the fake account."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"Ecocito {SUBDOMAIN}",
        unique_id=f"{SUBDOMAIN}_{USER_INPUT['username']}",
        data=USER_INPUT,
    )


@pytest.fixture
def mock_portal(aioclient_mock: AiohttpClientMocker) -> MockPortal:
    """Return a function that makes the fake portal answer every data request.

    Pass the keyword arguments of AiohttpClientMocker.get to change the answer.
    """

    def answer(**response: object) -> None:
        aioclient_mock.clear_requests()
        aioclient_mock.post(LOGIN_URL, status=302)
        for key, path in STATISTICS_PATHS.items():
            aioclient_mock.get(
                f"{PORTAL_URL}{path}",
                **(response or {"json": {key: []}, "headers": JSON_HEADERS}),
            )

    answer()
    return answer
