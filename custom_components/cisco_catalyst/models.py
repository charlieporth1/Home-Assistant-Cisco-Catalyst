"""Data models for Cisco Catalyst switches."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PortData:
    """Represents a single switch port."""

    name: str  # Short name, e.g., Gi1/0/1
    full_name: str = ""  # Full name, e.g., GigabitEthernet1/0/1
    description: str = ""
    status: str = "unknown"  # connected, notconnect, disabled, err-disabled, up, down
    admin_up: bool = True
    oper_up: bool = False
    vlan: str = "1"
    duplex: str = "auto"
    speed: str = "auto"
    port_type: str = ""
    rx_bps: float = 0.0
    tx_bps: float = 0.0
    poe_capable: bool = False
    poe_admin: str = "unknown"  # auto, static, off/never
    poe_oper: str = "off"  # on, off, faulty, power-deny
    poe_watts: float = 0.0
    poe_max_watts: float = 0.0
    poe_device: str = ""
    poe_class: str = ""
    if_index: int | None = None
    poe_group_index: int | None = None
    poe_port_index: int | None = None

    @property
    def rx_mbps(self) -> float:
        """Receive bandwidth in Mbps."""
        return round(self.rx_bps / 1_000_000, 3)

    @property
    def tx_mbps(self) -> float:
        """Transmit bandwidth in Mbps."""
        return round(self.tx_bps / 1_000_000, 3)

    @property
    def total_mbps(self) -> float:
        """Total bandwidth (RX + TX) in Mbps."""
        return round((self.rx_bps + self.tx_bps) / 1_000_000, 3)

    @property
    def poe_enabled(self) -> bool:
        """Whether PoE admin state is enabled."""
        return self.poe_admin.lower() in ("auto", "static", "on", "true")

    @property
    def safe_id(self) -> str:
        """Return a Home Assistant entity-safe port slug."""
        return self.name.lower().replace("/", "_").replace(".", "_").replace(" ", "_")

    def to_dict(self) -> dict[str, Any]:
        """Serialize port data for attributes and frontend card."""
        return {
            "name": self.name,
            "full_name": self.full_name or self.name,
            "safe_id": self.safe_id,
            "description": self.description,
            "status": self.status,
            "admin_up": self.admin_up,
            "oper_up": self.oper_up,
            "vlan": self.vlan,
            "duplex": self.duplex,
            "speed": self.speed,
            "port_type": self.port_type,
            "rx_mbps": self.rx_mbps,
            "tx_mbps": self.tx_mbps,
            "total_mbps": self.total_mbps,
            "poe_capable": self.poe_capable,
            "poe_enabled": self.poe_enabled,
            "poe_admin": self.poe_admin,
            "poe_oper": self.poe_oper,
            "poe_watts": round(self.poe_watts, 1),
            "poe_max_watts": round(self.poe_max_watts, 1),
            "poe_device": self.poe_device,
            "poe_class": self.poe_class,
        }


@dataclass
class SwitchSettings:
    """Switch configuration and management settings."""

    hostname: str = ""
    domain_name: str = ""
    management_ip: str = ""
    default_gateway: str = ""
    stp_mode: str = ""
    snmp_location: str = ""
    snmp_contact: str = ""
    ssh_version: str = ""
    ntp_servers: list[str] = field(default_factory=list)
    dns_servers: list[str] = field(default_factory=list)
    vlans: list[dict[str, str]] = field(default_factory=list)
    software_image: str = ""
    protocol: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize settings for HA entity attributes."""
        return {
            "hostname": self.hostname,
            "domain_name": self.domain_name,
            "management_ip": self.management_ip,
            "default_gateway": self.default_gateway,
            "stp_mode": self.stp_mode,
            "snmp_location": self.snmp_location,
            "snmp_contact": self.snmp_contact,
            "ssh_version": self.ssh_version,
            "ntp_servers": self.ntp_servers,
            "dns_servers": self.dns_servers,
            "vlans": self.vlans,
            "vlan_count": len(self.vlans),
            "software_image": self.software_image,
            "protocol": self.protocol,
        }


@dataclass
class SwitchData:
    """Aggregated state of a Cisco Catalyst switch."""

    hostname: str = "Cisco Catalyst"
    model: str = "Catalyst"
    ios_version: str = "Unknown"
    serial_number: str = ""
    uptime_str: str = ""
    uptime_seconds: int = 0

    # Resources
    cpu_5sec: float = 0.0
    cpu_1min: float = 0.0
    cpu_5min: float = 0.0

    memory_total_mb: float = 0.0
    memory_used_mb: float = 0.0
    memory_free_mb: float = 0.0
    memory_usage_pct: float = 0.0

    disk_total_mb: float = 0.0
    disk_used_mb: float = 0.0
    disk_free_mb: float = 0.0
    disk_usage_pct: float = 0.0

    # Power / PoE
    poe_budget_watts: float = 0.0
    poe_used_watts: float = 0.0
    poe_remaining_watts: float = 0.0
    poe_utilization_pct: float = 0.0

    # Environment
    temperature_c: float | None = None
    fan_status: str = "OK"
    psu_status: str = "OK"

    # Ports & Bandwidth
    ports: dict[str, PortData] = field(default_factory=dict)
    total_rx_bps: float = 0.0
    total_tx_bps: float = 0.0

    # Settings
    settings: SwitchSettings = field(default_factory=SwitchSettings)

    @property
    def total_rx_mbps(self) -> float:
        """Total switch RX bandwidth in Mbps."""
        return round(self.total_rx_bps / 1_000_000, 3)

    @property
    def total_tx_mbps(self) -> float:
        """Total switch TX bandwidth in Mbps."""
        return round(self.total_tx_bps / 1_000_000, 3)

    @property
    def total_bandwidth_mbps(self) -> float:
        """Total switch bandwidth (RX + TX) in Mbps."""
        return round((self.total_rx_bps + self.total_tx_bps) / 1_000_000, 3)

    @property
    def active_ports_count(self) -> int:
        """Number of operationally up ports."""
        return sum(1 for p in self.ports.values() if p.oper_up)

    @property
    def disabled_ports_count(self) -> int:
        """Number of administratively disabled ports."""
        return sum(1 for p in self.ports.values() if not p.admin_up)

    @property
    def poe_active_ports_count(self) -> int:
        """Number of ports actively delivering PoE power."""
        return sum(1 for p in self.ports.values() if p.poe_oper.lower() == "on")
