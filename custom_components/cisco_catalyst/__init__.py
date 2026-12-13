"""The Cisco Catalyst integration for Home Assistant."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import (
    DOMAIN,
    FRONTEND_SCRIPT_URL,
    PLATFORMS,
    POE_MODE_AUTO,
    POE_MODE_NEVER,
    POE_MODE_STATIC,
    SERVICE_GENERATE_DASHBOARD,
    SERVICE_POWER_CYCLE_POE,
    SERVICE_REBOOT,
    SERVICE_RUN_COMMAND,
    SERVICE_SAVE_CONFIG,
    SERVICE_SET_POE_MODE,
)
from .coordinator import CiscoCatalystCoordinator

_LOGGER = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).parent / "frontend"


async def _async_register_frontend(hass: HomeAssistant) -> None:
    """Serve and auto-register the Cisco Catalyst Lovelace custom card."""
    if hass.data.get(f"{DOMAIN}_frontend_registered"):
        return

    card_path = FRONTEND_DIR / "cisco-catalyst-card.js"
    if not card_path.exists():
        _LOGGER.warning("Frontend card file not found at %s", card_path)
        return

    try:
        from homeassistant.components.http import StaticPathConfig

        await hass.http.async_register_static_paths(
            [StaticPathConfig(FRONTEND_SCRIPT_URL, str(card_path), cache_headers=False)]
        )
    except (ImportError, AttributeError):
        hass.http.register_static_path(FRONTEND_SCRIPT_URL, str(card_path), cache_headers=False)

    add_extra_js_url(hass, FRONTEND_SCRIPT_URL)
    hass.data[f"{DOMAIN}_frontend_registered"] = True
    _LOGGER.info("Registered Cisco Catalyst Lovelace card at %s", FRONTEND_SCRIPT_URL)


def _resolve_coordinator(
    hass: HomeAssistant, entry_id: str | None = None, host: str | None = None
) -> CiscoCatalystCoordinator:
    """Find a configured CiscoCatalystCoordinator by entry_id or host."""
    coordinators: dict[str, CiscoCatalystCoordinator] = hass.data.get(DOMAIN, {})
    if entry_id and entry_id in coordinators:
        return coordinators[entry_id]
    if host:
        for coord in coordinators.values():
            if coord.host == host or coord.switch_name.lower() == host.lower():
                return coord
    if len(coordinators) == 1 and not entry_id and not host:
        return next(iter(coordinators.values()))
    raise HomeAssistantError(
        f"Cisco Catalyst switch not found (entry_id={entry_id}, host={host})."
    )


def _register_services(hass: HomeAssistant) -> None:
    """Register Cisco Catalyst domain services."""
    if hass.services.has_service(DOMAIN, SERVICE_REBOOT):
        return

    async def handle_reboot(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call.data.get("entry_id"), call.data.get("host"))
        save_cfg = call.data.get("save_config", True)
        await coord.async_reboot(save_config=save_cfg)

    async def handle_save_config(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call.data.get("entry_id"), call.data.get("host"))
        await coord.async_save_config()

    async def handle_set_poe_mode(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call.data.get("entry_id"), call.data.get("host"))
        await coord.async_set_poe_mode(call.data["port"], call.data["mode"])

    async def handle_power_cycle_poe(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call.data.get("entry_id"), call.data.get("host"))
        await coord.async_power_cycle_poe(
            call.data["port"], delay=float(call.data.get("delay", 3.0))
        )

    async def handle_run_command(call: ServiceCall) -> ServiceResponse:
        coord = _resolve_coordinator(hass, call.data.get("entry_id"), call.data.get("host"))
        output = await coord.async_run_command(call.data["command"])
        return {"host": coord.host, "command": call.data["command"], "output": output}

    async def handle_generate_dashboard(call: ServiceCall) -> ServiceResponse:
        coordinators: dict[str, CiscoCatalystCoordinator] = hass.data.get(DOMAIN, {})
        views: list[dict[str, Any]] = []
        overview_cards: list[dict[str, Any]] = []

        for coord in coordinators.values():
            slug = coord.switch_name.lower().replace(" ", "_").replace("-", "_").replace(".", "_")
            stats_entity = f"sensor.{slug}_switch_stats"
            overview_cards.append(
                {
                    "type": "custom:cisco-catalyst-card",
                    "entity": stats_entity,
                    "title": coord.switch_name,
                }
            )
            views.append(
                {
                    "title": coord.switch_name,
                    "path": slug,
                    "icon": "mdi:switch",
                    "cards": [
                        {
                            "type": "custom:cisco-catalyst-card",
                            "entity": stats_entity,
                            "title": coord.switch_name,
                        },
                        {
                            "type": "history-graph",
                            "title": f"{coord.switch_name} - Bandwidth",
                            "hours_to_show": 24,
                            "entities": [
                                {"entity": f"sensor.{slug}_total_rx_bandwidth", "name": "RX Mbps"},
                                {"entity": f"sensor.{slug}_total_tx_bandwidth", "name": "TX Mbps"},
                            ],
                        },
                        {
                            "type": "history-graph",
                            "title": f"{coord.switch_name} - CPU, RAM & Disk",
                            "hours_to_show": 24,
                            "entities": [
                                {"entity": f"sensor.{slug}_cpu_usage", "name": "CPU %"},
                                {"entity": f"sensor.{slug}_memory_usage", "name": "RAM %"},
                                {"entity": f"sensor.{slug}_disk_usage", "name": "Disk %"},
                            ],
                        },
                        {
                            "type": "history-graph",
                            "title": f"{coord.switch_name} - PoE Power",
                            "hours_to_show": 24,
                            "entities": [
                                {"entity": f"sensor.{slug}_poe_power_used", "name": "PoE Used (W)"},
                            ],
                        },
                    ],
                }
            )

        dashboard = {
            "title": "Cisco Catalyst Switches",
            "views": [
                {
                    "title": "All Switches",
                    "path": "overview",
                    "icon": "mdi:lan",
                    "cards": overview_cards,
                },
                *views,
            ],
        }
        return {"dashboard": dashboard}

    hass.services.async_register(
        DOMAIN,
        SERVICE_REBOOT,
        handle_reboot,
        schema=vol.Schema(
            {
                vol.Optional("entry_id"): cv.string,
                vol.Optional("host"): cv.string,
                vol.Optional("save_config", default=True): cv.boolean,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SAVE_CONFIG,
        handle_save_config,
        schema=vol.Schema(
            {
                vol.Optional("entry_id"): cv.string,
                vol.Optional("host"): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_POE_MODE,
        handle_set_poe_mode,
        schema=vol.Schema(
            {
                vol.Optional("entry_id"): cv.string,
                vol.Optional("host"): cv.string,
                vol.Required("port"): cv.string,
                vol.Required("mode"): vol.In([POE_MODE_AUTO, POE_MODE_STATIC, POE_MODE_NEVER]),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_POWER_CYCLE_POE,
        handle_power_cycle_poe,
        schema=vol.Schema(
            {
                vol.Optional("entry_id"): cv.string,
                vol.Optional("host"): cv.string,
                vol.Required("port"): cv.string,
                vol.Optional("delay", default=3.0): vol.Coerce(float),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RUN_COMMAND,
        handle_run_command,
        schema=vol.Schema(
            {
                vol.Optional("entry_id"): cv.string,
                vol.Optional("host"): cv.string,
                vol.Required("command"): cv.string,
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GENERATE_DASHBOARD,
        handle_generate_dashboard,
        schema=vol.Schema({}),
        supports_response=SupportsResponse.ONLY,
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Cisco Catalyst component."""
    hass.data.setdefault(DOMAIN, {})
    await _async_register_frontend(hass)
    _register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a Cisco Catalyst switch from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    await _async_register_frontend(hass)
    _register_services(hass)

    coordinator = CiscoCatalystCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Cisco Catalyst config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: CiscoCatalystCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown()
    return unload_ok
