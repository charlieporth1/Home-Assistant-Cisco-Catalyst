"""Config flow for Cisco Catalyst integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

from .client import CiscoAuthError, CiscoConnectionError, create_client
from .const import (
    CONF_AUTO_SAVE_CONFIG,
    CONF_ENABLE_SECRET,
    CONF_HOST,
    CONF_INCLUDE_PORT_SENSORS,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_PROTOCOL,
    CONF_SCAN_INTERVAL,
    CONF_SNMP_COMMUNITY_READ,
    CONF_SNMP_COMMUNITY_WRITE,
    CONF_USERNAME,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SNMP_COMMUNITY_READ,
    DEFAULT_SNMP_COMMUNITY_WRITE,
    DEFAULT_SNMP_PORT,
    DEFAULT_SSH_PORT,
    DEFAULT_TELNET_PORT,
    DOMAIN,
    PROTOCOL_SNMP,
    PROTOCOL_SSH,
    PROTOCOL_TELNET,
)

_LOGGER = logging.getLogger(__name__)


class CiscoCatalystConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Cisco Catalyst switches (supports multiple switches)."""

    VERSION = 1

    def __init__(self) -> None:
        self._base_data: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 1: Choose protocol and switch host."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._base_data = {
                CONF_HOST: user_input[CONF_HOST].strip(),
                CONF_PROTOCOL: user_input[CONF_PROTOCOL],
                CONF_NAME: user_input.get(CONF_NAME, "").strip(),
            }
            if user_input[CONF_PROTOCOL] == PROTOCOL_SNMP:
                return await self.async_step_snmp()
            return await self.async_step_cli()

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Optional(CONF_NAME, default=""): str,
                vol.Required(CONF_PROTOCOL, default=PROTOCOL_SSH): vol.In(
                    {
                        PROTOCOL_SSH: "SSH (Recommended - Full Control)",
                        PROTOCOL_TELNET: "Telnet (Full Control)",
                        PROTOCOL_SNMP: "SNMP v2c (Read/Write)",
                    }
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_cli(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2a: SSH / Telnet credentials."""
        errors: dict[str, str] = {}
        protocol = self._base_data.get(CONF_PROTOCOL, PROTOCOL_SSH)
        default_port = DEFAULT_TELNET_PORT if protocol == PROTOCOL_TELNET else DEFAULT_SSH_PORT

        if user_input is not None:
            full_config = {**self._base_data, **user_input}
            return await self._validate_and_create(full_config, "cli", self._cli_schema(default_port))

        return self.async_show_form(
            step_id="cli",
            data_schema=self._cli_schema(default_port),
            errors=errors,
        )

    async def async_step_snmp(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2b: SNMP v2c community strings."""
        errors: dict[str, str] = {}

        if user_input is not None:
            full_config = {**self._base_data, **user_input}
            return await self._validate_and_create(full_config, "snmp", self._snmp_schema())

        return self.async_show_form(
            step_id="snmp",
            data_schema=self._snmp_schema(),
            errors=errors,
        )

    def _cli_schema(self, default_port: int) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_PORT, default=default_port): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Optional(CONF_ENABLE_SECRET, default=""): str,
                vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
                    vol.Coerce(int), vol.Range(min=10, max=3600)
                ),
                vol.Optional(CONF_INCLUDE_PORT_SENSORS, default=True): bool,
                vol.Optional(CONF_AUTO_SAVE_CONFIG, default=False): bool,
            }
        )

    def _snmp_schema(self) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_PORT, default=DEFAULT_SNMP_PORT): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
                vol.Required(CONF_SNMP_COMMUNITY_READ, default=DEFAULT_SNMP_COMMUNITY_READ): str,
                vol.Optional(CONF_SNMP_COMMUNITY_WRITE, default=DEFAULT_SNMP_COMMUNITY_WRITE): str,
                vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
                    vol.Coerce(int), vol.Range(min=10, max=3600)
                ),
                vol.Optional(CONF_INCLUDE_PORT_SENSORS, default=True): bool,
            }
        )

    async def _validate_and_create(
        self,
        config: dict[str, Any],
        step_id: str,
        schema: vol.Schema,
    ) -> FlowResult:
        """Test switch connectivity and create config entry."""
        errors: dict[str, str] = {}
        client = create_client(config)
        try:
            info = await client.test_connection()
        except CiscoAuthError:
            errors["base"] = "invalid_auth"
        except CiscoConnectionError:
            errors["base"] = "cannot_connect"
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error testing Cisco Catalyst connection")
            errors["base"] = "unknown"
        finally:
            await client.close()

        if errors:
            return self.async_show_form(step_id=step_id, data_schema=schema, errors=errors)

        unique_id = (info.serial_number or config[CONF_HOST]).lower()
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()

        title = config.get(CONF_NAME) or info.hostname or config[CONF_HOST]
        config[CONF_NAME] = title

        return self.async_create_entry(title=title, data=config)

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> CiscoCatalystOptionsFlow:
        """Return the options flow handler."""
        return CiscoCatalystOptionsFlow(config_entry)


class CiscoCatalystOptionsFlow(config_entries.OptionsFlow):
    """Handle options for an existing Cisco Catalyst switch."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage switch options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current = {**self._config_entry.data, **self._config_entry.options}
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): vol.All(vol.Coerce(int), vol.Range(min=10, max=3600)),
                vol.Optional(
                    CONF_INCLUDE_PORT_SENSORS,
                    default=current.get(CONF_INCLUDE_PORT_SENSORS, True),
                ): bool,
                vol.Optional(
                    CONF_AUTO_SAVE_CONFIG,
                    default=current.get(CONF_AUTO_SAVE_CONFIG, False),
                ): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
