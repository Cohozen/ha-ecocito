"""Tests for the Ecocito setup, coordinator, sensors and statistics."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import patch

import aiohttp
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.ha_ecocito.const import DOMAIN
from custom_components.ha_ecocito.invoice import Invoice

from .conftest import MockPortal
from .const import (
    INVOICE_ID,
    INVOICE_NUMBER,
    INVOICES_URL,
    LAST_EVENTS,
    PORTAL_COUNTS,
    PORTAL_INVOICES,
    STATISTICS_PATHS,
)

SERIES_ALL = ("collections", -1)
REJECTED = {"status": 302, "headers": {"Location": "/Usager/Profil/Connexion"}}
CENTRE_INVOICES = {(1, 2023): [Invoice(Decimal("15.30"), "2023 - Année")]}


def _requested_years(aioclient_mock: AiohttpClientMocker) -> set[int]:
    return {
        int(url.query["dateDebut"][:4])
        for method, url, _, _ in aioclient_mock.mock_calls
        if url.path in STATISTICS_PATHS
    }


def _requested_invoices(aioclient_mock: AiohttpClientMocker) -> set[tuple[int, int]]:
    """Return the invoice types and years asked."""
    return {
        (int(data["typeFacture"]), int(data["annee"]))
        for _, url, data, _ in aioclient_mock.mock_calls
        if str(url) == INVOICES_URL
    }


async def _yearly_costs(
    hass: HomeAssistant, entry: MockConfigEntry, kind: str
) -> list[tuple[int, float, float]]:
    """Return the year, state and sum of the invoice statistics."""
    await async_wait_recording_done(hass)
    statistic_id = f"{DOMAIN}:{entry.entry_id.lower()}_invoices_{kind}"
    stats = await hass.async_add_executor_job(
        statistics_during_period,
        hass,
        datetime(2000, 1, 1, tzinfo=UTC),
        None,
        {statistic_id},
        "hour",
        None,
        {"state", "sum"},
    )
    return [
        (datetime.fromtimestamp(row["start"], UTC).year, row["state"], row["sum"])
        for row in stats.get(statistic_id, [])
    ]


def _sensor_states(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, str]:
    """Return the sensor states by unique id, without the entry id prefix."""
    registry = er.async_get(hass)
    return {
        entity.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            entity.entity_id
        ).state
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
    }


async def test_setup_reads_history_to_first_empty_year(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Read past years until one has no event at all."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert _requested_years(aioclient_mock) == {2024, 2025, 2026}


async def test_sensors_count_this_year(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Add a sensor per series with activity, counting from 1 January."""
    mock_config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    assert _sensor_states(hass, mock_config_entry) == {
        "collections_all": "10",
        "collections_28": "5",
        "collections_29": "5",
        "drop_off_points_all": "0",
        "drop_off_points_29": "0",
        "recycling_centres_all": "1",
        "last_collections": "2026-06-12T03:42:10+00:00",
        "last_drop_off_points": "unknown",
        "last_recycling_centres": "2026-02-07T09:15:00+00:00",
        "last_invoice_collections": "1234.56",
    }
    state = hass.states.get(
        "sensor.ecocito_mytown_ordures_menageres_collections_this_year"
    )
    assert state is not None
    assert state.state == "5"


