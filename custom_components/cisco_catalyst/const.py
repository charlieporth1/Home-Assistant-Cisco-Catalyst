"""Constants for the Cisco Catalyst integration."""

from __future__ import annotations

DOMAIN = "cisco_catalyst"

# Platforms
PLATFORMS = ["sensor", "switch", "button"]

# Protocols
PROTOCOL_SSH = "ssh"
PROTOCOL_TELNET = "telnet"
PROTOCOL_SNMP = "snmp"

PROTOCOLS = [PROTOCOL_SSH, PROTOCOL_TELNET, PROTOCOL_SNMP]

# Config keys
CONF_PROTOCOL = "protocol"
CONF_HOST = "host"
CONF_PORT = "port"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_ENABLE_SECRET = "enable_secret"
CONF_SNMP_VERSION = "snmp_version"
CONF_SNMP_COMMUNITY_READ = "snmp_community_read"
CONF_SNMP_COMMUNITY_WRITE = "snmp_community_write"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_INCLUDE_PORT_SENSORS = "include_port_sensors"
CONF_AUTO_SAVE_CONFIG = "auto_save_config"
CONF_NAME = "name"

# Defaults
DEFAULT_SSH_PORT = 22
DEFAULT_TELNET_PORT = 23
DEFAULT_SNMP_PORT = 161
DEFAULT_SCAN_INTERVAL = 30
DEFAULT_SNMP_VERSION = "2c"
DEFAULT_SNMP_COMMUNITY_READ = "public"
DEFAULT_SNMP_COMMUNITY_WRITE = "private"
DEFAULT_TIMEOUT = 15

# PoE modes
POE_MODE_AUTO = "auto"
POE_MODE_STATIC = "static"
POE_MODE_NEVER = "never"

# Services
SERVICE_REBOOT = "reboot_switch"
SERVICE_SAVE_CONFIG = "save_config"
SERVICE_SET_POE_MODE = "set_poe_mode"
SERVICE_POWER_CYCLE_POE = "power_cycle_poe"
SERVICE_RUN_COMMAND = "run_command"
SERVICE_GENERATE_DASHBOARD = "generate_dashboard"

# Frontend card static URL
FRONTEND_SCRIPT_URL = f"/{DOMAIN}/cisco-catalyst-card.js"
