/**
 * Cisco Catalyst Switch Card for Home Assistant
 * Supports Cisco Catalyst 3850, 3750X, and 3650 switches (multi-switch compatible).
 */

class CiscoCatalystCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._activeTab = "ports";
    this._selectedPort = null;
    this._confirmReboot = false;
  }

  static getStubConfig(hass) {
    const statsEntity =
      Object.keys(hass?.states || {}).find((id) =>
        id.startsWith("sensor.") && id.endsWith("_switch_stats")
      ) || "sensor.cisco_catalyst_switch_stats";
    return {
      type: "custom:cisco-catalyst-card",
      entity: statsEntity,
      title: "",
    };
  }

  static getConfigElement() {
    return document.createElement("cisco-catalyst-card-editor");
  }

  setConfig(config) {
    if (!config.entity) {
      throw new Error("Please specify a Cisco Catalyst switch_stats entity.");
    }
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 7;
  }

  _getSwitchPrefix() {
    const entityId = this._config.entity || "";
    return entityId.replace(/^sensor\./, "").replace(/_switch_stats$/, "");
  }

  _getSettingsState() {
    if (!this._hass) return null;
    const prefix = this._getSwitchPrefix();
    return this._hass.states[`sensor.${prefix}_switch_settings`] || null;
  }

  _findPortEntity(domain, safeId, suffix) {
    if (!this._hass) return null;
    const prefix = this._getSwitchPrefix();
    const candidates = [
      `${domain}.${prefix}_port_${safeId}${suffix}`,
      `${domain}.${prefix}_${safeId}${suffix}`,
    ];
    for (const id of candidates) {
      if (this._hass.states[id]) return id;
    }
    // Fallback search by prefix & safeId
    return (
      Object.keys(this._hass.states).find(
        (id) =>
          id.startsWith(`${domain}.${prefix}_`) &&
          id.includes(safeId) &&
          (suffix ? id.endsWith(suffix) : !id.endsWith("_poe"))
      ) || null
    );
  }

  async _togglePort(port) {
    const entityId = this._findPortEntity("switch", port.safe_id, "");
    if (entityId) {
      await this._hass.callService("switch", "toggle", { entity_id: entityId });
    }
  }

  async _togglePoe(port) {
    const entityId = this._findPortEntity("switch", port.safe_id, "_poe");
    if (entityId) {
      await this._hass.callService("switch", "toggle", { entity_id: entityId });
    } else {
      const attrs = this._hass.states[this._config.entity]?.attributes || {};
      await this._hass.callService("cisco_catalyst", "set_poe_mode", {
        entry_id: attrs.entry_id,
        port: port.name,
        mode: port.poe_enabled ? "never" : "auto",
      });
    }
  }

  async _powerCyclePoe(port) {
    const attrs = this._hass.states[this._config.entity]?.attributes || {};
    await this._hass.callService("cisco_catalyst", "power_cycle_poe", {
      entry_id: attrs.entry_id,
      port: port.name,
      delay: 3,
    });
  }

  async _saveConfig() {
    const attrs = this._hass.states[this._config.entity]?.attributes || {};
    await this._hass.callService("cisco_catalyst", "save_config", {
      entry_id: attrs.entry_id,
    });
  }

  async _rebootSwitch() {
    const attrs = this._hass.states[this._config.entity]?.attributes || {};
    this._confirmReboot = false;
    this._render();
    await this._hass.callService("cisco_catalyst", "reboot_switch", {
      entry_id: attrs.entry_id,
      save_config: true,
    });
  }

  _barColor(pct) {
    if (pct >= 85) return "#ef4444";
    if (pct >= 65) return "#f59e0b";
    return "#10b981";
  }

  _portClass(port) {
    if (!port.admin_up || port.status === "disabled") return "port-disabled";
    if (port.status === "err-disabled") return "port-err";
    if (port.oper_up && port.poe_oper === "on") return "port-poe";
    if (port.oper_up) return "port-up";
    return "port-down";
  }

  _shortPortLabel(name) {
    const parts = name.split("/");
    return parts[parts.length - 1] || name;
  }

  _render() {
    if (!this.shadowRoot || !this._hass) return;

    const stateObj = this._hass.states[this._config.entity];
    if (!stateObj) {
      this.shadowRoot.innerHTML = `
        <ha-card>
          <div style="padding:16px;color:var(--error-color,#ef4444);">
            Entity not found: <code>${this._config.entity}</code>
          </div>
        </ha-card>`;
      return;
    }

    const a = stateObj.attributes || {};
    const ports = Array.isArray(a.ports) ? a.ports : [];
    const settingsObj = this._getSettingsState();
    const s = settingsObj?.attributes || {};
    const title = this._config.title || a.switch_name || a.hostname || "Cisco Catalyst";
    const isOnline = stateObj.state === "online";

    const selectedPortObj = this._selectedPort
      ? ports.find((p) => p.name === this._selectedPort) || null
      : null;

    const cpu = Number(a.cpu_pct || 0);
    const mem = Number(a.memory_pct || 0);
    const disk = Number(a.disk_pct || 0);
    const poePct = Number(a.poe_utilization_pct || 0);
    const poeUsed = Number(a.poe_used_watts || 0);
    const poeBudget = Number(a.poe_budget_watts || 0);
    const totalBw = Number(a.total_bandwidth_mbps || 0);
    const rxBw = Number(a.total_rx_mbps || 0);
    const txBw = Number(a.total_tx_mbps || 0);

    const sortedByBw = [...ports].sort((x, y) => (y.total_mbps || 0) - (x.total_mbps || 0));
    const maxPortBw = Math.max(1, ...sortedByBw.map((p) => p.total_mbps || 0));

    this.shadowRoot.innerHTML = `
      <style>
        :host { display: block; }
        ha-card {
          padding: 16px;
          color: var(--primary-text-color);
          font-family: var(--paper-font-body1_-_font-family, sans-serif);
        }
        .header {
          display: flex;
          justify-content: space-between;
          align-items: flex-start;
          gap: 12px;
          flex-wrap: wrap;
          margin-bottom: 14px;
        }
        .title-block h2 {
          margin: 0;
          font-size: 1.2rem;
          font-weight: 600;
          display: flex;
          align-items: center;
          gap: 8px;
        }
        .subtitle {
          font-size: 0.8rem;
          color: var(--secondary-text-color);
          margin-top: 3px;
        }
        .badge {
          display: inline-block;
          padding: 2px 8px;
          border-radius: 12px;
          font-size: 0.72rem;
          font-weight: 600;
          text-transform: uppercase;
        }
        .badge-online { background: rgba(16,185,129,0.18); color: #10b981; }
        .badge-offline { background: rgba(239,68,68,0.18); color: #ef4444; }
        .badge-proto { background: rgba(59,130,246,0.16); color: #3b82f6; }
        .actions { display: flex; gap: 6px; align-items: center; }
        .btn {
          border: 1px solid var(--divider-color, rgba(128,128,128,0.3));
          background: var(--secondary-background-color, rgba(128,128,128,0.1));
          color: var(--primary-text-color);
          border-radius: 8px;
          padding: 6px 10px;
          font-size: 0.78rem;
          cursor: pointer;
          font-weight: 500;
          transition: opacity 0.15s;
        }
        .btn:hover { opacity: 0.85; }
        .btn-danger {
          background: rgba(239,68,68,0.15);
          border-color: rgba(239,68,68,0.45);
          color: #ef4444;
        }
        .btn-primary {
          background: var(--primary-color, #03a9f4);
          border-color: transparent;
          color: #fff;
        }
        .metrics-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
          gap: 10px;
          margin-bottom: 14px;
        }
        .metric {
          background: var(--secondary-background-color, rgba(128,128,128,0.08));
          border-radius: 10px;
          padding: 10px 12px;
        }
        .metric-label {
          font-size: 0.72rem;
          color: var(--secondary-text-color);
          text-transform: uppercase;
          letter-spacing: 0.04em;
        }
        .metric-value {
          font-size: 1.05rem;
          font-weight: 600;
          margin-top: 2px;
        }
        .metric-sub {
          font-size: 0.72rem;
          color: var(--secondary-text-color);
          margin-top: 2px;
        }
        .bar-track {
          height: 5px;
          border-radius: 4px;
          background: rgba(128,128,128,0.2);
          margin-top: 6px;
          overflow: hidden;
        }
        .bar-fill { height: 100%; border-radius: 4px; transition: width 0.3s ease; }
        .tabs {
          display: flex;
          gap: 6px;
          border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.2));
          margin-bottom: 12px;
          padding-bottom: 6px;
        }
        .tab {
          background: transparent;
          border: none;
          color: var(--secondary-text-color);
          padding: 6px 12px;
          border-radius: 8px;
          cursor: pointer;
          font-size: 0.85rem;
          font-weight: 500;
        }
        .tab.active {
          background: var(--primary-color, #03a9f4);
          color: #fff;
        }
        .legend {
          display: flex;
          gap: 12px;
          flex-wrap: wrap;
          font-size: 0.74rem;
          color: var(--secondary-text-color);
          margin-bottom: 10px;
        }
        .legend-dot {
          display: inline-block;
          width: 9px;
          height: 9px;
          border-radius: 50%;
          margin-right: 4px;
        }
        .ports-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(46px, 1fr));
          gap: 6px;
        }
        .port-tile {
          border-radius: 8px;
          padding: 6px 4px;
          text-align: center;
          cursor: pointer;
          border: 2px solid transparent;
          background: var(--secondary-background-color, rgba(128,128,128,0.1));
          transition: transform 0.1s, border-color 0.15s;
          user-select: none;
        }
        .port-tile:hover { transform: translateY(-1px); }
        .port-tile.selected { border-color: var(--primary-color, #03a9f4); }
        .port-num { font-size: 0.78rem; font-weight: 600; }
        .port-icons { font-size: 0.68rem; margin-top: 2px; min-height: 14px; }
        .port-up { background: rgba(16,185,129,0.2); color: #10b981; }
        .port-poe { background: rgba(245,158,11,0.22); color: #f59e0b; }
        .port-down { background: rgba(148,163,184,0.14); color: var(--secondary-text-color); }
        .port-disabled { background: rgba(239,68,68,0.16); color: #ef4444; }
        .port-err { background: rgba(220,38,38,0.3); color: #fca5a5; }
        .port-drawer {
          margin-top: 12px;
          padding: 12px;
          border-radius: 10px;
          background: var(--secondary-background-color, rgba(128,128,128,0.1));
          border: 1px solid var(--divider-color, rgba(128,128,128,0.25));
        }
        .drawer-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          flex-wrap: wrap;
          gap: 8px;
          margin-bottom: 8px;
        }
        .drawer-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
          gap: 8px;
          font-size: 0.82rem;
          margin-bottom: 10px;
        }
        .drawer-actions { display: flex; gap: 8px; flex-wrap: wrap; }
        .table-wrap { max-height: 320px; overflow-y: auto; }
        table { width: 100%; border-collapse: collapse; font-size: 0.82rem; }
        th, td {
          text-align: left;
          padding: 6px 8px;
          border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.18));
        }
        th { color: var(--secondary-text-color); font-weight: 600; font-size: 0.75rem; text-transform: uppercase; }
        .settings-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
          gap: 8px;
          font-size: 0.84rem;
        }
        .setting-item {
          padding: 8px 10px;
          border-radius: 8px;
          background: var(--secondary-background-color, rgba(128,128,128,0.08));
        }
        .setting-k { font-size: 0.72rem; color: var(--secondary-text-color); text-transform: uppercase; }
        .setting-v { font-weight: 500; margin-top: 2px; word-break: break-word; }
        .confirm-bar {
          margin-bottom: 12px;
          padding: 10px 12px;
          border-radius: 8px;
          background: rgba(239,68,68,0.14);
          border: 1px solid rgba(239,68,68,0.4);
          display: flex;
          justify-content: space-between;
          align-items: center;
          gap: 8px;
          flex-wrap: wrap;
          font-size: 0.85rem;
        }
      </style>

      <ha-card>
        <div class="header">
          <div class="title-block">
            <h2>
              ${title}
              <span class="badge ${isOnline ? "badge-online" : "badge-offline"}">
                ${isOnline ? "Online" : stateObj.state}
              </span>
              ${a.protocol ? `<span class="badge badge-proto">${a.protocol}</span>` : ""}
            </h2>
            <div class="subtitle">
              ${a.model || "Catalyst"} &bull; ${a.ios_version || ""} &bull; ${a.host || ""}
              ${a.uptime ? `&bull; Up: ${a.uptime}` : ""}
            </div>
          </div>
          <div class="actions">
            <button class="btn" id="btn-save" title="Save running-config (write memory)">Save Config</button>
            <button class="btn btn-danger" id="btn-reboot-ask" title="Reboot Switch">Reboot</button>
          </div>
        </div>

        ${
          this._confirmReboot
            ? `<div class="confirm-bar">
                <span><strong>Confirm Reboot:</strong> Save config and reload <b>${title}</b>?</span>
                <div style="display:flex;gap:6px;">
                  <button class="btn btn-danger" id="btn-reboot-confirm">Yes, Reboot Now</button>
                  <button class="btn" id="btn-reboot-cancel">Cancel</button>
                </div>
              </div>`
            : ""
        }

        <div class="metrics-grid">
          <div class="metric">
            <div class="metric-label">CPU</div>
            <div class="metric-value">${cpu}%</div>
            <div class="metric-sub">1m: ${a.cpu_1min ?? 0}% / 5m: ${a.cpu_5min ?? 0}%</div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, cpu)}%;background:${this._barColor(cpu)}"></div></div>
          </div>
          <div class="metric">
            <div class="metric-label">RAM</div>
            <div class="metric-value">${mem}%</div>
            <div class="metric-sub">${a.memory_used_mb ?? 0} / ${a.memory_total_mb ?? 0} MB</div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, mem)}%;background:${this._barColor(mem)}"></div></div>
          </div>
          <div class="metric">
            <div class="metric-label">Disk (Flash)</div>
            <div class="metric-value">${disk}%</div>
            <div class="metric-sub">${a.disk_used_mb ?? 0} / ${a.disk_total_mb ?? 0} MB</div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, disk)}%;background:${this._barColor(disk)}"></div></div>
          </div>
          <div class="metric">
            <div class="metric-label">PoE Power</div>
            <div class="metric-value">${poeUsed} W</div>
            <div class="metric-sub">${poeUsed} / ${poeBudget} W (${poePct}%)</div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, poePct)}%;background:${this._barColor(poePct)}"></div></div>
          </div>
          <div class="metric">
            <div class="metric-label">Bandwidth</div>
            <div class="metric-value">${totalBw.toFixed(2)} Mbps</div>
            <div class="metric-sub">&darr; ${rxBw.toFixed(2)} / &uarr; ${txBw.toFixed(2)}</div>
          </div>
          <div class="metric">
            <div class="metric-label">Ports / Temp</div>
            <div class="metric-value">${a.active_ports ?? 0} / ${a.total_ports ?? ports.length}</div>
            <div class="metric-sub">${a.temperature_c != null ? `${a.temperature_c}°C` : "Temp N/A"} &bull; PoE: ${a.poe_active_ports ?? 0}</div>
          </div>
        </div>

        <div class="tabs">
          <button class="tab ${this._activeTab === "ports" ? "active" : ""}" data-tab="ports">Ports (${ports.length})</button>
          <button class="tab ${this._activeTab === "bandwidth" ? "active" : ""}" data-tab="bandwidth">Bandwidth</button>
          <button class="tab ${this._activeTab === "settings" ? "active" : ""}" data-tab="settings">Settings & Stats</button>
        </div>

        ${
          this._activeTab === "ports"
            ? `
            <div class="legend">
              <span><span class="legend-dot" style="background:#10b981"></span>Up</span>
              <span><span class="legend-dot" style="background:#f59e0b"></span>Up + PoE</span>
              <span><span class="legend-dot" style="background:#94a3b8"></span>Down</span>
              <span><span class="legend-dot" style="background:#ef4444"></span>Disabled</span>
            </div>
            <div class="ports-grid">
              ${ports
                .map(
                  (p) => `
                  <div class="port-tile ${this._portClass(p)} ${this._selectedPort === p.name ? "selected" : ""}"
                       data-port="${p.name}"
                       title="${p.name}${p.description ? ` (${p.description})` : ""} - ${p.status} - ${p.total_mbps} Mbps${p.poe_watts ? ` - ${p.poe_watts}W` : ""}">
                    <div class="port-num">${this._shortPortLabel(p.name)}</div>
                    <div class="port-icons">${p.poe_oper === "on" ? "⚡" : p.name.startsWith("Te") ? "SFP" : "•"}</div>
                  </div>`
                )
                .join("")}
            </div>
            ${
              selectedPortObj
                ? `
                <div class="port-drawer">
                  <div class="drawer-header">
                    <div>
                      <strong>${selectedPortObj.name}</strong>
                      ${selectedPortObj.description ? `<span style="color:var(--secondary-text-color)"> — ${selectedPortObj.description}</span>` : ""}
                    </div>
                    <button class="btn" id="btn-close-drawer">Close</button>
                  </div>
                  <div class="drawer-grid">
                    <div><b>Status:</b> ${selectedPortObj.status}</div>
                    <div><b>VLAN:</b> ${selectedPortObj.vlan}</div>
                    <div><b>Speed/Duplex:</b> ${selectedPortObj.speed} / ${selectedPortObj.duplex}</div>
                    <div><b>RX / TX:</b> ${selectedPortObj.rx_mbps} / ${selectedPortObj.tx_mbps} Mbps</div>
                    ${
                      selectedPortObj.poe_capable
                        ? `<div><b>PoE:</b> ${selectedPortObj.poe_oper} (${selectedPortObj.poe_watts}W / ${selectedPortObj.poe_max_watts}W)</div>
                           <div><b>PoE Device:</b> ${selectedPortObj.poe_device || "None"}</div>`
                        : `<div><b>PoE:</b> Not Supported</div>`
                    }
                  </div>
                  <div class="drawer-actions">
                    <button class="btn ${selectedPortObj.admin_up ? "btn-danger" : "btn-primary"}" id="btn-toggle-port">
                      ${selectedPortObj.admin_up ? "Disable Port (Shutdown)" : "Enable Port (No Shutdown)"}
                    </button>
                    ${
                      selectedPortObj.poe_capable
                        ? `<button class="btn ${selectedPortObj.poe_enabled ? "btn-danger" : "btn-primary"}" id="btn-toggle-poe">
                            ${selectedPortObj.poe_enabled ? "Turn PoE Off" : "Turn PoE On"}
                          </button>
                          <button class="btn" id="btn-cycle-poe">Power Cycle PoE</button>`
                        : ""
                    }
                  </div>
                </div>`
                : `<div style="margin-top:10px;font-size:0.8rem;color:var(--secondary-text-color);">Click any port above to inspect stats and toggle Port or PoE state.</div>`
            }`
            : ""
        }

        ${
          this._activeTab === "bandwidth"
            ? `
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Port</th>
                    <th>Description</th>
                    <th>Status</th>
                    <th>RX (Mbps)</th>
                    <th>TX (Mbps)</th>
                    <th>Total</th>
                  </tr>
                </thead>
                <tbody>
                  ${sortedByBw
                    .map(
                      (p) => `
                      <tr>
                        <td><b>${p.name}</b></td>
                        <td>${p.description || "-"}</td>
                        <td>${p.status}</td>
                        <td>${(p.rx_mbps || 0).toFixed(2)}</td>
                        <td>${(p.tx_mbps || 0).toFixed(2)}</td>
                        <td>
                          ${(p.total_mbps || 0).toFixed(2)}
                          <div class="bar-track" style="margin-top:2px;">
                            <div class="bar-fill" style="width:${Math.min(100, ((p.total_mbps || 0) / maxPortBw) * 100)}%;background:#3b82f6;"></div>
                          </div>
                        </td>
                      </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>`
            : ""
        }

        ${
          this._activeTab === "settings"
            ? `
            <div class="settings-grid">
              <div class="setting-item"><div class="setting-k">Hostname</div><div class="setting-v">${s.hostname || a.hostname || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">Model</div><div class="setting-v">${a.model || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">Serial Number</div><div class="setting-v">${a.serial_number || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">Software Version</div><div class="setting-v">${a.ios_version || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">Management IP</div><div class="setting-v">${s.management_ip || a.host || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">Default Gateway</div><div class="setting-v">${s.default_gateway || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">Domain Name</div><div class="setting-v">${s.domain_name || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">Spanning-Tree Mode</div><div class="setting-v">${s.stp_mode || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">SSH Version</div><div class="setting-v">${s.ssh_version || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">Fan / PSU Status</div><div class="setting-v">${a.fan_status || "OK"} / ${a.psu_status || "OK"}</div></div>
              <div class="setting-item"><div class="setting-k">SNMP Location</div><div class="setting-v">${s.snmp_location || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">SNMP Contact</div><div class="setting-v">${s.snmp_contact || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">NTP Servers</div><div class="setting-v">${(s.ntp_servers || []).join(", ") || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">DNS Servers</div><div class="setting-v">${(s.dns_servers || []).join(", ") || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">Software Image</div><div class="setting-v">${s.software_image || "-"}</div></div>
              <div class="setting-item"><div class="setting-k">VLANs (${s.vlan_count || 0})</div><div class="setting-v">${(s.vlans || []).map((v) => `${v.id}:${v.name}`).join(", ") || "-"}</div></div>
            </div>`
            : ""
        }
      </ha-card>
    `;

    // Bind events
    this.shadowRoot.querySelectorAll(".tab").forEach((el) => {
      el.addEventListener("click", () => {
        this._activeTab = el.dataset.tab;
        this._render();
      });
    });

    this.shadowRoot.querySelectorAll(".port-tile").forEach((el) => {
      el.addEventListener("click", () => {
        const name = el.dataset.port;
        this._selectedPort = this._selectedPort === name ? null : name;
        this._render();
      });
    });

    this.shadowRoot.getElementById("btn-save")?.addEventListener("click", () => this._saveConfig());
    this.shadowRoot.getElementById("btn-reboot-ask")?.addEventListener("click", () => {
      this._confirmReboot = !this._confirmReboot;
      this._render();
    });
    this.shadowRoot.getElementById("btn-reboot-confirm")?.addEventListener("click", () => this._rebootSwitch());
    this.shadowRoot.getElementById("btn-reboot-cancel")?.addEventListener("click", () => {
      this._confirmReboot = false;
      this._render();
    });
    this.shadowRoot.getElementById("btn-close-drawer")?.addEventListener("click", () => {
      this._selectedPort = null;
      this._render();
    });

    if (selectedPortObj) {
      this.shadowRoot.getElementById("btn-toggle-port")?.addEventListener("click", () => this._togglePort(selectedPortObj));
      this.shadowRoot.getElementById("btn-toggle-poe")?.addEventListener("click", () => this._togglePoe(selectedPortObj));
      this.shadowRoot.getElementById("btn-cycle-poe")?.addEventListener("click", () => this._powerCyclePoe(selectedPortObj));
    }
  }
}

class CiscoCatalystCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
  }

  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _fireChanged() {
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config: this._config },
        bubbles: true,
        composed: true,
      })
    );
  }

  _render() {
    if (!this.shadowRoot) return;
    const entities = Object.keys(this._hass?.states || {}).filter(
      (id) => id.startsWith("sensor.") && id.endsWith("_switch_stats")
    );

    this.shadowRoot.innerHTML = `
      <style>
        .row { margin-bottom: 12px; display: flex; flex-direction: column; gap: 4px; }
        label { font-size: 0.85rem; font-weight: 500; }
        input, select {
          padding: 8px;
          border-radius: 6px;
          border: 1px solid var(--divider-color, #ccc);
          background: var(--card-background-color, #fff);
          color: var(--primary-text-color, #000);
        }
      </style>
      <div class="row">
        <label>Cisco Catalyst Switch Stats Entity</label>
        <select id="entity-select">
          ${entities.length === 0 ? `<option value="${this._config.entity || ""}">${this._config.entity || "No switch_stats entities found"}</option>` : ""}
          ${entities
            .map(
              (id) =>
                `<option value="${id}" ${this._config.entity === id ? "selected" : ""}>${id}</option>`
            )
            .join("")}
        </select>
      </div>
      <div class="row">
        <label>Custom Card Title (optional)</label>
        <input id="title-input" type="text" value="${this._config.title || ""}" placeholder="Auto from switch name" />
      </div>
    `;

    this.shadowRoot.getElementById("entity-select")?.addEventListener("change", (e) => {
      this._config = { ...this._config, entity: e.target.value };
      this._fireChanged();
    });
    this.shadowRoot.getElementById("title-input")?.addEventListener("input", (e) => {
      this._config = { ...this._config, title: e.target.value };
      this._fireChanged();
    });
  }
}

if (!customElements.get("cisco-catalyst-card")) {
  customElements.define("cisco-catalyst-card", CiscoCatalystCard);
}
if (!customElements.get("cisco-catalyst-card-editor")) {
  customElements.define("cisco-catalyst-card-editor", CiscoCatalystCardEditor);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "cisco-catalyst-card")) {
  window.customCards.push({
    type: "cisco-catalyst-card",
    name: "Cisco Catalyst Switch Card",
    description:
      "Interactive switch faceplate, port/PoE toggles, bandwidth, power, CPU/RAM/disk, settings, and reboot controls for Cisco Catalyst switches.",
    preview: true,
  });
}
