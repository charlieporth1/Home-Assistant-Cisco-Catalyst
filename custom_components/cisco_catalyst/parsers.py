"""CLI output parsers for Cisco Catalyst 3850, 3750X, and 3650 (IOS & IOS-XE)."""

from __future__ import annotations

import re
from typing import Any

from .models import PortData, SwitchData, SwitchSettings

INTERFACE_PREFIX_MAP = {
    "GigabitEthernet": "Gi",
    "TenGigabitEthernet": "Te",
    "FastEthernet": "Fa",
    "TwoGigabitEthernet": "Tw",
    "FiveGigabitEthernet": "Fi",
    "TwentyFiveGigE": "Twe",
    "FortyGigabitEthernet": "Fo",
    "HundredGigE": "Hu",
    "AppGigabitEthernet": "Ap",
}

REVERSE_PREFIX_MAP = {v: k for k, v in INTERFACE_PREFIX_MAP.items()}


def shorten_interface_name(name: str) -> str:
    """Convert full Cisco interface name (GigabitEthernet1/0/1) to short form (Gi1/0/1)."""
    name = name.strip()
    for full, short in INTERFACE_PREFIX_MAP.items():
        if name.startswith(full):
            return short + name[len(full) :]
    return name


def expand_interface_name(name: str) -> str:
    """Convert short Cisco interface name (Gi1/0/1) to full form (GigabitEthernet1/0/1)."""
    name = name.strip()
    for full in INTERFACE_PREFIX_MAP:
        if name.startswith(full):
            return name
    for short, full in sorted(REVERSE_PREFIX_MAP.items(), key=lambda x: -len(x[0])):
        if name.startswith(short) and len(name) > len(short) and name[len(short)].isdigit():
            return full + name[len(short) :]
    return name


def is_physical_port(port_name: str) -> bool:
    """Return True if the interface is a physical switch port (not Vlan/Po/Lo/Null/Ap)."""
    short = shorten_interface_name(port_name)
    return bool(re.match(r"^(Gi|Te|Fa|Tw|Fi|Twe|Fo|Hu)\d+/\d+(?:/\d+)?$", short))


def parse_uptime_seconds(uptime_str: str) -> int:
    """Parse Cisco uptime string (e.g. '2 weeks, 3 days, 4 hours, 5 minutes') into seconds."""
    total = 0
    patterns = [
        (r"(\d+)\s+year", 365 * 86400),
        (r"(\d+)\s+week", 7 * 86400),
        (r"(\d+)\s+day", 86400),
        (r"(\d+)\s+hour", 3600),
        (r"(\d+)\s+minute", 60),
        (r"(\d+)\s+second", 1),
    ]
    for pattern, multiplier in patterns:
        match = re.search(pattern, uptime_str, re.IGNORECASE)
        if match:
            total += int(match.group(1)) * multiplier
    return total


def parse_show_version(output: str, data: SwitchData) -> None:
    """Parse 'show version' output for IOS (3750X) and IOS-XE (3650/3850)."""
    # Hostname and uptime
    uptime_match = re.search(r"^(\S+)\s+uptime is\s+(.+)$", output, re.MULTILINE)
    if uptime_match:
        data.hostname = uptime_match.group(1).strip()
        data.uptime_str = uptime_match.group(2).strip()
        data.uptime_seconds = parse_uptime_seconds(data.uptime_str)

    # IOS-XE version or IOS version
    xe_match = re.search(r"Cisco IOS XE Software,\s*Version\s+(\S+)", output)
    ios_match = re.search(r"Version\s+([\w\.\(\)\-]+),", output)
    if xe_match:
        data.ios_version = f"IOS-XE {xe_match.group(1).rstrip(',')}"
    elif ios_match:
        data.ios_version = f"IOS {ios_match.group(1)}"

    # Model number
    model_match = re.search(r"Model [Nn]umber\s*:\s*(\S+)", output)
    if not model_match:
        model_match = re.search(r"cisco\s+(WS-C\S+|C\d{4}\S*)", output, re.IGNORECASE)
    if model_match:
        data.model = model_match.group(1).strip()

    # Serial number
    serial_match = re.search(r"System [Ss]erial [Nn]umber\s*:\s*(\S+)", output)
    if not serial_match:
        serial_match = re.search(r"Processor board ID\s+(\S+)", output)
    if serial_match:
        data.serial_number = serial_match.group(1).strip()

    # System image
    img_match = re.search(r'System image file is\s+"?([^"\s]+)"?', output)
    if img_match:
        data.settings.software_image = img_match.group(1).strip()


