"""Unit tests for Cisco Catalyst 3850, 3750X, and 3650 CLI parsers."""

import importlib.util
import sys
import types
from pathlib import Path

# Load models and parsers without executing HA-dependent __init__.py
ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = ROOT / "custom_components" / "cisco_catalyst"

pkg = types.ModuleType("cisco_catalyst")
pkg.__path__ = [str(PKG_DIR)]
sys.modules["cisco_catalyst"] = pkg

for mod_name in ("models", "parsers"):
    spec = importlib.util.spec_from_file_location(f"cisco_catalyst.{mod_name}", PKG_DIR / f"{mod_name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[f"cisco_catalyst.{mod_name}"] = module
    spec.loader.exec_module(module)

from cisco_catalyst.models import SwitchData
from cisco_catalyst.parsers import (
    expand_interface_name,
    is_physical_port,
    parse_dir_flash,
    parse_memory,
    parse_settings_from_config,
    parse_show_env,
    parse_show_interfaces_rates,
    parse_show_interfaces_status,
    parse_show_power_inline,
    parse_show_processes_cpu,
    parse_show_version,
    parse_show_vlan_brief,
    shorten_interface_name,
)


def test_interface_helpers() -> None:
    assert shorten_interface_name("GigabitEthernet1/0/1") == "Gi1/0/1"
    assert shorten_interface_name("TenGigabitEthernet1/1/4") == "Te1/1/4"
    assert expand_interface_name("Gi1/0/24") == "GigabitEthernet1/0/24"
    assert is_physical_port("Gi1/0/1") is True
    assert is_physical_port("Te1/1/1") is True
    assert is_physical_port("Vlan10") is False
    assert is_physical_port("Po1") is False


def test_catalyst_3850_ios_xe_parsers() -> None:
    data = SwitchData()

    show_ver = """
Cisco IOS XE Software, Version 16.12.04
Cisco IOS Software [Gibraltar], Catalyst L3 Switch Software (CAT3K_CAA-UNIVERSALK9-M), Version 16.12.4, RELEASE SOFTWARE (fc5)
CORE-3850 uptime is 4 weeks, 2 days, 6 hours, 15 minutes
System image file is "flash:packages.conf"
Model Number                       : WS-C3850-48P
System Serial Number               : FOC1823X0AB
"""
    parse_show_version(show_ver, data)
    assert data.hostname == "CORE-3850"
    assert data.model == "WS-C3850-48P"
    assert data.serial_number == "FOC1823X0AB"
    assert "16.12.04" in data.ios_version
    assert data.uptime_seconds == (4 * 7 * 86400 + 2 * 86400 + 6 * 3600 + 15 * 60)
    assert data.settings.software_image == "flash:packages.conf"

    parse_show_processes_cpu(
        "CPU utilization for five seconds: 14%/2%; one minute: 12%; five minutes: 10%",
        data,
    )
    assert data.cpu_5sec == 14.0
    assert data.cpu_1min == 12.0
    assert data.cpu_5min == 10.0

    parse_memory(
        "System memory: 4003344K total, 2001672K used, 2001672K free, 214532K lowest",
        data,
    )
    assert data.memory_usage_pct == 50.0
    assert data.memory_total_mb > 3900

    parse_dir_flash("1621966848 bytes total (810983424 bytes free)", data)
    assert data.disk_usage_pct == 50.0

    parse_show_env(
        """
1      Inlet          32C           GREEN
1      Hotspot        47C           GREEN
FAN 1 is OK
POWER SUPPLY 1 is OK
""",
        data,
    )
    assert data.temperature_c == 32.0
    assert data.fan_status == "OK"
    assert data.psu_status == "OK"

    parse_show_interfaces_status(
        """
Port      Name               Status       Vlan       Duplex  Speed Type
Gi1/0/1   AP-Office          connected    10         a-full a-1000 10/100/1000BaseTX
Gi1/0/2                      notconnect   1            auto   auto 10/100/1000BaseTX
Gi1/0/3   Unused             disabled     1            auto   auto 10/100/1000BaseTX
Te1/1/1   Uplink-Router      connected    trunk        full    10G SFP-10GBase-SR
""",
        data,
    )
    assert len(data.ports) == 4
    assert data.ports["Gi1/0/1"].oper_up is True
    assert data.ports["Gi1/0/1"].description == "AP-Office"
    assert data.ports["Gi1/0/3"].admin_up is False
    assert data.ports["Te1/1/1"].vlan == "trunk"

    parse_show_interfaces_rates(
        """
GigabitEthernet1/0/1 is up, line protocol is up (connected)
  5 minute input rate 10000000 bits/sec, 1200 packets/sec
  5 minute output rate 25000000 bits/sec, 2500 packets/sec
TenGigabitEthernet1/1/1 is up, line protocol is up (connected)
  5 minute input rate 50000000 bits/sec, 6000 packets/sec
  5 minute output rate 15000000 bits/sec, 1800 packets/sec
""",
        data,
    )
    assert data.ports["Gi1/0/1"].rx_mbps == 10.0
    assert data.ports["Gi1/0/1"].tx_mbps == 25.0
    assert data.total_rx_mbps == 60.0
    assert data.total_tx_mbps == 40.0
    assert data.total_bandwidth_mbps == 100.0

    parse_show_power_inline(
        """
Module   Available     Used     Remaining
          (Watts)     (Watts)    (Watts)
------   ---------   --------   ---------
1          740.0       28.5       711.5
Interface Admin  Oper       Power   Device              Class Max
                            (Watts)
--------- ------ ---------- ------- ------------------- ----- ----
Gi1/0/1   auto   on         15.4    AIR-AP2802I-B-K9    4     30.0
Gi1/0/2   auto   off        0.0     n/a                 n/a   30.0
Gi1/0/3   off    off        0.0     n/a                 n/a   30.0
""",
        data,
    )
    assert data.poe_budget_watts == 740.0
    assert data.poe_used_watts == 28.5
    assert data.ports["Gi1/0/1"].poe_capable is True
    assert data.ports["Gi1/0/1"].poe_oper == "on"
    assert data.ports["Gi1/0/1"].poe_watts == 15.4
    assert data.ports["Gi1/0/1"].poe_device == "AIR-AP2802I-B-K9"
    assert data.ports["Gi1/0/3"].poe_enabled is False

    parse_show_vlan_brief(
        """
1    default                          active    Gi1/0/2
10   CORP_WIFI                        active    Gi1/0/1
20   SERVERS                          active
""",
        data.settings,
    )
    assert len(data.settings.vlans) == 3

    parse_settings_from_config(
        """
hostname CORE-3850
ip domain-name home.local
ip default-gateway 192.168.1.1
ip name-server 1.1.1.1 8.8.8.8
ntp server 192.168.1.1
snmp-server location Server Rack
snmp-server contact admin@home.local
spanning-tree mode rapid-pvst
ip ssh version 2
""",
        "Vlan10                 192.168.10.2    YES NVRAM  up                    up",
        data.settings,
    )
    assert data.settings.domain_name == "home.local"
    assert data.settings.default_gateway == "192.168.1.1"
    assert data.settings.management_ip == "192.168.10.2 (Vlan10)"
    assert data.settings.stp_mode == "rapid-pvst"
    assert data.settings.ssh_version == "2"


def test_catalyst_3750x_ios_parsers() -> None:
    data = SwitchData()

    show_ver = """
Cisco IOS Software, C3750E Software (C3750E-UNIVERSALK9-M), Version 15.2(4)E10, RELEASE SOFTWARE (fc3)
RACK-3750X uptime is 1 year, 2 weeks, 1 day, 3 hours, 10 minutes
System image file is "flash:/c3750e-universalk9-mz.152-4.E10.bin"
Model number                    : WS-C3750X-48P
System serial number            : FDO1612Z0CD
"""
    parse_show_version(show_ver, data)
    assert data.hostname == "RACK-3750X"
    assert data.model == "WS-C3750X-48P"
    assert data.serial_number == "FDO1612Z0CD"
    assert "15.2(4)E10" in data.ios_version

    # 3750X IOS memory format
    parse_memory(
        """
                Head    Total(b)     Used(b)     Free(b)   Lowest(b)  Largest(b)
Processor   04A1B2C0   104857600    52428800    52428800    40000000    30000000
""",
        data,
    )
    assert data.memory_usage_pct == 50.0
    assert data.memory_total_mb == 100.0

    # 3750X IOS env format
    parse_show_env(
        """
FAN is OK
TEMPERATURE is OK
Temperature Value: 39 Degree Celsius
POWER is OK
""",
        data,
    )
    assert data.temperature_c == 39.0
    assert data.fan_status == "OK"
    assert data.psu_status == "OK"


if __name__ == "__main__":
    test_interface_helpers()
    test_catalyst_3850_ios_xe_parsers()
    test_catalyst_3750x_ios_parsers()
    print("All Cisco Catalyst 3850 / 3750X / 3650 parser tests PASSED!")
