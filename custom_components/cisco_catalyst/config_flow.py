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

PROTOCOL_CHOICES = {
    PROTOCOL_SSH: "SSH (Recommended - Full Control)",
    PROTOCOL_TELNET: "Telnet (Full Control)",
    PROTOCOL_SNMP: "SNMP v2c (Read/Write)",
}


def _build_cli_schema(defaults: dict[str, Any], default_port: int) -> vol.Schema:
    """Build SSH/Telnet credentials schema with optional pre-filled defaults."""
    return vol.Schema(
        {
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, default_port)): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=65535)
            ),
            vol.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")): str,
            vol.Required(CONF_PASSWORD, default=defaults.get(CONF_PASSWORD, "")): str,
            vol.Optional(
                CONF_ENABLE_SECRET, default=defaults.get(CONF_ENABLE_SECRET, "")
            ): str,
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): vol.All(vol.Coerce(int), vol.Range(min=10, max=3600)),
            vol.Optional(
                CONF_INCLUDE_PORT_SENSORS,
                default=defaults.get(CONF_INCLUDE_PORT_SENSORS, True),
            ): bool,
            vol.Optional(
                CONF_AUTO_SAVE_CONFIG,
                default=defaults.get(CONF_AUTO_SAVE_CONFIG, False),
            ): bool,
        }
    )


