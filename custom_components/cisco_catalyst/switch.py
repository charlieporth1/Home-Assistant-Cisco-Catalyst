"""Switch platform for toggling Cisco Catalyst ports and PoE ports."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, POE_MODE_AUTO, POE_MODE_NEVER
from .coordinator import CiscoCatalystCoordinator
from .models import PortData


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Cisco Catalyst port and PoE toggle switches."""
    coordinator: CiscoCatalystCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SwitchEntity] = []

    if coordinator.data:
        for port_name, port in coordinator.data.ports.items():
            entities.append(CiscoPortToggleSwitch(coordinator, port_name))
            if port.poe_capable:
                entities.append(CiscoPoeToggleSwitch(coordinator, port_name))

    async_add_entities(entities)


class CiscoPortToggleSwitch(CoordinatorEntity[CiscoCatalystCoordinator], SwitchEntity):
    """Switch entity to enable (no shutdown) or disable (shutdown) a Catalyst port."""

    _attr_has_entity_name = True
    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_icon = "mdi:ethernet"

    def __init__(
        self,
        coordinator: CiscoCatalystCoordinator,
        port_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._port_name = port_name
        safe = port_name.lower().replace("/", "_").replace(".", "_")
        self._attr_unique_id = f"{coordinator.entry.entry_id}_port_{safe}_admin"
        self._attr_name = f"Port {port_name}"
        self._attr_device_info = coordinator.device_info

    @property
    def _port(self) -> PortData | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.ports.get(self._port_name)

    @property
    def is_on(self) -> bool | None:
        port = self._port
        return port.admin_up if port else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        port = self._port
        if not port:
            return None
        return {
            "port": port.name,
            "full_name": port.full_name,
            "description": port.description,
            "status": port.status,
            "oper_up": port.oper_up,
            "vlan": port.vlan,
            "speed": port.speed,
            "duplex": port.duplex,
            "rx_mbps": port.rx_mbps,
            "tx_mbps": port.tx_mbps,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable port (no shutdown)."""
        await self.coordinator.async_set_port_state(self._port_name, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable port (shutdown)."""
        await self.coordinator.async_set_port_state(self._port_name, False)


class CiscoPoeToggleSwitch(CoordinatorEntity[CiscoCatalystCoordinator], SwitchEntity):
    """Switch entity to toggle PoE (power inline auto / never) on a Catalyst port."""

    _attr_has_entity_name = True
    _attr_device_class = SwitchDeviceClass.OUTLET
    _attr_icon = "mdi:power-plug"

    def __init__(
        self,
        coordinator: CiscoCatalystCoordinator,
        port_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._port_name = port_name
        safe = port_name.lower().replace("/", "_").replace(".", "_")
        self._attr_unique_id = f"{coordinator.entry.entry_id}_port_{safe}_poe"
        self._attr_name = f"Port {port_name} PoE"
        self._attr_device_info = coordinator.device_info

    @property
    def _port(self) -> PortData | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.ports.get(self._port_name)

    @property
    def is_on(self) -> bool | None:
        port = self._port
        return port.poe_enabled if port else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        port = self._port
        if not port:
            return None
        return {
            "port": port.name,
            "description": port.description,
            "poe_admin": port.poe_admin,
            "poe_oper": port.poe_oper,
            "poe_watts": round(port.poe_watts, 1),
            "poe_max_watts": round(port.poe_max_watts, 1),
            "poe_device": port.poe_device,
            "poe_class": port.poe_class,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable PoE (power inline auto)."""
        await self.coordinator.async_set_poe_mode(self._port_name, POE_MODE_AUTO)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable PoE (power inline never)."""
        await self.coordinator.async_set_poe_mode(self._port_name, POE_MODE_NEVER)
