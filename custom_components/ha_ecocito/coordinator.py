"""Data update coordinator for the Ecocito integration."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import EcocitoClient
from .const import DOMAIN, UPDATE_INTERVAL
from .exceptions import EcocitoAuthError, EcocitoError

_LOGGER = logging.getLogger(__name__)

type EcocitoConfigEntry = ConfigEntry[EcocitoCoordinator]


class EcocitoCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch the Ecocito account data for all entities."""

    config_entry: EcocitoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: EcocitoConfigEntry,
        client: EcocitoClient,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            await self.client.async_login()
            return await self.client.async_get_statistics(dt_util.now().year)
        except EcocitoAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except EcocitoError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err