def parse_show_processes_cpu(output: str, data: SwitchData) -> None:
    """Parse 'show processes cpu' output."""
    match = re.search(
        r"five seconds:\s*(\d+)%(?:/\d+%)?;\s*one minute:\s*(\d+)%;\s*five minutes:\s*(\d+)%",
        output,
        re.IGNORECASE,
    )
    if match:
        data.cpu_5sec = float(match.group(1))
        data.cpu_1min = float(match.group(2))
        data.cpu_5min = float(match.group(3))


def parse_memory(output: str, data: SwitchData) -> None:
    """Parse memory usage from IOS-XE 'show processes memory platform' or IOS 'show memory statistics'."""
    # IOS-XE format: System memory: 4003344K total, 1982340K used, 2021004K free, 214532K lowest
    xe_match = re.search(
        r"System memory:\s*(\d+)K\s+total,\s*(\d+)K\s+used,\s*(\d+)K\s+free",
        output,
        re.IGNORECASE,
    )
    if xe_match:
        total_kb = float(xe_match.group(1))
        used_kb = float(xe_match.group(2))
        free_kb = float(xe_match.group(3))
        if total_kb > 0:
            data.memory_total_mb = round(total_kb / 1024, 1)
            data.memory_used_mb = round(used_kb / 1024, 1)
            data.memory_free_mb = round(free_kb / 1024, 1)
            data.memory_usage_pct = round((used_kb / total_kb) * 100, 1)
        return

    # IOS 'show memory statistics' format:
    # Processor   70244616   24198204   46046412 ...
    ios_match = re.search(
        r"Processor\s+[0-9A-Fa-f]+\s+(\d+)\s+(\d+)\s+(\d+)",
        output,
    )
    if ios_match:
        total_b = float(ios_match.group(1))
        used_b = float(ios_match.group(2))
        free_b = float(ios_match.group(3))
        if total_b > 0:
            data.memory_total_mb = round(total_b / (1024 * 1024), 1)
            data.memory_used_mb = round(used_b / (1024 * 1024), 1)
            data.memory_free_mb = round(free_b / (1024 * 1024), 1)
            data.memory_usage_pct = round((used_b / total_b) * 100, 1)
        return

    # Alternative Processor line without Head hex column:
    ios_alt = re.search(
        r"Processor\s+(\d+)\s+(\d+)\s+(\d+)",
        output,
    )
    if ios_alt:
        total_b = float(ios_alt.group(1))
        used_b = float(ios_alt.group(2))
        free_b = float(ios_alt.group(3))
        if total_b > 0:
            data.memory_total_mb = round(total_b / (1024 * 1024), 1)
            data.memory_used_mb = round(used_b / (1024 * 1024), 1)
            data.memory_free_mb = round(free_b / (1024 * 1024), 1)
            data.memory_usage_pct = round((used_b / total_b) * 100, 1)


def parse_dir_flash(output: str, data: SwitchData) -> None:
    """Parse 'dir flash:' output for disk/flash usage."""
    match = re.search(r"(\d+)\s+bytes total\s+\((\d+)\s+bytes free\)", output)
    if match:
        total_b = float(match.group(1))
        free_b = float(match.group(2))
        used_b = max(0.0, total_b - free_b)
        if total_b > 0:
            data.disk_total_mb = round(total_b / (1024 * 1024), 1)
            data.disk_free_mb = round(free_b / (1024 * 1024), 1)
            data.disk_used_mb = round(used_b / (1024 * 1024), 1)
            data.disk_usage_pct = round((used_b / total_b) * 100, 1)


def parse_show_env(output: str, data: SwitchData) -> None:
    """Parse 'show env all' for temperature, fan, and PSU status across 3750X/3650/3850."""
    # 3750X format: Temperature Value: 36 Degree Celsius
    temp_3750 = re.search(r"Temperature Value:\s*(\d+)\s*Degree", output, re.IGNORECASE)
    if temp_3750:
        data.temperature_c = float(temp_3750.group(1))
    else:
        # 3650/3850 format: 1      Inlet          31C           GREEN
        inlet_match = re.search(r"\bInlet\s+(\d+)\s*C\b", output, re.IGNORECASE)
        if inlet_match:
            data.temperature_c = float(inlet_match.group(1))
        else:
            any_temp = re.search(r"\b(?:SYSTEM|Hotspot|Exhaust)\s+(\d+)\s*C\b", output, re.IGNORECASE)
            if any_temp:
                data.temperature_c = float(any_temp.group(1))

    if re.search(r"FAN.*?(FAULTY|FAIL|BAD|NOT PRESENT)", output, re.IGNORECASE):
        data.fan_status = "FAULT"
    elif re.search(r"FAN", output, re.IGNORECASE):
        data.fan_status = "OK"

    if re.search(r"(?:POWER|PWR|PSU).*?(FAULTY|FAIL|BAD)", output, re.IGNORECASE):
        data.psu_status = "FAULT"
    elif re.search(r"(?:POWER|PWR|PSU|OK)", output, re.IGNORECASE):
        data.psu_status = "OK"


