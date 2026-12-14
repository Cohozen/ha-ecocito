"""Config flow for the Ecocito integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .api import EcocitoClient, normalize_subdomain
from .const import CONF_SUBDOMAIN, DOMAIN
from .exceptions import EcocitoAuthError, EcocitoConnectionError, EcocitoError

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
)
STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SUBDOMAIN): str,
        vol.Required(CONF_USERNAME): TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")
        ),
        vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
    }
)
STEP_REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR})


class EcocitoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Ecocito."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the portal and the account credentials."""
        errors: dict[str, str] = {}
        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            try:
                subdomain = normalize_subdomain(user_input[CONF_SUBDOMAIN])
            except ValueError:
                errors[CONF_SUBDOMAIN] = "invalid_subdomain"
            else:
                await self.async_set_unique_id(f"{subdomain}_{username.lower()}")
                self._abort_if_unique_id_configured()
                error = await self._async_validate_login(
                    subdomain, username, user_input[CONF_PASSWORD]
                )
                if error is None:
                    return self.async_create_entry(
                        title=f"Ecocito {subdomain}",
                        data={
                            CONF_SUBDOMAIN: subdomain,
                            CONF_USERNAME: username,
                            CONF_PASSWORD: user_input[CONF_PASSWORD],
                        },
                    )
                errors["base"] = error

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_SCHEMA, user_input
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication after the portal rejected the credentials."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new password of the same account."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await self._async_validate_login(
                entry.data[CONF_SUBDOMAIN],
                entry.data[CONF_USERNAME],
                user_input[CONF_PASSWORD],
            )
            if error is None:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
            errors["base"] = error

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=STEP_REAUTH_SCHEMA,
            description_placeholders={
                CONF_USERNAME: entry.data[CONF_USERNAME],
                CONF_SUBDOMAIN: entry.data[CONF_SUBDOMAIN],
            },
            errors=errors,
        )

    async def _async_validate_login(
        self, subdomain: str, username: str, password: str
    ) -> str | None:
        """Log in and read one year of data; return the error key on failure."""
        session = async_create_clientsession(self.hass)
        client = EcocitoClient(session, subdomain, username, password)
        try:
            await client.async_login()
            await client.async_get_statistics(dt_util.now().year)
        except EcocitoAuthError:
            return "invalid_auth"
        except EcocitoConnectionError:
            return "cannot_connect"
        except EcocitoError:
            _LOGGER.exception("Unexpected answer from the Ecocito portal")
            return "unknown"
        finally:
            await session.close()
        return None
