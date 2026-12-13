# AI Changelog

All notable changes made to the **Cisco Catalyst Home Assistant Integration** are documented in this file.

## [1.1.0] - 2026-12-12

### Added
- **Editable Device Credentials (`config_flow.py`, `strings.json`, `translations/en.json`)**:
  - Added full Home Assistant **Reconfigure Flow** (`async_step_reconfigure`, `async_step_reconfigure_cli`, `async_step_reconfigure_snmp`) accessible from the integration entry's `⋮ -> Reconfigure` menu.
  - Upgraded **Options Flow** (`CiscoCatalystOptionsFlow`) so clicking **Configure** also allows editing host, friendly name, protocol (SSH / Telnet / SNMP), port, username, password, enable secret, and SNMP read/write communities alongside polling options.
  - Both flows validate the updated credentials against the switch before saving and automatically reload the integration entry.

## [1.0.0] - 2026-12-12

### Added
- **Core Home Assistant Integration (`custom_components/cisco_catalyst/`)**:
  - `manifest.json` & `const.py`: Integration metadata (`cisco_catalyst`), protocol definitions (`ssh`, `telnet`, `snmp`), service constants, and dependencies (`paramiko>=3.4.0`, `pysnmp>=7.1.0`).
  - `models.py`: Dataclasses for `SwitchData`, `PortData`, and `SwitchSettings` covering bandwidth, PoE, CPU, RAM, disk, environment, port status, and management settings.
  - `parsers.py`: CLI output parsers supporting **Cisco Catalyst 3850 (IOS-XE)**, **3650 (IOS-XE)**, and **3750X (IOS)** across `show version`, `show processes cpu`, `show processes memory platform sorted`, `show memory statistics`, `dir flash:`, `show env all`, `show interfaces status`, `show interfaces`, `show power inline`, `show vlan brief`, `show ip interface brief`, and filtered `show running-config`.
  - `client.py`: Multi-protocol switch client supporting:
    - **SSH** via `paramiko` with interactive shell prompt detection, privilege elevation (`enable`), and legacy IOS cipher compatibility.
    - **Telnet** via pure `asyncio` TCP streams with Telnet IAC negotiation handling (no deprecated `telnetlib` dependency).
    - **SNMP v2c** via `pysnmp` async HLAPI with 64-bit HC octet delta bandwidth calculation, PoE MIBs, CPU/RAM/Flash/Env MIBs, and SNMP SET support for port toggle, PoE toggle, write memory, and reload.
  - `coordinator.py`: Per-switch `DataUpdateCoordinator` with `DeviceInfo` registration for multi-switch support.
  - `config_flow.py`, `strings.json`, `translations/en.json`: Multi-step UI Config Flow (Protocol selection -> CLI or SNMP credentials) and Options Flow with unique ID deduplication so multiple switches can be added cleanly.
  - `sensor.py`: Switch-level sensors (CPU, RAM, Disk, PoE Power Used/Budget/Remaining/Utilization, Total/RX/TX Bandwidth, Temperature, Uptime, Active Ports, Switch Stats, Switch Settings) and per-port sensors (RX Bandwidth, TX Bandwidth, PoE Power).
  - `switch.py`: Per-port Admin Toggle switches (`no shutdown` / `shutdown`) and per-port PoE Toggle switches (`power inline auto` / `never`).
  - `button.py`: `Reboot Switch` and `Save Configuration` action buttons.
  - `__init__.py` & `services.yaml`: Domain services (`reboot_switch`, `save_config`, `set_poe_mode`, `power_cycle_poe`, `run_command`, `generate_dashboard`) and automatic static serving + frontend registration of the Lovelace custom card.
- **Custom Lovelace Switch Card (`custom_components/cisco_catalyst/frontend/cisco-catalyst-card.js` & `www/cisco-catalyst-card.js`)**:
  - Interactive port faceplate with color-coded link/PoE/disabled indicators and click-to-control port drawer (Port Toggle, PoE Toggle, PoE Power Cycle).
  - Live resource bars for CPU, RAM, Disk, PoE Power, and Bandwidth.
  - Tabbed UI for **Ports**, **Bandwidth**, and **Settings & Stats**, plus Save Config & Reboot (with confirmation) and a visual Lovelace Card Editor.
- **Multi-Switch Dashboard (`dashboards/cisco_catalyst_dashboard.yaml`)**:
  - Ready-to-use multi-switch dashboard layout with overview and per-switch detail views & 24h history graphs.
- **Unit Tests (`tests/test_parsers.py`)**:
  - Verified parser test suite covering Catalyst 3850 (IOS-XE), 3750X (IOS), and 3650 outputs.
- **Documentation (`README.md`, `AI-Changelog.md`, `hacs.json`)**.

### Deployed & Verified
- Deployed `custom_components/cisco_catalyst` and `www/cisco-catalyst-card.js` to `max-ubuntu-server` (`home-assistant` Docker container running **Home Assistant 2026.12.0**).
- Verified `homeassistant.loader` discovery of `cisco_catalyst` with zero errors, confirmed `paramiko` and `pysnmp` are installed in the container, and verified all integration modules import cleanly inside Home Assistant's Python runtime.
