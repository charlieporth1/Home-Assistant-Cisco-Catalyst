"""DataUpdateCoordinator for Cisco Catalyst switches."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import CiscoCatalystClient, CiscoCatalystError, create_client
from .const import (
    CONF_AUTO_SAVE_CONFIG,
    CONF_HOST,
    CONF_INCLUDE_PORT_SENSORS,
    CONF_NAME,
    CONF_PROTOCOL,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .models import SwitchData

_LOGGER = logging.getLogger(__name__)


class CiscoCatalystCoordinator(DataUpdateCoordinator[SwitchData]):
    """Coordinator managing polling and control for a single Cisco Catalyst switch."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        config = {**entry.data, **entry.options}
        self.host: str = config[CONF_HOST]
        self.protocol: str = config.get(CONF_PROTOCOL, "ssh")
        self.switch_name: str = config.get(CONF_NAME) or entry.title or self.host
        self.include_port_sensors: bool = config.get(CONF_INCLUDE_PORT_SENSORS, True)
        self.auto_save_config: bool = config.get(CONF_AUTO_SAVE_CONFIG, False)
        self.client: CiscoCatalystClient = create_client(config)

        scan_interval = int(config.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.switch_name}",
            update_interval=timedelta(seconds=max(10, scan_interval)),
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return Home Assistant DeviceInfo for this switch."""
        data = self.data
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry.unique_id or self.entry.entry_id)},
            name=self.switch_name,
            manufacturer="Cisco",
            model=data.model if data else "Catalyst",
            sw_version=data.ios_version if data else None,
            serial_number=data.serial_number if data and data.serial_number else None,
            configuration_url=f"http://{self.host}",
        )

    async def _async_update_data(self) -> SwitchData:
        """Fetch latest switch data."""
        try:
            return await self.client.fetch_all()
        except CiscoCatalystError as err:
            raise UpdateFailed(f"Error communicating with {self.host}: {err}") from err
        except Exception as err:
            raise UpdateFailed(f"Unexpected error polling {self.host}: {err}") from err

    async def async_set_port_state(self, port_name: str, enabled: bool) -> None:
        """Enable or disable a port and refresh."""
        await self.client.set_port_state(port_name, enabled, save_config=self.auto_save_config)
        await self.async_request_refresh()

    async def async_set_poe_mode(self, port_name: str, mode: str) -> None:
        """Set PoE mode on a port and refresh."""
        await self.client.set_poe_mode(port_name, mode, save_config=self.auto_save_config)
        await self.async_request_refresh()

    async def async_power_cycle_poe(self, port_name: str, delay: float = 3.0) -> None:
        """Power cycle PoE on a port and refresh."""
        await self.client.power_cycle_poe(port_name, delay=delay)
        await self.async_request_refresh()

    async def async_save_config(self) -> str:
        """Save running configuration."""
        return await self.client.save_config()

    async def async_reboot(self, save_config: bool = True) -> str:
        """Reboot the switch."""
        return await self.client.reboot(save_config=save_config)

    async def async_run_command(self, command: str) -> str:
        """Run a CLI command on the switch."""
        return await self.client.run_command(command)

    async def async_shutdown(self) -> None:
        """Close underlying client resources."""
        await self.client.close()
