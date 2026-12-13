"""Client implementations for Cisco Catalyst switches (SSH, Telnet, SNMP)."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from abc import ABC, abstractmethod
from typing import Any

from .const import (
    DEFAULT_SNMP_COMMUNITY_READ,
    DEFAULT_SNMP_COMMUNITY_WRITE,
    DEFAULT_SNMP_PORT,
    DEFAULT_SSH_PORT,
    DEFAULT_TELNET_PORT,
    DEFAULT_TIMEOUT,
    POE_MODE_AUTO,
    POE_MODE_NEVER,
    PROTOCOL_SNMP,
    PROTOCOL_SSH,
    PROTOCOL_TELNET,
)
from .models import PortData, SwitchData
from .parsers import (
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

_LOGGER = logging.getLogger(__name__)

PROMPT_RE = re.compile(r"[\r\n]?[\w\-\.\(\)/:]+[>#]\s*$")


class CiscoCatalystError(Exception):
    """Base exception for Cisco Catalyst client errors."""


class CiscoAuthError(CiscoCatalystError):
    """Authentication failed."""


class CiscoConnectionError(CiscoCatalystError):
    """Unable to connect to switch."""


class CiscoCatalystClient(ABC):
    """Abstract base client for Cisco Catalyst switches."""

    def __init__(self, host: str, port: int, timeout: int = DEFAULT_TIMEOUT) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._lock = asyncio.Lock()

    @abstractmethod
    async def test_connection(self) -> SwitchData:
        """Test connectivity and return basic switch info."""

    @abstractmethod
    async def fetch_all(self) -> SwitchData:
        """Poll all switch metrics, ports, power, bandwidth, and settings."""

    @abstractmethod
    async def set_port_state(self, port_name: str, enabled: bool, save_config: bool = False) -> None:
        """Enable (no shutdown) or disable (shutdown) a switch port."""

    @abstractmethod
    async def set_poe_mode(self, port_name: str, mode: str, save_config: bool = False) -> None:
        """Set PoE mode ('auto', 'static', 'never') on a switch port."""

    @abstractmethod
    async def power_cycle_poe(self, port_name: str, delay: float = 3.0) -> None:
        """Power cycle PoE on a switch port."""

    @abstractmethod
    async def save_config(self) -> str:
        """Save running configuration to startup configuration."""

    @abstractmethod
    async def reboot(self, save_config: bool = True) -> str:
        """Reboot the Cisco Catalyst switch."""

    async def run_command(self, command: str) -> str:
        """Execute an arbitrary show/exec command (CLI protocols only)."""
        raise CiscoCatalystError("Raw CLI commands are only supported on SSH and Telnet.")

    async def close(self) -> None:
        """Close any persistent resources."""


class _BaseCLIClient(CiscoCatalystClient):
    """Shared CLI command execution and parsing for SSH and Telnet."""

    protocol_name: str = PROTOCOL_SSH

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        enable_secret: str = "",
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        super().__init__(host=host, port=port, timeout=timeout)
        self.username = username
        self.password = password
        self.enable_secret = enable_secret

    @abstractmethod
    async def _run_session_commands(
        self,
        commands: list[str],
        config_mode: bool = False,
        handle_reload: bool = False,
    ) -> dict[str, str]:
        """Run a batch of commands in a single CLI session and return {cmd: output}."""

    async def test_connection(self) -> SwitchData:
        """Verify credentials and return switch version info."""
        async with self._lock:
            outputs = await self._run_session_commands(["show version"])
        data = SwitchData()
        parse_show_version(outputs.get("show version", ""), data)
        data.settings.protocol = self.protocol_name
        if not data.hostname or data.hostname == "Cisco Catalyst":
            data.hostname = self.host
        return data

    async def fetch_all(self) -> SwitchData:
        """Collect all stats, ports, PoE, bandwidth, resources, and settings in one CLI session."""
        commands = [
            "show version",
            "show processes cpu",
            "show processes memory platform sorted | include System memory",
            "show memory statistics",
            "dir flash:",
            "show env all",
            "show interfaces status",
            "show interfaces | include line protocol|input rate|output rate|Description",
            "show power inline",
            "show vlan brief",
            "show ip interface brief | include Vlan",
            "show running-config | include ^hostname|^ip domain|^ip default-gateway|^ip name-server|^ntp server|^snmp-server location|^snmp-server contact|^spanning-tree mode|^ip ssh version",
        ]
        async with self._lock:
            outputs = await self._run_session_commands(commands)

        data = SwitchData()
        data.settings.protocol = self.protocol_name

        parse_show_version(outputs.get("show version", ""), data)
        parse_show_processes_cpu(outputs.get("show processes cpu", ""), data)

        # Try IOS-XE platform memory first, fall back to IOS memory statistics
        xe_mem = outputs.get("show processes memory platform sorted | include System memory", "")
        if "System memory:" in xe_mem:
            parse_memory(xe_mem, data)
        else:
            parse_memory(outputs.get("show memory statistics", ""), data)

        parse_dir_flash(outputs.get("dir flash:", ""), data)
        parse_show_env(outputs.get("show env all", ""), data)
        parse_show_interfaces_status(outputs.get("show interfaces status", ""), data)
        parse_show_interfaces_rates(
            outputs.get("show interfaces | include line protocol|input rate|output rate|Description", ""),
            data,
        )
        parse_show_power_inline(outputs.get("show power inline", ""), data)
        parse_show_vlan_brief(outputs.get("show vlan brief", ""), data.settings)
        parse_settings_from_config(
            outputs.get(
                "show running-config | include ^hostname|^ip domain|^ip default-gateway|^ip name-server|^ntp server|^snmp-server location|^snmp-server contact|^spanning-tree mode|^ip ssh version",
                "",
            ),
            outputs.get("show ip interface brief | include Vlan", ""),
            data.settings,
        )

        if not data.settings.hostname:
            data.settings.hostname = data.hostname
        if not data.settings.management_ip:
            data.settings.management_ip = self.host

        return data

    async def set_port_state(self, port_name: str, enabled: bool, save_config: bool = False) -> None:
        """Toggle a switch port up (no shutdown) or down (shutdown)."""
        iface = expand_interface_name(port_name)
        cmds = [
            f"interface {iface}",
            "no shutdown" if enabled else "shutdown",
            "exit",
        ]
        async with self._lock:
            await self._run_session_commands(cmds, config_mode=True)
            if save_config:
                await self._run_session_commands(["write memory"])

    async def set_poe_mode(self, port_name: str, mode: str, save_config: bool = False) -> None:
        """Set PoE mode on a port (auto, static, never)."""
        iface = expand_interface_name(port_name)
        mode_clean = mode.lower()
        if mode_clean not in (POE_MODE_AUTO, "static", POE_MODE_NEVER):
            raise CiscoCatalystError(f"Unsupported PoE mode: {mode}")
        cmds = [
            f"interface {iface}",
            f"power inline {mode_clean}",
            "exit",
        ]
        async with self._lock:
            await self._run_session_commands(cmds, config_mode=True)
            if save_config:
                await self._run_session_commands(["write memory"])

    async def power_cycle_poe(self, port_name: str, delay: float = 3.0) -> None:
        """Turn PoE off, wait, then turn PoE back on."""
        await self.set_poe_mode(port_name, POE_MODE_NEVER, save_config=False)
        await asyncio.sleep(delay)
        await self.set_poe_mode(port_name, POE_MODE_AUTO, save_config=False)

    async def save_config(self) -> str:
        """Run 'write memory' on the switch."""
        async with self._lock:
            outputs = await self._run_session_commands(["write memory"])
        return outputs.get("write memory", "Configuration saved.")

    async def reboot(self, save_config: bool = True) -> str:
        """Reboot the switch via CLI 'reload'."""
        cmds = ["write memory", "reload"] if save_config else ["reload"]
        async with self._lock:
            outputs = await self._run_session_commands(cmds, handle_reload=True)
        return outputs.get("reload", "Reload initiated.")

    async def run_command(self, command: str) -> str:
        """Execute a single CLI command."""
        async with self._lock:
            outputs = await self._run_session_commands([command])
        return outputs.get(command, "")


class CiscoSSHClient(_BaseCLIClient):
    """SSH client for Cisco Catalyst 3850, 3750X, and 3650 using Paramiko."""

    protocol_name = PROTOCOL_SSH

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_SSH_PORT,
        username: str = "",
        password: str = "",
        enable_secret: str = "",
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        super().__init__(
            host=host,
            port=port,
            username=username,
            password=password,
            enable_secret=enable_secret,
            timeout=timeout,
        )

    def _read_until_prompt(self, channel: Any, timeout: float | None = None) -> str:
        """Read from interactive Paramiko shell channel until a Cisco prompt appears."""
        deadline = time.monotonic() + (timeout or self.timeout)
        buf = ""
        while time.monotonic() < deadline:
            if channel.recv_ready():
                chunk = channel.recv(65535).decode("utf-8", errors="ignore")
                buf += chunk
                if "--More--" in buf:
                    channel.send(" ")
                    buf = buf.replace("--More--", "")
                if PROMPT_RE.search(buf):
                    break
            else:
                time.sleep(0.05)
        return buf

    def _sync_run_session(
        self,
        commands: list[str],
        config_mode: bool = False,
        handle_reload: bool = False,
    ) -> dict[str, str]:
        """Run CLI commands synchronously inside Paramiko."""
        import paramiko

        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        # Support legacy SSH algorithms commonly used on Catalyst 3750X / older IOS
        disabled_algorithms: dict[str, list[str]] = {}
        try:
            ssh.connect(
                hostname=self.host,
                port=self.port,
                username=self.username,
                password=self.password,
                timeout=self.timeout,
                look_for_keys=False,
                allow_agent=False,
                disabled_algorithms=disabled_algorithms,
            )
        except paramiko.AuthenticationException as err:
            raise CiscoAuthError(f"SSH authentication failed for {self.host}: {err}") from err
        except Exception as err:
            raise CiscoConnectionError(f"SSH connection failed for {self.host}:{self.port}: {err}") from err

        results: dict[str, str] = {}
        try:
            channel = ssh.invoke_shell(width=512, height=1000)
            channel.settimeout(self.timeout)
            initial = self._read_until_prompt(channel)

            # Enter privileged EXEC mode if needed
            if initial.rstrip().endswith(">"):
                channel.send("enable\n")
                time.sleep(0.2)
                buf = ""
                deadline = time.monotonic() + self.timeout
                while time.monotonic() < deadline:
                    if channel.recv_ready():
                        buf += channel.recv(4096).decode("utf-8", errors="ignore")
                        if "Password:" in buf or "password:" in buf:
                            channel.send(f"{self.enable_secret or self.password}\n")
                            self._read_until_prompt(channel)
                            break
                        if PROMPT_RE.search(buf):
                            break
                    else:
                        time.sleep(0.05)

            # Disable paging
            channel.send("terminal length 0\n")
            self._read_until_prompt(channel)
            channel.send("terminal width 512\n")
            self._read_until_prompt(channel)

            if config_mode:
                channel.send("configure terminal\n")
                self._read_until_prompt(channel)

            for cmd in commands:
                if handle_reload and cmd.strip().lower().startswith("reload"):
                    channel.send("reload\n")
                    time.sleep(0.5)
                    out = ""
                    deadline = time.monotonic() + 5.0
                    while time.monotonic() < deadline:
                        if channel.recv_ready():
                            chunk = channel.recv(4096).decode("utf-8", errors="ignore")
                            out += chunk
                            if "Save?" in chunk or "[yes/no]" in chunk:
                                channel.send("no\n")
                            elif "[confirm]" in chunk or "Proceed with reload?" in chunk:
                                channel.send("\n")
                                break
                        else:
                            time.sleep(0.1)
                    results[cmd] = out
                    break

                channel.send(f"{cmd}\n")
                raw = self._read_until_prompt(channel)
                # Strip echoed command and trailing prompt line
                lines = raw.replace("\r\n", "\n").replace("\r", "\n").splitlines()
                if lines and cmd.strip() in lines[0]:
                    lines = lines[1:]
                if lines and PROMPT_RE.search(lines[-1]):
                    lines = lines[:-1]
                results[cmd] = "\n".join(lines).strip()

            if config_mode:
                channel.send("end\n")
                self._read_until_prompt(channel)
        finally:
            ssh.close()

        return results

    async def _run_session_commands(
        self,
        commands: list[str],
        config_mode: bool = False,
        handle_reload: bool = False,
    ) -> dict[str, str]:
        return await asyncio.to_thread(
            self._sync_run_session, commands, config_mode, handle_reload
        )


class CiscoTelnetClient(_BaseCLIClient):
    """Pure-asyncio Telnet client for Cisco Catalyst 3850, 3750X, and 3650."""

    protocol_name = PROTOCOL_TELNET

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_TELNET_PORT,
        username: str = "",
        password: str = "",
        enable_secret: str = "",
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        super().__init__(
            host=host,
            port=port,
            username=username,
            password=password,
            enable_secret=enable_secret,
            timeout=timeout,
        )

    @staticmethod
    def _strip_iac(data: bytes, writer: asyncio.StreamWriter) -> bytes:
        """Process Telnet IAC negotiation bytes (refuse WILL/DO options) and return clean text bytes."""
        IAC = 255
        DONT = 254
        DO = 253
        WONT = 252
        WILL = 251
        SB = 250
        SE = 240

        out = bytearray()
        i = 0
        n = len(data)
        while i < n:
            if data[i] == IAC and i + 1 < n:
                cmd = data[i + 1]
                if cmd == IAC:
                    out.append(IAC)
                    i += 2
                elif cmd in (DO, DONT, WILL, WONT) and i + 2 < n:
                    opt = data[i + 2]
                    if cmd == DO:
                        writer.write(bytes([IAC, WONT, opt]))
                    elif cmd == WILL:
                        writer.write(bytes([IAC, DONT, opt]))
                    i += 3
                elif cmd == SB:
                    # Skip subnegotiation until IAC SE
                    i += 2
                    while i + 1 < n and not (data[i] == IAC and data[i + 1] == SE):
                        i += 1
                    i += 2
                else:
                    i += 2
            else:
                out.append(data[i])
                i += 1
        return bytes(out)

    async def _read_until(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        patterns: list[re.Pattern[str]],
        timeout: float | None = None,
    ) -> str:
        """Read from Telnet stream until any regex pattern matches."""
        deadline = time.monotonic() + (timeout or self.timeout)
        buf = ""
        while time.monotonic() < deadline:
            remaining = max(0.1, deadline - time.monotonic())
            try:
                chunk = await asyncio.wait_for(reader.read(4096), timeout=remaining)
            except asyncio.TimeoutError:
                break
            if not chunk:
                break
            clean = self._strip_iac(chunk, writer).decode("utf-8", errors="ignore")
            await writer.drain()
            buf += clean
            if "--More--" in buf:
                writer.write(b" ")
                await writer.drain()
                buf = buf.replace("--More--", "")
            if any(p.search(buf) for p in patterns):
                break
        return buf

    async def _run_session_commands(
        self,
        commands: list[str],
        config_mode: bool = False,
        handle_reload: bool = False,
    ) -> dict[str, str]:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=self.timeout,
            )
        except Exception as err:
            raise CiscoConnectionError(
                f"Telnet connection failed for {self.host}:{self.port}: {err}"
            ) from err

        results: dict[str, str] = {}
        login_re = re.compile(r"(Username|Login):", re.IGNORECASE)
        pass_re = re.compile(r"Password:", re.IGNORECASE)
        fail_re = re.compile(r"(Authentication failed|Bad passwords|Login invalid)", re.IGNORECASE)

        try:
            # Login handshake
            banner = await self._read_until(reader, writer, [login_re, pass_re, PROMPT_RE])
            if login_re.search(banner):
                writer.write(f"{self.username}\r\n".encode())
                await writer.drain()
                banner = await self._read_until(reader, writer, [pass_re, PROMPT_RE])
            if pass_re.search(banner):
                writer.write(f"{self.password}\r\n".encode())
                await writer.drain()
                banner = await self._read_until(reader, writer, [PROMPT_RE, login_re, pass_re, fail_re])

            if fail_re.search(banner) or (login_re.search(banner) and not PROMPT_RE.search(banner)):
                raise CiscoAuthError(f"Telnet authentication failed for {self.host}")

            # Enable mode
            if banner.rstrip().endswith(">"):
                writer.write(b"enable\r\n")
                await writer.drain()
                en_out = await self._read_until(reader, writer, [pass_re, PROMPT_RE])
                if pass_re.search(en_out):
                    writer.write(f"{self.enable_secret or self.password}\r\n".encode())
                    await writer.drain()
                    await self._read_until(reader, writer, [PROMPT_RE])

            # Disable paging
            writer.write(b"terminal length 0\r\n")
            await writer.drain()
            await self._read_until(reader, writer, [PROMPT_RE])

            writer.write(b"terminal width 512\r\n")
            await writer.drain()
            await self._read_until(reader, writer, [PROMPT_RE])

            if config_mode:
                writer.write(b"configure terminal\r\n")
                await writer.drain()
                await self._read_until(reader, writer, [PROMPT_RE])

            confirm_re = re.compile(r"(\[confirm\]|Proceed with reload|\[yes/no\]|Save\?)", re.IGNORECASE)

            for cmd in commands:
                if handle_reload and cmd.strip().lower().startswith("reload"):
                    writer.write(b"reload\r\n")
                    await writer.drain()
                    out = await self._read_until(reader, writer, [confirm_re], timeout=5.0)
                    if "Save?" in out or "[yes/no]" in out:
                        writer.write(b"no\r\n")
                        await writer.drain()
                        out += await self._read_until(reader, writer, [confirm_re], timeout=5.0)
                    writer.write(b"\r\n")
                    await writer.drain()
                    results[cmd] = out
                    break

                writer.write(f"{cmd}\r\n".encode())
                await writer.drain()
                raw = await self._read_until(reader, writer, [PROMPT_RE])
                lines = raw.replace("\r\n", "\n").replace("\r", "\n").splitlines()
                if lines and cmd.strip() in lines[0]:
                    lines = lines[1:]
                if lines and PROMPT_RE.search(lines[-1]):
                    lines = lines[:-1]
                results[cmd] = "\n".join(lines).strip()

            if config_mode:
                writer.write(b"end\r\n")
                await writer.drain()
                await self._read_until(reader, writer, [PROMPT_RE])
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:  # noqa: BLE001
                pass

        return results


class CiscoSNMPClient(CiscoCatalystClient):
    """SNMPv2c client for Cisco Catalyst 3850, 3750X, and 3650 using pysnmp."""

    # Standard + Cisco OIDs
    OID_SYS_DESCR = "1.3.6.1.2.1.1.1.0"
    OID_SYS_UPTIME = "1.3.6.1.2.1.1.3.0"
    OID_SYS_CONTACT = "1.3.6.1.2.1.1.4.0"
    OID_SYS_NAME = "1.3.6.1.2.1.1.5.0"
    OID_SYS_LOCATION = "1.3.6.1.2.1.1.6.0"

    OID_IF_ADMIN_STATUS = "1.3.6.1.2.1.2.2.1.7"
    OID_IF_OPER_STATUS = "1.3.6.1.2.1.2.2.1.8"
    OID_IF_NAME = "1.3.6.1.2.1.31.1.1.1.1"
    OID_IF_HC_IN_OCTETS = "1.3.6.1.2.1.31.1.1.1.6"
    OID_IF_HC_OUT_OCTETS = "1.3.6.1.2.1.31.1.1.1.10"
    OID_IF_HIGH_SPEED = "1.3.6.1.2.1.31.1.1.1.15"
    OID_IF_ALIAS = "1.3.6.1.2.1.31.1.1.1.18"

    OID_POE_PORT_ADMIN = "1.3.6.1.2.1.105.1.1.1.3"
    OID_POE_PORT_DETECT = "1.3.6.1.2.1.105.1.1.1.6"
    OID_POE_MAIN_BUDGET = "1.3.6.1.2.1.105.1.3.1.1.2"
    OID_POE_MAIN_USED = "1.3.6.1.2.1.105.1.3.1.1.4"
    OID_CISCO_POE_WATTS = "1.3.6.1.4.1.9.9.402.1.2.1.9"

    OID_CPU_5SEC = "1.3.6.1.4.1.9.9.109.1.1.1.1.6"
    OID_CPU_1MIN = "1.3.6.1.4.1.9.9.109.1.1.1.1.7"
    OID_CPU_5MIN = "1.3.6.1.4.1.9.9.109.1.1.1.1.8"

    OID_MEM_USED = "1.3.6.1.4.1.9.9.48.1.1.1.5"
    OID_MEM_FREE = "1.3.6.1.4.1.9.9.48.1.1.1.6"

    OID_FLASH_SIZE = "1.3.6.1.4.1.9.9.10.1.1.4.1.1.4"
    OID_FLASH_FREE = "1.3.6.1.4.1.9.9.10.1.1.4.1.1.5"

    OID_ENV_TEMP = "1.3.6.1.4.1.9.9.13.1.3.1.3"
    OID_ENT_MODEL = "1.3.6.1.2.1.47.1.1.1.1.13"
    OID_ENT_SERIAL = "1.3.6.1.2.1.47.1.1.1.1.11"

    OID_SYS_RELOAD = "1.3.6.1.4.1.9.2.9.9.0"
    OID_WRITE_MEM = "1.3.6.1.4.1.9.2.1.54.0"

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_SNMP_PORT,
        community_read: str = DEFAULT_SNMP_COMMUNITY_READ,
        community_write: str = DEFAULT_SNMP_COMMUNITY_WRITE,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        super().__init__(host=host, port=port, timeout=timeout)
        self.community_read = community_read
        self.community_write = community_write
        self._prev_octets: dict[int, tuple[float, int, int]] = {}
        self._port_index_map: dict[str, PortData] = {}

    async def _snmp_get(self, oids: list[str]) -> dict[str, Any]:
        from pysnmp.hlapi.v3arch.asyncio import (
            CommunityData,
            ContextData,
            ObjectIdentity,
            ObjectType,
            SnmpEngine,
            UdpTransportTarget,
            get_cmd,
        )

        engine = SnmpEngine()
        try:
            target = await UdpTransportTarget.create(
                (self.host, self.port), timeout=min(self.timeout, 5), retries=1
            )
            error_indication, error_status, _, var_binds = await get_cmd(
                engine,
                CommunityData(self.community_read, mpModel=1),
                target,
                ContextData(),
                *[ObjectType(ObjectIdentity(oid)) for oid in oids],
            )
            if error_indication:
                raise CiscoConnectionError(f"SNMP GET failed for {self.host}: {error_indication}")
            if error_status:
                raise CiscoCatalystError(f"SNMP error status: {error_status.prettyPrint()}")
            return {str(k): v for k, v in var_binds}
        finally:
            engine.close_dispatcher()

    async def _snmp_walk(self, base_oid: str) -> dict[str, Any]:
        from pysnmp.hlapi.v3arch.asyncio import (
            CommunityData,
            ContextData,
            ObjectIdentity,
            ObjectType,
            SnmpEngine,
            UdpTransportTarget,
            bulk_walk_cmd,
        )

        engine = SnmpEngine()
        results: dict[str, Any] = {}
        try:
            target = await UdpTransportTarget.create(
                (self.host, self.port), timeout=min(self.timeout, 5), retries=1
            )
            async for error_indication, error_status, _, var_binds in bulk_walk_cmd(
                engine,
                CommunityData(self.community_read, mpModel=1),
                target,
                ContextData(),
                0,
                25,
                ObjectType(ObjectIdentity(base_oid)),
                lexicographicMode=False,
            ):
                if error_indication or error_status:
                    break
                for k, v in var_binds:
                    oid_str = str(k)
                    if oid_str.startswith(base_oid + "."):
                        suffix = oid_str[len(base_oid) + 1 :]
                        results[suffix] = v
        finally:
            engine.close_dispatcher()
        return results

    async def _snmp_set(self, oid: str, value: Any) -> None:
        from pysnmp.hlapi.v3arch.asyncio import (
            CommunityData,
            ContextData,
            ObjectIdentity,
            ObjectType,
            SnmpEngine,
            UdpTransportTarget,
            set_cmd,
        )

        if not self.community_write:
            raise CiscoCatalystError("SNMP write community is required for write operations.")

        engine = SnmpEngine()
        try:
            target = await UdpTransportTarget.create(
                (self.host, self.port), timeout=min(self.timeout, 5), retries=1
            )
            error_indication, error_status, _, _ = await set_cmd(
                engine,
                CommunityData(self.community_write, mpModel=1),
                target,
                ContextData(),
                ObjectType(ObjectIdentity(oid), value),
            )
            if error_indication:
                raise CiscoConnectionError(f"SNMP SET failed for {self.host}: {error_indication}")
            if error_status:
                raise CiscoCatalystError(f"SNMP SET error: {error_status.prettyPrint()}")
        finally:
            engine.close_dispatcher()

    async def test_connection(self) -> SwitchData:
        async with self._lock:
            res = await self._snmp_get(
                [self.OID_SYS_NAME, self.OID_SYS_DESCR, self.OID_SYS_UPTIME]
            )
        data = SwitchData()
        data.hostname = str(res.get(self.OID_SYS_NAME, self.host))
        descr = str(res.get(self.OID_SYS_DESCR, ""))
        ver_match = re.search(r"Version\s+([\w\.\(\)\-]+)", descr)
        if ver_match:
            data.ios_version = ver_match.group(1)
        data.settings.protocol = PROTOCOL_SNMP
        return data

    async def fetch_all(self) -> SwitchData:
        async with self._lock:
            sys_info = await self._snmp_get(
                [
                    self.OID_SYS_DESCR,
                    self.OID_SYS_UPTIME,
                    self.OID_SYS_CONTACT,
                    self.OID_SYS_NAME,
                    self.OID_SYS_LOCATION,
                ]
            )
            if_names = await self._snmp_walk(self.OID_IF_NAME)
            if_aliases = await self._snmp_walk(self.OID_IF_ALIAS)
            if_admin = await self._snmp_walk(self.OID_IF_ADMIN_STATUS)
            if_oper = await self._snmp_walk(self.OID_IF_OPER_STATUS)
            if_speed = await self._snmp_walk(self.OID_IF_HIGH_SPEED)
            if_in = await self._snmp_walk(self.OID_IF_HC_IN_OCTETS)
            if_out = await self._snmp_walk(self.OID_IF_HC_OUT_OCTETS)

            poe_budget = await self._snmp_walk(self.OID_POE_MAIN_BUDGET)
            poe_used = await self._snmp_walk(self.OID_POE_MAIN_USED)
            poe_admin = await self._snmp_walk(self.OID_POE_PORT_ADMIN)
            poe_detect = await self._snmp_walk(self.OID_POE_PORT_DETECT)
            poe_mw = await self._snmp_walk(self.OID_CISCO_POE_WATTS)

            cpu_5s = await self._snmp_walk(self.OID_CPU_5SEC)
            cpu_1m = await self._snmp_walk(self.OID_CPU_1MIN)
            cpu_5m = await self._snmp_walk(self.OID_CPU_5MIN)
            mem_used = await self._snmp_walk(self.OID_MEM_USED)
            mem_free = await self._snmp_walk(self.OID_MEM_FREE)
            flash_size = await self._snmp_walk(self.OID_FLASH_SIZE)
            flash_free = await self._snmp_walk(self.OID_FLASH_FREE)
            temps = await self._snmp_walk(self.OID_ENV_TEMP)
            models = await self._snmp_walk(self.OID_ENT_MODEL)
            serials = await self._snmp_walk(self.OID_ENT_SERIAL)

        data = SwitchData()
        data.hostname = str(sys_info.get(self.OID_SYS_NAME, self.host))
        data.settings.hostname = data.hostname
        data.settings.protocol = PROTOCOL_SNMP
        data.settings.management_ip = self.host
        data.settings.snmp_contact = str(sys_info.get(self.OID_SYS_CONTACT, ""))
        data.settings.snmp_location = str(sys_info.get(self.OID_SYS_LOCATION, ""))

        descr = str(sys_info.get(self.OID_SYS_DESCR, ""))
        ver_match = re.search(r"Version\s+([\w\.\(\)\-]+)", descr)
        if ver_match:
            data.ios_version = ver_match.group(1)

        try:
            ticks = int(sys_info.get(self.OID_SYS_UPTIME, 0))
            data.uptime_seconds = ticks // 100
            days, rem = divmod(data.uptime_seconds, 86400)
            hours, rem = divmod(rem, 3600)
            mins, _ = divmod(rem, 60)
            data.uptime_str = f"{days}d {hours}h {mins}m"
        except (ValueError, TypeError):
            pass

        for val in models.values():
            s = str(val).strip()
            if s.startswith(("WS-C", "C3", "C9")):
                data.model = s
                break

        for val in serials.values():
            s = str(val).strip()
            if len(s) >= 8:
                data.serial_number = s
                break

        # CPU
        if cpu_5s:
            data.cpu_5sec = float(int(next(iter(cpu_5s.values()))))
        if cpu_1m:
            data.cpu_1min = float(int(next(iter(cpu_1m.values()))))
        if cpu_5m:
            data.cpu_5min = float(int(next(iter(cpu_5m.values()))))

        # Memory (Processor pool = index 1)
        if mem_used and mem_free:
            used_b = float(int(mem_used.get("1", next(iter(mem_used.values())))))
            free_b = float(int(mem_free.get("1", next(iter(mem_free.values())))))
            total_b = used_b + free_b
            if total_b > 0:
                data.memory_total_mb = round(total_b / (1024 * 1024), 1)
                data.memory_used_mb = round(used_b / (1024 * 1024), 1)
                data.memory_free_mb = round(free_b / (1024 * 1024), 1)
                data.memory_usage_pct = round((used_b / total_b) * 100, 1)

        # Flash/Disk
        if flash_size and flash_free:
            total_f = float(sum(int(v) for v in flash_size.values()))
            free_f = float(sum(int(v) for v in flash_free.values()))
            used_f = max(0.0, total_f - free_f)
            if total_f > 0:
                data.disk_total_mb = round(total_f / (1024 * 1024), 1)
                data.disk_free_mb = round(free_f / (1024 * 1024), 1)
                data.disk_used_mb = round(used_f / (1024 * 1024), 1)
                data.disk_usage_pct = round((used_f / total_f) * 100, 1)

        # Temperature
        if temps:
            try:
                data.temperature_c = float(int(next(iter(temps.values()))))
            except (ValueError, TypeError):
                pass

        # PoE totals
        if poe_budget:
            data.poe_budget_watts = round(float(sum(int(v) for v in poe_budget.values())), 1)
        if poe_used:
            data.poe_used_watts = round(float(sum(int(v) for v in poe_used.values())), 1)
        data.poe_remaining_watts = round(max(0.0, data.poe_budget_watts - data.poe_used_watts), 1)
        if data.poe_budget_watts > 0:
            data.poe_utilization_pct = round(
                (data.poe_used_watts / data.poe_budget_watts) * 100, 1
            )

        # Ports & Bandwidth
        now = time.monotonic()
        poe_entries = sorted(poe_admin.keys())
        poe_list_idx = 0

        for idx_str, raw_name in if_names.items():
            short_name = shorten_interface_name(str(raw_name))
            if not is_physical_port(short_name):
                continue
            if_idx = int(idx_str)
            admin_val = int(if_admin.get(idx_str, 1))
            oper_val = int(if_oper.get(idx_str, 2))
            admin_up = admin_val == 1
            oper_up = oper_val == 1
            status = "connected" if oper_up else ("disabled" if not admin_up else "notconnect")
            speed_mbps = int(if_speed.get(idx_str, 0))

            in_oct = int(if_in.get(idx_str, 0))
            out_oct = int(if_out.get(idx_str, 0))
            rx_bps = 0.0
            tx_bps = 0.0
            if if_idx in self._prev_octets:
                prev_t, prev_in, prev_out = self._prev_octets[if_idx]
                dt = now - prev_t
                if dt > 0 and in_oct >= prev_in and out_oct >= prev_out:
                    rx_bps = ((in_oct - prev_in) * 8) / dt
                    tx_bps = ((out_oct - prev_out) * 8) / dt
            self._prev_octets[if_idx] = (now, in_oct, out_oct)

            port = PortData(
                name=short_name,
                full_name=expand_interface_name(short_name),
                description=str(if_aliases.get(idx_str, "")),
                status=status,
                admin_up=admin_up,
                oper_up=oper_up,
                speed=f"{speed_mbps}" if speed_mbps else "auto",
                rx_bps=rx_bps,
                tx_bps=tx_bps,
                if_index=if_idx,
            )

            # Map PoE MIB entry (group.port) for standard copper access ports
            if poe_list_idx < len(poe_entries) and short_name.startswith(("Gi", "Fa", "Tw", "Fi")):
                poe_key = poe_entries[poe_list_idx]
                poe_list_idx += 1
                parts = poe_key.split(".")
                if len(parts) == 2:
                    port.poe_capable = True
                    port.poe_group_index = int(parts[0])
                    port.poe_port_index = int(parts[1])
                    p_adm = int(poe_admin.get(poe_key, 2))
                    p_det = int(poe_detect.get(poe_key, 1))
                    port.poe_admin = "auto" if p_adm == 1 else "off"
                    port.poe_oper = "on" if p_det == 3 else "off"
                    if poe_key in poe_mw:
                        port.poe_watts = round(int(poe_mw[poe_key]) / 1000.0, 1)

            data.ports[short_name] = port

        data.total_rx_bps = sum(p.rx_bps for p in data.ports.values())
        data.total_tx_bps = sum(p.tx_bps for p in data.ports.values())
        self._port_index_map = dict(data.ports)
        return data

    async def set_port_state(self, port_name: str, enabled: bool, save_config: bool = False) -> None:
        from pysnmp.proto.rfc1902 import Integer

        short = shorten_interface_name(port_name)
        port = self._port_index_map.get(short)
        if not port or port.if_index is None:
            raise CiscoCatalystError(f"Unknown SNMP ifIndex for port {port_name}")
        async with self._lock:
            await self._snmp_set(
                f"{self.OID_IF_ADMIN_STATUS}.{port.if_index}",
                Integer(1 if enabled else 2),
            )
            if save_config:
                await self._snmp_set(self.OID_WRITE_MEM, Integer(1))

    async def set_poe_mode(self, port_name: str, mode: str, save_config: bool = False) -> None:
        from pysnmp.proto.rfc1902 import Integer

        short = shorten_interface_name(port_name)
        port = self._port_index_map.get(short)
        if not port or port.poe_group_index is None or port.poe_port_index is None:
            raise CiscoCatalystError(f"Port {port_name} is not PoE-capable or not indexed.")
        val = 1 if mode.lower() in (POE_MODE_AUTO, "static", "on") else 2
        async with self._lock:
            await self._snmp_set(
                f"{self.OID_POE_PORT_ADMIN}.{port.poe_group_index}.{port.poe_port_index}",
                Integer(val),
            )

    async def power_cycle_poe(self, port_name: str, delay: float = 3.0) -> None:
        await self.set_poe_mode(port_name, POE_MODE_NEVER)
        await asyncio.sleep(delay)
        await self.set_poe_mode(port_name, POE_MODE_AUTO)

    async def save_config(self) -> str:
        from pysnmp.proto.rfc1902 import Integer

        async with self._lock:
            await self._snmp_set(self.OID_WRITE_MEM, Integer(1))
        return "SNMP write memory triggered."

    async def reboot(self, save_config: bool = True) -> str:
        from pysnmp.proto.rfc1902 import Integer

        async with self._lock:
            if save_config:
                try:
                    await self._snmp_set(self.OID_WRITE_MEM, Integer(1))
                except CiscoCatalystError:
                    pass
            await self._snmp_set(self.OID_SYS_RELOAD, Integer(2))
        return "SNMP reload triggered."


def create_client(config: dict[str, Any]) -> CiscoCatalystClient:
    """Factory function to create the appropriate protocol client."""
    protocol = config.get("protocol", PROTOCOL_SSH)
    host = config["host"]

    if protocol == PROTOCOL_TELNET:
        return CiscoTelnetClient(
            host=host,
            port=int(config.get("port", DEFAULT_TELNET_PORT)),
            username=config.get("username", ""),
            password=config.get("password", ""),
            enable_secret=config.get("enable_secret", ""),
        )
    if protocol == PROTOCOL_SNMP:
        return CiscoSNMPClient(
            host=host,
            port=int(config.get("port", DEFAULT_SNMP_PORT)),
            community_read=config.get("snmp_community_read", DEFAULT_SNMP_COMMUNITY_READ),
            community_write=config.get("snmp_community_write", DEFAULT_SNMP_COMMUNITY_WRITE),
        )
    return CiscoSSHClient(
        host=host,
        port=int(config.get("port", DEFAULT_SSH_PORT)),
        username=config.get("username", ""),
        password=config.get("password", ""),
        enable_secret=config.get("enable_secret", ""),
    )