async def test_sensors_without_activity(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Keep the totals for an account without any event, so it still refreshes."""
    mock_config_entry.add_to_hass(hass)

    with (
        patch.dict(PORTAL_COUNTS, clear=True),
        patch.dict(LAST_EVENTS, clear=True),
        patch.dict(PORTAL_INVOICES, clear=True),
    ):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    assert _sensor_states(hass, mock_config_entry) == {
        "collections_all": "0",
        "drop_off_points_all": "0",
        "recycling_centres_all": "0",
        "last_collections": "unknown",
        "last_drop_off_points": "unknown",
        "last_recycling_centres": "unknown",
        "last_invoice_collections": "unknown",
    }


async def test_setup_imports_monthly_history(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Write one row per past month, at its start in Home Assistant's zone."""
    await hass.config.async_set_time_zone("UTC")
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await async_wait_recording_done(hass)

    statistic_id = f"{DOMAIN}:{mock_config_entry.entry_id.lower()}_collections_28"
    stats = await hass.async_add_executor_job(
        statistics_during_period,
        hass,
        datetime(2020, 1, 1, tzinfo=UTC),
        None,
        {statistic_id},
        "hour",
        None,
        {"state", "sum"},
    )

    rows = stats[statistic_id]
    # January 2025 to June 2026, the month in progress.
    assert len(rows) == 18
    assert rows[0]["start"] == datetime(2025, 1, 1, tzinfo=UTC).timestamp()
    assert [row["sum"] for row in rows[-7:]] == [12, 13, 14, 15, 16, 17, 17]
    assert rows[-1]["state"] == 0


async def test_import_continues_an_earlier_sum(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Go on from rows left by an earlier import with a longer history."""
    await hass.config.async_set_time_zone("UTC")
    mock_config_entry.add_to_hass(hass)
    statistic_id = f"{DOMAIN}:{mock_config_entry.entry_id.lower()}_collections_28"
    async_add_external_statistics(
        hass,
        StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            name=None,
            source=DOMAIN,
            statistic_id=statistic_id,
            unit_class=None,
            unit_of_measurement=None,
        ),
        [StatisticData(start=datetime(2023, 6, 1, tzinfo=UTC), state=40, sum=40)],
    )
    await async_wait_recording_done(hass)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await async_wait_recording_done(hass)

    stats = await hass.async_add_executor_job(
        statistics_during_period,
        hass,
        datetime(2025, 1, 1, tzinfo=UTC),
        None,
        {statistic_id},
        "hour",
        None,
        {"sum"},
    )
    assert stats[statistic_id][0]["sum"] == 41


async def test_import_before_new_year_in_home_assistant(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Skip events and invoices of a period not started locally."""
    await hass.config.async_set_time_zone("Pacific/Honolulu")
    freezer.move_to("2026-01-01T08:00:00+00:00")
    mock_config_entry.add_to_hass(hass)

    january_only = {("collections", 2026, -1): [1] + [0] * 11}
    new_invoice = {(1, 2026): [Invoice(Decimal("15.30"), "2026 - Année")]}
    with (
        patch.dict(PORTAL_COUNTS, january_only, clear=True),
        patch.dict(PORTAL_INVOICES, new_invoice, clear=True),
    ):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    assert mock_config_entry.state is ConfigEntryState.LOADED


async def test_refresh_reads_the_current_year(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Read only this year after setup, and last year too in January."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    coordinator = mock_config_entry.runtime_data

    mock_portal()
    await coordinator.async_refresh()
    assert _requested_years(aioclient_mock) == {2026}

    mock_portal()
    freezer.move_to("2027-01-10T10:00:00+00:00")
    await coordinator.async_refresh()
    assert _requested_years(aioclient_mock) == {2026, 2027}
    assert coordinator.data.current_year_total(SERIES_ALL) == 0


async def test_refresh_clears_materials_of_an_empty_kind(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Set the materials to zero when the portal corrects the kind to zero."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    coordinator = mock_config_entry.runtime_data

    corrected = {
        key: months
        for key, months in PORTAL_COUNTS.items()
        if key[:2] != ("collections", 2026)
    }
    with patch.dict(PORTAL_COUNTS, corrected, clear=True):
        await coordinator.async_refresh()

    assert coordinator.data.current_year_total(("collections", 28)) == 0
    assert coordinator.data.current_year_total(SERIES_ALL) == 0


async def test_last_event_searched_from_last_active_year(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Keep finding the last visit after years without any."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    mock_portal()
    freezer.move_to("2028-03-10T10:00:00+00:00")
    await mock_config_entry.runtime_data.async_refresh()

    grid_calls = [
        url
        for _, url, _, _ in aioclient_mock.mock_calls
        if url.path == "/Usager/Apport/GetApport"
    ]
    assert grid_calls[0].query["dateDebut"] == "2026-01-01T00:00:00.000Z"
    assert grid_calls[0].query["dateFin"] == "2028-12-31T23:59:59.000Z"


async def test_last_event_searched_from_previous_year_at_least(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Search last year too, where a late December event may appear."""
    mock_config_entry.add_to_hass(hass)

    with patch.dict(PORTAL_COUNTS, clear=True):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    grid_calls = [
        url
        for _, url, _, _ in aioclient_mock.mock_calls
        if url.path == "/Usager/Apport/GetApport"
    ]
    assert grid_calls[0].query["dateDebut"] == "2025-01-01T00:00:00.000Z"


async def test_setup_and_unload(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Unload the entry and its sensors."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_rejected_credentials(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Start reauthentication when the portal sends back to the login page."""
    mock_portal(**REJECTED)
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


async def test_last_invoice_sensor(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Show the latest invoice, here of last year, and its period only."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    state = hass.states.get("sensor.ecocito_mytown_last_invoice")
    assert state is not None
    assert state.state == "1234.56"
    assert state.attributes["period"] == "2025 - 2nd semestre"
    assert state.attributes["device_class"] == "monetary"
    assert state.attributes["unit_of_measurement"] == "EUR"
    assert INVOICE_NUMBER not in str(state.as_dict())
    assert INVOICE_ID not in str(state.as_dict())


async def test_invoice_history_stops_before_any_activity(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Read every year with events, then go on to the first without invoices."""
    mock_config_entry.add_to_hass(hass)
    active_from_2024 = {("collections", 2024, -1): [1] * 12}
    with patch.dict(PORTAL_COUNTS, active_from_2024):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    # Events go back to 2023, where only the recycling centres have some.
    assert _requested_invoices(aioclient_mock) == {
        (invoice_type, year) for invoice_type in (1, 2) for year in range(2022, 2027)
    }


async def test_invoices_billed_the_year_after(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Find past invoices when neither this year nor the last is billed yet."""
    freezer.move_to("2027-01-02T10:00:00+00:00")
    mock_config_entry.add_to_hass(hass)

    with patch.dict(PORTAL_COUNTS, clear=True):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    states = _sensor_states(hass, mock_config_entry)
    assert states["last_invoice_collections"] == "1234.56"


async def test_invoice_statistics(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Write one row per billed year, and none for a kind never billed."""
    await hass.config.async_set_time_zone("UTC")
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    assert await _yearly_costs(hass, mock_config_entry, "collections") == [
        (2024, 70.1, 70.1),
        (2025, 1314.61, 1384.71),
        (2026, 0, 1384.71),
    ]
    assert await _yearly_costs(hass, mock_config_entry, "recycling_centres") == []


async def test_refresh_reads_invoices_of_two_years(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Update last year's cost with an invoice issued this year."""
    await hass.config.async_set_time_zone("UTC")
    mock_config_entry.add_to_hass(hass)
    late = PORTAL_INVOICES[2, 2025]
    with patch.dict(PORTAL_INVOICES, {(2, 2025): late[1:]}):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    states = _sensor_states(hass, mock_config_entry)
    assert states["last_invoice_collections"] == "80.05"

    mock_portal()
    await mock_config_entry.runtime_data.async_refresh()

    assert _requested_invoices(aioclient_mock) == {
        (1, 2025),
        (1, 2026),
        (2, 2025),
        (2, 2026),
    }
    states = _sensor_states(hass, mock_config_entry)
    assert states["last_invoice_collections"] == "1234.56"
    costs = await _yearly_costs(hass, mock_config_entry, "collections")
    assert costs[1:] == [(2025, 1314.61, 1384.71), (2026, 0, 1384.71)]


async def test_recycling_centre_invoices(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Add the recycling centre sensor and statistics once there is an invoice."""
    await hass.config.async_set_time_zone("UTC")
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert "last_invoice_recycling_centres" not in _sensor_states(
        hass, mock_config_entry
    )

    with patch.dict(
        PORTAL_INVOICES, {(1, 2026): [Invoice(Decimal("15.30"), "2026 - Année")]}
    ):
        await mock_config_entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    states = _sensor_states(hass, mock_config_entry)
    assert states["last_invoice_recycling_centres"] == "15.30"
    costs = await _yearly_costs(hass, mock_config_entry, "recycling_centres")
    assert costs[-1] == (2026, 15.3, 15.3)


async def test_cancelled_invoice_clears_its_cost(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Set the cost back to zero when the portal withdraws the only invoice."""
    await hass.config.async_set_time_zone("UTC")
    mock_config_entry.add_to_hass(hass)
    with patch.dict(
        PORTAL_INVOICES, {(1, 2026): [Invoice(Decimal("15.30"), "2026 - Année")]}
    ):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    costs = await _yearly_costs(hass, mock_config_entry, "recycling_centres")
    assert costs[-1] == (2026, 15.3, 15.3)

    await mock_config_entry.runtime_data.async_refresh()

    costs = await _yearly_costs(hass, mock_config_entry, "recycling_centres")
    assert costs[-1] == (2026, 0, 0)


async def test_recycling_centre_invoice_after_a_gap(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Find an old invoice behind years without any, while there are events."""
    mock_config_entry.add_to_hass(hass)
    active_from_2024 = {("collections", 2024, -1): [1] * 12}
    with (
        patch.dict(PORTAL_COUNTS, active_from_2024),
        patch.dict(PORTAL_INVOICES, CENTRE_INVOICES),
    ):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    states = _sensor_states(hass, mock_config_entry)
    assert states["last_invoice_recycling_centres"] == "15.30"


@pytest.mark.parametrize(
    "response",
    [
        {"status": 404},
        {"exc": aiohttp.ClientConnectionError()},
        {"text": "<html></html>", "headers": {"Content-Type": "text/html"}},
        # Only the invoices are refused: the session is valid.
        REJECTED,
    ],
)
async def test_unreadable_invoices_keep_the_other_sensors(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    mock_portal: MockPortal,
    mock_config_entry: MockConfigEntry,
    response: dict[str, object],
) -> None:
    """Lose only the invoice sensors, say it once, and recover."""
    mock_portal(invoices=response)
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    coordinator = mock_config_entry.runtime_data
    await coordinator.async_refresh()

    states = _sensor_states(hass, mock_config_entry)
    assert states.pop("last_invoice_collections") == "unavailable"
    assert states["collections_all"] == "10"
    assert "unavailable" not in states.values()
    assert caplog.text.count("Cannot read the collections invoices") == 1
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN) == []

    mock_portal()
    await coordinator.async_refresh()

    states = _sensor_states(hass, mock_config_entry)
    assert states["last_invoice_collections"] == "1234.56"
    assert min(coordinator.data.invoices["collections"]) == 2024
    assert "The collections invoices can be read again" in caplog.text


async def test_expired_password_after_setup(
    hass: HomeAssistant, mock_portal: MockPortal, mock_config_entry: MockConfigEntry
) -> None:
    """Start reauthentication when every page, invoices included, is refused."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    mock_portal(**REJECTED)
    await mock_config_entry.runtime_data.async_refresh()

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