def _build_snmp_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Build SNMP v2c credentials schema with optional pre-filled defaults."""
    return vol.Schema(
        {
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_SNMP_PORT)): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=65535)
            ),
            vol.Required(
                CONF_SNMP_COMMUNITY_READ,
                default=defaults.get(CONF_SNMP_COMMUNITY_READ, DEFAULT_SNMP_COMMUNITY_READ),
            ): str,
            vol.Optional(
                CONF_SNMP_COMMUNITY_WRITE,
                default=defaults.get(CONF_SNMP_COMMUNITY_WRITE, DEFAULT_SNMP_COMMUNITY_WRITE),
            ): str,
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): vol.All(vol.Coerce(int), vol.Range(min=10, max=3600)),
            vol.Optional(
                CONF_INCLUDE_PORT_SENSORS,
                default=defaults.get(CONF_INCLUDE_PORT_SENSORS, True),
            ): bool,
        }
    )


async def _async_test_switch_config(config: dict[str, Any]) -> tuple[Any | None, dict[str, str]]:
    """Validate switch connectivity and credentials."""
    errors: dict[str, str] = {}
    info = None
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
    return info, errors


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
                vol.Required(CONF_PROTOCOL, default=PROTOCOL_SSH): vol.In(PROTOCOL_CHOICES),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_cli(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2a: SSH / Telnet credentials."""
        protocol = self._base_data.get(CONF_PROTOCOL, PROTOCOL_SSH)
        default_port = DEFAULT_TELNET_PORT if protocol == PROTOCOL_TELNET else DEFAULT_SSH_PORT

        if user_input is not None:
            full_config = {**self._base_data, **user_input}
            return await self._validate_and_create(
                full_config, "cli", _build_cli_schema(user_input, default_port)
            )

        return self.async_show_form(
            step_id="cli",
            data_schema=_build_cli_schema({}, default_port),
            errors={},
        )

    async def async_step_snmp(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2b: SNMP v2c community strings."""
        if user_input is not None:
            full_config = {**self._base_data, **user_input}
            return await self._validate_and_create(
                full_config, "snmp", _build_snmp_schema(user_input)
            )

        return self.async_show_form(
            step_id="snmp",
            data_schema=_build_snmp_schema({}),
            errors={},
        )

    async def _validate_and_create(
        self,
        config: dict[str, Any],
        step_id: str,
        schema: vol.Schema,
    ) -> FlowResult:
        """Test switch connectivity and create config entry."""
        info, errors = await _async_test_switch_config(config)
        if errors:
            return self.async_show_form(step_id=step_id, data_schema=schema, errors=errors)

        unique_id = (info.serial_number or config[CONF_HOST]).lower()
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()

        title = config.get(CONF_NAME) or info.hostname or config[CONF_HOST]
        config[CONF_NAME] = title

        return self.async_create_entry(title=title, data=config)

    # ---- Reconfigure Flow (Edit host, protocol, and credentials) ----

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 1 of Reconfigure: Edit switch host, name, or protocol."""
        entry = self._get_reconfigure_entry()
        current = {**entry.data, **entry.options}

        if user_input is not None:
            self._base_data = {
                CONF_HOST: user_input[CONF_HOST].strip(),
                CONF_PROTOCOL: user_input[CONF_PROTOCOL],
                CONF_NAME: user_input.get(CONF_NAME, "").strip(),
            }
            if user_input[CONF_PROTOCOL] == PROTOCOL_SNMP:
                return await self.async_step_reconfigure_snmp()
            return await self.async_step_reconfigure_cli()

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=current.get(CONF_HOST, "")): str,
                vol.Optional(CONF_NAME, default=current.get(CONF_NAME, entry.title)): str,
                vol.Required(
                    CONF_PROTOCOL, default=current.get(CONF_PROTOCOL, PROTOCOL_SSH)
                ): vol.In(PROTOCOL_CHOICES),
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors={})

    async def async_step_reconfigure_cli(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2a of Reconfigure: Edit SSH/Telnet credentials."""
        entry = self._get_reconfigure_entry()
        current = {**entry.data, **entry.options}
        protocol = self._base_data.get(CONF_PROTOCOL, PROTOCOL_SSH)
        default_port = DEFAULT_TELNET_PORT if protocol == PROTOCOL_TELNET else DEFAULT_SSH_PORT

        # If switching protocol from SNMP/different CLI, reset default port unless same protocol
        defaults = dict(current)
        if current.get(CONF_PROTOCOL) != protocol:
            defaults[CONF_PORT] = default_port

        if user_input is not None:
            updated = {**current, **self._base_data, **user_input}
            info, errors = await _async_test_switch_config(updated)
            if errors:
                return self.async_show_form(
                    step_id="reconfigure_cli",
                    data_schema=_build_cli_schema(user_input, default_port),
                    errors=errors,
                )
            title = updated.get(CONF_NAME) or (info.hostname if info else updated[CONF_HOST])
            updated[CONF_NAME] = title
            return self.async_update_reload_and_abort(
                entry,
                title=title,
                data_updates=updated,
            )

        return self.async_show_form(
            step_id="reconfigure_cli",
            data_schema=_build_cli_schema(defaults, default_port),
            errors={},
        )

    async def async_step_reconfigure_snmp(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2b of Reconfigure: Edit SNMP v2c community strings."""
        entry = self._get_reconfigure_entry()
        current = {**entry.data, **entry.options}
        defaults = dict(current)
        if current.get(CONF_PROTOCOL) != PROTOCOL_SNMP:
            defaults[CONF_PORT] = DEFAULT_SNMP_PORT

        if user_input is not None:
            updated = {**current, **self._base_data, **user_input}
            info, errors = await _async_test_switch_config(updated)
            if errors:
                return self.async_show_form(
                    step_id="reconfigure_snmp",
                    data_schema=_build_snmp_schema(user_input),
                    errors=errors,
                )
            title = updated.get(CONF_NAME) or (info.hostname if info else updated[CONF_HOST])
            updated[CONF_NAME] = title
            return self.async_update_reload_and_abort(
                entry,
                title=title,
                data_updates=updated,
            )

        return self.async_show_form(
            step_id="reconfigure_snmp",
            data_schema=_build_snmp_schema(defaults),
            errors={},
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> CiscoCatalystOptionsFlow:
        """Return the options flow handler."""
        return CiscoCatalystOptionsFlow()


class CiscoCatalystOptionsFlow(config_entries.OptionsFlow):
    """Handle options & credential editing for an existing Cisco Catalyst switch."""

    def __init__(self) -> None:
        self._base_data: dict[str, Any] = {}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 1: Edit switch host, name, protocol, and proceed to credentials/options."""
        current = {**self.config_entry.data, **self.config_entry.options}

        if user_input is not None:
            self._base_data = {
                CONF_HOST: user_input[CONF_HOST].strip(),
                CONF_NAME: user_input.get(CONF_NAME, "").strip(),
                CONF_PROTOCOL: user_input[CONF_PROTOCOL],
            }
            if user_input[CONF_PROTOCOL] == PROTOCOL_SNMP:
                return await self.async_step_credentials_snmp()
            return await self.async_step_credentials_cli()

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=current.get(CONF_HOST, "")): str,
                vol.Optional(
                    CONF_NAME, default=current.get(CONF_NAME, self.config_entry.title)
                ): str,
                vol.Required(
                    CONF_PROTOCOL, default=current.get(CONF_PROTOCOL, PROTOCOL_SSH)
                ): vol.In(PROTOCOL_CHOICES),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors={})

    async def async_step_credentials_cli(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2a: Edit SSH/Telnet credentials and polling options."""
        current = {**self.config_entry.data, **self.config_entry.options}
        protocol = self._base_data.get(CONF_PROTOCOL, PROTOCOL_SSH)
        default_port = DEFAULT_TELNET_PORT if protocol == PROTOCOL_TELNET else DEFAULT_SSH_PORT
        defaults = dict(current)
        if current.get(CONF_PROTOCOL) != protocol:
            defaults[CONF_PORT] = default_port

        if user_input is not None:
            updated_data = {**self.config_entry.data, **self._base_data, **user_input}
            info, errors = await _async_test_switch_config(updated_data)
            if errors:
                return self.async_show_form(
                    step_id="credentials_cli",
                    data_schema=_build_cli_schema(user_input, default_port),
                    errors=errors,
                )

            title = updated_data.get(CONF_NAME) or (
                info.hostname if info else updated_data[CONF_HOST]
            )
            updated_data[CONF_NAME] = title
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                title=title,
                data=updated_data,
            )
            return self.async_create_entry(
                title="",
                data={
                    CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                    CONF_INCLUDE_PORT_SENSORS: user_input[CONF_INCLUDE_PORT_SENSORS],
                    CONF_AUTO_SAVE_CONFIG: user_input[CONF_AUTO_SAVE_CONFIG],
                },
            )

        return self.async_show_form(
            step_id="credentials_cli",
            data_schema=_build_cli_schema(defaults, default_port),
            errors={},
        )

    async def async_step_credentials_snmp(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2b: Edit SNMP v2c credentials and polling options."""
        current = {**self.config_entry.data, **self.config_entry.options}
        defaults = dict(current)
        if current.get(CONF_PROTOCOL) != PROTOCOL_SNMP:
            defaults[CONF_PORT] = DEFAULT_SNMP_PORT

        if user_input is not None:
            updated_data = {**self.config_entry.data, **self._base_data, **user_input}
            info, errors = await _async_test_switch_config(updated_data)
            if errors:
                return self.async_show_form(
                    step_id="credentials_snmp",
                    data_schema=_build_snmp_schema(user_input),
                    errors=errors,
                )

            title = updated_data.get(CONF_NAME) or (
                info.hostname if info else updated_data[CONF_HOST]
            )
            updated_data[CONF_NAME] = title
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                title=title,
                data=updated_data,
            )
            return self.async_create_entry(
                title="",
                data={
                    CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                    CONF_INCLUDE_PORT_SENSORS: user_input[CONF_INCLUDE_PORT_SENSORS],
                },
            )

        return self.async_show_form(
            step_id="credentials_snmp",
            data_schema=_build_snmp_schema(defaults),
            errors={},
        )