def parse_show_interfaces_status(output: str, data: SwitchData) -> None:
    """Parse 'show interfaces status' output."""
    lines = output.splitlines()
    status_re = re.compile(
        r"^(?P<port>(?:Gi|Te|Fa|Tw|Fi|Twe|Fo|Hu)\d+/\d+(?:/\d+)?)\s+"
        r"(?P<name>.*?)\s*"
        r"(?P<status>connected|notconnect|disabled|err-disabled|sfpAbsent|inactive|monitoring|suspended)\s+"
        r"(?P<vlan>\S+)\s+"
        r"(?P<duplex>\S+)\s+"
        r"(?P<speed>\S+)"
        r"(?:\s+(?P<type>.*))?$"
    )
    for line in lines:
        m = status_re.match(line.rstrip())
        if not m:
            continue
        short_name = m.group("port").strip()
        status = m.group("status").strip().lower()
        port = data.ports.get(short_name) or PortData(
            name=short_name,
            full_name=expand_interface_name(short_name),
        )
        port.description = m.group("name").strip()
        port.status = status
        port.admin_up = status != "disabled"
        port.oper_up = status == "connected"
        port.vlan = m.group("vlan").strip()
        port.duplex = m.group("duplex").strip()
        port.speed = m.group("speed").strip()
        port.port_type = (m.group("type") or "").strip()
        data.ports[short_name] = port


def parse_show_interfaces_rates(output: str, data: SwitchData) -> None:
    """Parse 'show interfaces | include line protocol|input rate|output rate|Description'."""
    current_port: str | None = None
    iface_re = re.compile(
        r"^(\S+)\s+is\s+(up|down|administratively down),\s+line protocol is\s+(up|down)",
        re.IGNORECASE,
    )
    in_re = re.compile(r"input rate\s+(\d+)\s+bits/sec", re.IGNORECASE)
    out_re = re.compile(r"output rate\s+(\d+)\s+bits/sec", re.IGNORECASE)
    desc_re = re.compile(r"^\s*Description:\s*(.+)$", re.IGNORECASE)

    for line in output.splitlines():
        m_if = iface_re.match(line.strip())
        if m_if:
            full_name = m_if.group(1)
            short_name = shorten_interface_name(full_name)
            if not is_physical_port(short_name):
                current_port = None
                continue
            current_port = short_name
            admin_state = m_if.group(2).lower()
            proto_state = m_if.group(3).lower()
            port = data.ports.get(short_name) or PortData(
                name=short_name,
                full_name=full_name,
            )
            port.full_name = full_name
            port.admin_up = admin_state != "administratively down"
            port.oper_up = admin_state == "up" and proto_state == "up"
            if port.status == "unknown":
                if not port.admin_up:
                    port.status = "disabled"
                elif port.oper_up:
                    port.status = "connected"
                else:
                    port.status = "notconnect"
            data.ports[short_name] = port
            continue

        if current_port is None:
            continue

        m_in = in_re.search(line)
        if m_in:
            data.ports[current_port].rx_bps = float(m_in.group(1))
            continue

        m_out = out_re.search(line)
        if m_out:
            data.ports[current_port].tx_bps = float(m_out.group(1))
            continue

        m_desc = desc_re.match(line)
        if m_desc and not data.ports[current_port].description:
            data.ports[current_port].description = m_desc.group(1).strip()

    # Recompute totals across all physical ports
    data.total_rx_bps = sum(p.rx_bps for p in data.ports.values())
    data.total_tx_bps = sum(p.tx_bps for p in data.ports.values())


