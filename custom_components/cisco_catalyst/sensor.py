"""Sensor platform for Cisco Catalyst switches."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    UnitOfDataRate,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CiscoCatalystCoordinator
from .models import PortData, SwitchData


@dataclass(frozen=True, kw_only=True)
class CiscoSwitchSensorDescription(SensorEntityDescription):
    """Describes a switch-level Cisco Catalyst sensor."""

    value_fn: Callable[[SwitchData], Any]
    attrs_fn: Callable[[SwitchData, CiscoCatalystCoordinator], dict[str, Any]] | None = None


SWITCH_SENSORS: tuple[CiscoSwitchSensorDescription, ...] = (
    CiscoSwitchSensorDescription(
        key="cpu_usage",
        name="CPU Usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:cpu-64-bit",
        value_fn=lambda d: d.cpu_5sec,
        attrs_fn=lambda d, _: {
            "cpu_5sec": d.cpu_5sec,
            "cpu_1min": d.cpu_1min,
            "cpu_5min": d.cpu_5min,
        },
    ),
    CiscoSwitchSensorDescription(
        key="memory_usage",
        name="Memory Usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:memory",
        value_fn=lambda d: d.memory_usage_pct,
        attrs_fn=lambda d, _: {
            "total_mb": d.memory_total_mb,
            "used_mb": d.memory_used_mb,
            "free_mb": d.memory_free_mb,
        },
    ),
    CiscoSwitchSensorDescription(
        key="disk_usage",
        name="Disk Usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:harddisk",
        value_fn=lambda d: d.disk_usage_pct,
        attrs_fn=lambda d, _: {
            "total_mb": d.disk_total_mb,
            "used_mb": d.disk_used_mb,
            "free_mb": d.disk_free_mb,
        },
    ),
    CiscoSwitchSensorDescription(
        key="poe_power_used",
        name="PoE Power Used",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:flash",
        value_fn=lambda d: d.poe_used_watts,
        attrs_fn=lambda d, _: {
            "budget_watts": d.poe_budget_watts,
            "remaining_watts": d.poe_remaining_watts,
            "utilization_pct": d.poe_utilization_pct,
            "poe_active_ports": d.poe_active_ports_count,
        },
    ),
    CiscoSwitchSensorDescription(
        key="poe_power_budget",
        name="PoE Power Budget",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:lightning-bolt-circle",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.poe_budget_watts,
    ),
    CiscoSwitchSensorDescription(
        key="poe_power_remaining",
        name="PoE Power Remaining",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:battery-charging",
        value_fn=lambda d: d.poe_remaining_watts,
    ),
    CiscoSwitchSensorDescription(
        key="poe_power_utilization",
        name="PoE Power Utilization",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gauge",
        value_fn=lambda d: d.poe_utilization_pct,
    ),
    CiscoSwitchSensorDescription(
        key="total_bandwidth",
        name="Total Bandwidth",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:swap-vertical-bold",
        value_fn=lambda d: d.total_bandwidth_mbps,
        attrs_fn=lambda d, _: {
            "rx_mbps": d.total_rx_mbps,
            "tx_mbps": d.total_tx_mbps,
            "rx_bps": int(d.total_rx_bps),
            "tx_bps": int(d.total_tx_bps),
        },
    ),
    CiscoSwitchSensorDescription(
        key="total_rx_bandwidth",
        name="Total RX Bandwidth",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:download-network",
        value_fn=lambda d: d.total_rx_mbps,
    ),
    CiscoSwitchSensorDescription(
        key="total_tx_bandwidth",
        name="Total TX Bandwidth",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:upload-network",
        value_fn=lambda d: d.total_tx_mbps,
    ),
    CiscoSwitchSensorDescription(
        key="temperature",
        name="Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
        value_fn=lambda d: d.temperature_c,
    ),
    CiscoSwitchSensorDescription(
        key="uptime",
        name="Uptime",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:clock-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.uptime_seconds,
        attrs_fn=lambda d, _: {"uptime_formatted": d.uptime_str},
    ),
    CiscoSwitchSensorDescription(
        key="active_ports",
        name="Active Ports",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:ethernet",
        value_fn=lambda d: d.active_ports_count,
        attrs_fn=lambda d, _: {
            "total_ports": len(d.ports),
            "disabled_ports": d.disabled_ports_count,
            "poe_active_ports": d.poe_active_ports_count,
        },
    ),
    CiscoSwitchSensorDescription(
        key="switch_stats",
        name="Switch Stats",
        icon="mdi:switch",
        value_fn=lambda d: "online" if d.hostname else "unknown",
        attrs_fn=lambda d, c: {
            "entry_id": c.entry.entry_id,
            "switch_name": c.switch_name,
            "host": c.host,
            "protocol": c.protocol,
            "hostname": d.hostname,
            "model": d.model,
            "ios_version": d.ios_version,
            "serial_number": d.serial_number,
            "uptime": d.uptime_str,
            "uptime_seconds": d.uptime_seconds,
            "cpu_pct": d.cpu_5sec,
            "cpu_1min": d.cpu_1min,
            "cpu_5min": d.cpu_5min,
            "memory_pct": d.memory_usage_pct,
            "memory_used_mb": d.memory_used_mb,
            "memory_total_mb": d.memory_total_mb,
            "disk_pct": d.disk_usage_pct,
            "disk_used_mb": d.disk_used_mb,
            "disk_total_mb": d.disk_total_mb,
            "poe_used_watts": d.poe_used_watts,
            "poe_budget_watts": d.poe_budget_watts,
            "poe_remaining_watts": d.poe_remaining_watts,
            "poe_utilization_pct": d.poe_utilization_pct,
            "total_bandwidth_mbps": d.total_bandwidth_mbps,
            "total_rx_mbps": d.total_rx_mbps,
            "total_tx_mbps": d.total_tx_mbps,
            "temperature_c": d.temperature_c,
            "fan_status": d.fan_status,
            "psu_status": d.psu_status,
            "active_ports": d.active_ports_count,
            "total_ports": len(d.ports),
            "disabled_ports": d.disabled_ports_count,
            "poe_active_ports": d.poe_active_ports_count,
            "ports": [p.to_dict() for p in d.ports.values()],
        },
    ),
    CiscoSwitchSensorDescription(
        key="switch_settings",
        name="Switch Settings",
        icon="mdi:cog-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.settings.hostname or d.hostname,
        attrs_fn=lambda d, _: d.settings.to_dict(),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Cisco Catalyst sensors from a config entry."""
    coordinator: CiscoCatalystCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities: list[SensorEntity] = [
        CiscoSwitchSensor(coordinator, description)
        for description in SWITCH_SENSORS
    ]

    if coordinator.include_port_sensors and coordinator.data:
        for port_name, port in coordinator.data.ports.items():
            entities.append(CiscoPortBandwidthSensor(coordinator, port_name, direction="rx"))
            entities.append(CiscoPortBandwidthSensor(coordinator, port_name, direction="tx"))
            if port.poe_capable:
                entities.append(CiscoPortPoePowerSensor(coordinator, port_name))

    async_add_entities(entities)


