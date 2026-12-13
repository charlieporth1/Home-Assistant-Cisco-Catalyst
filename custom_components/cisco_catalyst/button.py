"""Button platform for Cisco Catalyst switch actions (Reboot & Save Config)."""

from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CiscoCatalystCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Cisco Catalyst action buttons."""
    coordinator: CiscoCatalystCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            CiscoRebootButton(coordinator),
            CiscoSaveConfigButton(coordinator),
        ]
    )


class CiscoRebootButton(CoordinatorEntity[CiscoCatalystCoordinator], ButtonEntity):
    """Button to reboot the Cisco Catalyst switch."""

    _attr_has_entity_name = True
    _attr_name = "Reboot Switch"
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:restart"

    def __init__(self, coordinator: CiscoCatalystCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_reboot"
        self._attr_device_info = coordinator.device_info

    async def async_press(self) -> None:
        """Trigger a switch reboot."""
        await self.coordinator.async_reboot(save_config=True)


class CiscoSaveConfigButton(CoordinatorEntity[CiscoCatalystCoordinator], ButtonEntity):
    """Button to save running-config to startup-config (write memory)."""

    _attr_has_entity_name = True
    _attr_name = "Save Configuration"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:content-save"

    def __init__(self, coordinator: CiscoCatalystCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_save_config"
        self._attr_device_info = coordinator.device_info

    async def async_press(self) -> None:
        """Save running configuration."""
        await self.coordinator.async_save_config()