def parse_show_power_inline(output: str, data: SwitchData) -> None:
    """Parse 'show power inline' for switch PoE totals and per-port PoE state."""
    total_avail = 0.0
    total_used = 0.0
    total_rem = 0.0
    found_summary = False

    # Module summary lines:
    # 1          740.0       142.3       597.7
    mod_re = re.compile(r"^\s*\d+\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s*$")
    # Per-port PoE lines:
    # Gi1/0/1   auto   on         12.4    AIR-CAP3702I-A-K9   4     30.0
    port_re = re.compile(
        r"^(?P<port>(?:Gi|Te|Fa|Tw|Fi|Twe|Fo|Hu)\d+/\d+(?:/\d+)?)\s+"
        r"(?P<admin>auto|static|off|never)\s+"
        r"(?P<oper>\S+)\s+"
        r"(?P<watts>\d+(?:\.\d+)?)\s+"
        r"(?P<rest>.+)$",
        re.IGNORECASE,
    )

    for line in output.splitlines():
        m_mod = mod_re.match(line)
        if m_mod:
            found_summary = True
            total_avail += float(m_mod.group(1))
            total_used += float(m_mod.group(2))
            total_rem += float(m_mod.group(3))
            continue

        m_port = port_re.match(line.strip())
        if m_port:
            short_name = m_port.group("port")
            port = data.ports.get(short_name) or PortData(
                name=short_name,
                full_name=expand_interface_name(short_name),
            )
            port.poe_capable = True
            port.poe_admin = m_port.group("admin").lower()
            port.poe_oper = m_port.group("oper").lower()
            port.poe_watts = float(m_port.group("watts"))

            rest_parts = m_port.group("rest").split()
            if len(rest_parts) >= 2:
                try:
                    port.poe_max_watts = float(rest_parts[-1])
                    port.poe_class = rest_parts[-2]
                    port.poe_device = " ".join(rest_parts[:-2]).strip()
                except ValueError:
                    port.poe_device = m_port.group("rest").strip()
            else:
                port.poe_device = m_port.group("rest").strip()
            if port.poe_device.lower() == "n/a":
                port.poe_device = ""
            data.ports[short_name] = port

    if found_summary:
        data.poe_budget_watts = round(total_avail, 1)
        data.poe_used_watts = round(total_used, 1)
        data.poe_remaining_watts = round(total_rem, 1)
        if total_avail > 0:
            data.poe_utilization_pct = round((total_used / total_avail) * 100, 1)


def parse_show_vlan_brief(output: str, settings: SwitchSettings) -> None:
    """Parse 'show vlan brief' into settings.vlans."""
    vlans: list[dict[str, str]] = []
    vlan_re = re.compile(r"^(\d+)\s+(\S+)\s+(active|act/unsup|suspended)", re.IGNORECASE)
    for line in output.splitlines():
        m = vlan_re.match(line.strip())
        if m:
            vlans.append(
                {
                    "id": m.group(1),
                    "name": m.group(2),
                    "status": m.group(3),
                }
            )
    settings.vlans = vlans


def parse_settings_from_config(config_output: str, ip_brief_output: str, settings: SwitchSettings) -> None:
    """Parse key switch settings from filtered running-config and ip interface brief."""
    ntp_servers: list[str] = []
    dns_servers: list[str] = []

    for line in config_output.splitlines():
        line = line.strip()
        if line.startswith("hostname "):
            settings.hostname = line.split(None, 1)[1].strip()
        elif line.startswith("ip domain-name ") or line.startswith("ip domain name "):
            settings.domain_name = line.split()[-1].strip()
        elif line.startswith("ip default-gateway "):
            settings.default_gateway = line.split()[-1].strip()
        elif line.startswith("ip name-server "):
            dns_servers.extend(line.split()[2:])
        elif line.startswith("ntp server "):
            parts = line.split()
            if len(parts) >= 3:
                ntp_servers.append(parts[2])
        elif line.startswith("snmp-server location "):
            settings.snmp_location = line.split("snmp-server location ", 1)[1].strip()
        elif line.startswith("snmp-server contact "):
            settings.snmp_contact = line.split("snmp-server contact ", 1)[1].strip()
        elif line.startswith("spanning-tree mode "):
            settings.stp_mode = line.split("spanning-tree mode ", 1)[1].strip()
        elif line.startswith("ip ssh version "):
            settings.ssh_version = line.split()[-1].strip()

    settings.ntp_servers = ntp_servers
    settings.dns_servers = dns_servers

    # Management SVI IP from 'show ip interface brief | include Vlan'
    for line in ip_brief_output.splitlines():
        m = re.match(r"^(Vlan\d+)\s+(\d+\.\d+\.\d+\.\d+)\s+\S+\s+\S+\s+up\s+up", line.strip(), re.IGNORECASE)
        if m:
            settings.management_ip = f"{m.group(2)} ({m.group(1)})"
            break