class CiscoSwitchSensor(CoordinatorEntity[CiscoCatalystCoordinator], SensorEntity):
    """Representation of a Cisco Catalyst switch-level sensor."""

    entity_description: CiscoSwitchSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: CiscoCatalystCoordinator,
        description: CiscoSwitchSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> Any:
        if not self.coordinator.data:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if not self.coordinator.data or not self.entity_description.attrs_fn:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data, self.coordinator)


class CiscoPortBandwidthSensor(CoordinatorEntity[CiscoCatalystCoordinator], SensorEntity):
    """Per-port RX or TX bandwidth sensor."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.DATA_RATE
    _attr_native_unit_of_measurement = UnitOfDataRate.MEGABITS_PER_SECOND
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: CiscoCatalystCoordinator,
        port_name: str,
        direction: str,
    ) -> None:
        super().__init__(coordinator)
        self._port_name = port_name
        self._direction = direction
        safe = port_name.lower().replace("/", "_").replace(".", "_")
        self._attr_unique_id = f"{coordinator.entry.entry_id}_port_{safe}_{direction}_bw"
        self._attr_name = f"Port {port_name} {direction.upper()} Bandwidth"
        self._attr_icon = "mdi:download-network" if direction == "rx" else "mdi:upload-network"
        self._attr_device_info = coordinator.device_info

    @property
    def _port(self) -> PortData | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.ports.get(self._port_name)

    @property
    def native_value(self) -> float | None:
        port = self._port
        if not port:
            return None
        return port.rx_mbps if self._direction == "rx" else port.tx_mbps

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        port = self._port
        if not port:
            return None
        return {
            "port": port.name,
            "description": port.description,
            "status": port.status,
            "vlan": port.vlan,
            "speed": port.speed,
            "duplex": port.duplex,
            "rx_mbps": port.rx_mbps,
            "tx_mbps": port.tx_mbps,
            "total_mbps": port.total_mbps,
        }


class CiscoPortPoePowerSensor(CoordinatorEntity[CiscoCatalystCoordinator], SensorEntity):
    """Per-port PoE power draw sensor (Watts)."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:flash-outline"

    def __init__(
        self,
        coordinator: CiscoCatalystCoordinator,
        port_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._port_name = port_name
        safe = port_name.lower().replace("/", "_").replace(".", "_")
        self._attr_unique_id = f"{coordinator.entry.entry_id}_port_{safe}_poe_watts"
        self._attr_name = f"Port {port_name} PoE Power"
        self._attr_device_info = coordinator.device_info

    @property
    def _port(self) -> PortData | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.ports.get(self._port_name)

    @property
    def native_value(self) -> float | None:
        port = self._port
        if not port:
            return None
        return round(port.poe_watts, 1)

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
            "poe_device": port.poe_device,
            "poe_class": port.poe_class,
            "poe_max_watts": port.poe_max_watts,
        }
