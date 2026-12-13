# Cisco Catalyst Home Assistant Integration

A custom Home Assistant integration, interactive Lovelace switch card, and multi-switch dashboard for **Cisco Catalyst 3850, 3750X, and 3650** switches (IOS & IOS-XE).

Supports **SSH**, **Telnet**, and **SNMP v2c**, and allows adding **multiple switches** independently through the Home Assistant UI.

---

## Features

- **Multi-Switch Support**: Add as many Cisco Catalyst switches as you need via the Home Assistant Config Flow UI.
- **Multiple Protocols**: Connect via **SSH** (recommended), **Telnet**, or **SNMP v2c** (read/write).
- **Port Controls**:
  - Toggle individual switch ports (`no shutdown` / `shutdown`)
  - Toggle PoE on individual PoE-capable ports (`power inline auto` / `power inline never`)
  - Power-cycle PoE devices on a port (`cisco_catalyst.power_cycle_poe`)
- **Bandwidth Monitoring**:
  - Per-port RX & TX bandwidth (Mbps)
  - Total switch RX, TX, and combined bandwidth (Mbps)
- **Power (PoE) Monitoring**:
  - Switch PoE power used (W), total budget (W), remaining power (W), and utilization (%)
  - Per-port PoE power draw (W), connected PD device, and PoE class
- **System Resource Monitoring**:
  - CPU usage (% — 5s, 1m, 5m)
  - RAM / Memory usage (% — total, used, free MB)
  - Flash Disk usage (% — total, used, free MB)
- **Switch Stats & Settings**:
  - Model, IOS / IOS-XE version, serial number, uptime, temperature (°C), fan & PSU status, active/disabled/PoE port counts
  - Switch settings: hostname, domain name, management IP, default gateway, STP mode, SSH version, SNMP location/contact, NTP/DNS servers, software image, and VLAN list
- **Switch Actions**:
  - **Reboot Switch** button & `cisco_catalyst.reboot_switch` service (optionally saves config first)
  - **Save Configuration** (`write memory`) button & `cisco_catalyst.save_config` service
  - Run arbitrary CLI show commands (`cisco_catalyst.run_command`)
- **Custom Lovelace Switch Card** (`custom:cisco-catalyst-card`):
  - Auto-registered by the integration (no manual JS resource setup needed!)
  - Interactive visual port faceplate with color-coded port states (Up, Up+PoE, Down, Disabled)
  - Click any port to inspect details and toggle Port state, toggle PoE, or power-cycle PoE
  - Live CPU, RAM, Disk, PoE Power, and Bandwidth bars
  - Dedicated **Ports**, **Bandwidth**, and **Settings & Stats** tabs
  - Built-in Save Config & Reboot (with confirmation prompt)
  - Visual Card Editor for selecting any configured switch
- **Multi-Switch Dashboard**:
  - Ready-to-use YAML dashboard in `dashboards/cisco_catalyst_dashboard.yaml`
  - Dynamic `cisco_catalyst.generate_dashboard` service that builds a dashboard YAML for all your currently configured switches

---

## Supported Switches

| Model Family | Operating System | SSH | Telnet | SNMP v2c |
| :--- | :--- | :---: | :---: | :---: |
| **Catalyst 3850** | IOS-XE | Yes | Yes | Yes |
| **Catalyst 3650** | IOS-XE | Yes | Yes | Yes |
| **Catalyst 3750X** | IOS 12.2 / 15.x | Yes | Yes | Yes |

---

## Installation

### Manual Installation

1. Copy the `custom_components/cisco_catalyst` folder into your Home Assistant `config/custom_components/` directory:
   ```bash
   cp -r custom_components/cisco_catalyst /path/to/homeassistant/config/custom_components/
   ```
2. Restart Home Assistant.
3. Go to **Settings -> Devices & Services -> Add Integration** and search for **Cisco Catalyst**.
4. Repeat **Add Integration -> Cisco Catalyst** for each additional switch you want to add.

> **Note on the Lovelace Card**: The integration automatically serves and registers `/cisco_catalyst/cisco-catalyst-card.js` with Home Assistant's frontend. If you prefer manual resource management, a copy is also provided in `www/cisco-catalyst-card.js`.

---

## Configuration

When adding a switch in **Settings -> Devices & Services -> Add Integration -> Cisco Catalyst**:

1. **Step 1**: Enter the switch IP/hostname, an optional friendly name, and select your protocol (**SSH**, **Telnet**, or **SNMP v2c**).
2. **Step 2**:
   - **SSH / Telnet**: Enter port (`22` or `23`), username, password, optional enable secret, polling interval, whether to create per-port bandwidth/PoE sensors, and whether to auto-save (`write memory`) after port/PoE toggles.
   - **SNMP v2c**: Enter port (`161`), read community, optional write community (required for toggling ports/PoE and rebooting), and polling interval.

### Editing Switch Credentials & Settings
You can update a switch's host, protocol (SSH/Telnet/SNMP), username, password, enable secret, SNMP communities, or polling options at any time without removing the device:
- Go to **Settings -> Devices & Services -> Cisco Catalyst**, then click **Configure** (gear icon) or open the **⋮ menu -> Reconfigure** on the switch entry.
- The updated credentials are tested against the switch before saving, and the switch reloads automatically.

### Recommended Cisco Switch Preparation

- **SSH**: Ensure a privileged user (privilege 15, or enable secret) and SSH v2 are configured:
  ```cisco
  username ha-admin privilege 15 secret <your-password>
  ip ssh version 2
  ```
- **SNMP v2c**:
  ```cisco
  snmp-server community <read-community> RO
  snmp-server community <write-community> RW
  ```

---

## Using the Custom Switch Card

Add a new card to any dashboard and pick **Cisco Catalyst Switch Card**, or add YAML:

```yaml
type: custom:cisco-catalyst-card
entity: sensor.core_3850_switch_stats
title: Core Catalyst 3850
```

## Using the Multi-Switch Dashboard

1. Open `dashboards/cisco_catalyst_dashboard.yaml` and replace the entity prefixes with your switch names, **or**
2. In Home Assistant, go to **Developer Tools -> Actions**, run **`cisco_catalyst.generate_dashboard`**, and paste the generated dashboard YAML into a new Lovelace dashboard (**Settings -> Dashboards -> Add Dashboard -> Raw configuration editor**).

---

## Services

| Service | Description |
| :--- | :--- |
| `cisco_catalyst.reboot_switch` | Reboot a switch (with optional `save_config: true`) |
| `cisco_catalyst.save_config` | Save running-config to startup-config (`write memory`) |
| `cisco_catalyst.set_poe_mode` | Set PoE mode (`auto`, `static`, `never`) on a specific port |
| `cisco_catalyst.power_cycle_poe` | Turn PoE off, wait `delay` seconds, then turn PoE back on |
| `cisco_catalyst.run_command` | Execute a CLI command over SSH/Telnet and return the output |
| `cisco_catalyst.generate_dashboard` | Generate a multi-switch Lovelace dashboard YAML |

---

## Running Unit Tests

```bash
python3 tests/test_parsers.py
```
