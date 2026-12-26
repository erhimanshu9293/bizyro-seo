"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  CONNECTOR_LABELS,
  extractDomain,
  normalizeUrl,
  type ManagedClient,
  type ManagedWebsite,
  type WebsiteConnectorType,
} from "./types";
import {
  GoogleBadgeIcon,
  IconBolt,
  IconChart,
  IconCheckCircle,
  IconExternal,
  IconFile,
  IconGlobe,
  IconLayers,
  IconPlus,
  IconSearch,
  IconSettings,
  IntegrationMiniIcon,
} from "./ControlPanelIcons";

interface WebsitesViewProps {
  clients: ManagedClient[];
  onQuickAddWebsite: (clientId: string, website: ManagedWebsite) => void;
  onOpenConnectWebsite: (clientId?: string, presetType?: WebsiteConnectorType) => void;
  onOpenClientDetail: (clientId: string) => void;
  onNavigateSection: (section: "SEO / AEO / GEO" | "Keyword & Competitor Intelligence" | "API & Integration Settings") => void;
  onTriggerAuditNote: (domain: string) => void;
}

type WebsiteSubTab = "all" | "by_client" | "audits" | "crawl_logs";

const CONNECTION_ITEMS: Array<{
  id: string;
  label: string;
  desc: string;
  icon: string;
  preset?: WebsiteConnectorType;
  href?: string;
}> = [
  { id: "wordpress", label: "WordPress", desc: "Connect to manage content", icon: "wordpress", preset: "wordpress" },
  { id: "laravel", label: "Laravel / PHP", desc: "Connect via API or token", icon: "laravel", preset: "laravel" },
  { id: "github", label: "GitHub Repository", desc: "Link for code changes & automation", icon: "github", preset: "nextjs" },
  { id: "ga4", label: "Google Analytics 4", desc: "Track traffic & conversions", icon: "ga4", href: "/integrations" },
  { id: "gsc", label: "Google Search Console", desc: "Monitor performance & indexing", icon: "google", href: "/integrations" },
];

export function WebsitesView({
  clients,
  onQuickAddWebsite,
  onOpenConnectWebsite,
  onOpenClientDetail,
  onNavigateSection,
  onTriggerAuditNote,
}: WebsitesViewProps) {
  const [subTab, setSubTab] = useState<WebsiteSubTab>("all");
  const [search, setSearch] = useState("");
  const [clientFilter, setClientFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState<"all" | "connected" | "crawler_only" | "pending_oauth">("all");
  const [quickMode, setQuickMode] = useState<"add" | "connect">("add");
  const [quickUrl, setQuickUrl] = useState("");
  const [quickClientId, setQuickClientId] = useState(clients[0]?.id || "");
  const [quickError, setQuickError] = useState<string | null>(null);

  const flatWebsites = useMemo(
    () => clients.flatMap((c) => c.websites.map((w) => ({ client: c, website: w }))),
    [clients]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return flatWebsites.filter(({ client, website }) => {
      if (clientFilter !== "all" && client.id !== clientFilter) return false;
      if (statusFilter !== "all" && website.status !== statusFilter) return false;
      if (!q) return true;
      return (
        website.domain.toLowerCase().includes(q) ||
        website.url.toLowerCase().includes(q) ||
        client.name.toLowerCase().includes(q)
      );
    });
  }, [flatWebsites, search, clientFilter, statusFilter]);

  const metrics = useMemo(() => {
    const total = flatWebsites.length;
    const connectedCms = flatWebsites.filter(
      ({ website }) => website.connectorType !== "crawler_only" && website.status === "connected"
    ).length;
    const audited = flatWebsites.filter(({ website }) => website.seoScore !== null).length;
    const scores = flatWebsites
      .map(({ website }) => website.seoScore)
      .filter((s): s is number => s !== null);
    const avgHealth =
      scores.length > 0
        ? `${Math.round(scores.reduce((a, b) => a + b, 0) / scores.length)}%`
        : "Pending";
    return { total, connectedCms, audited, avgHealth };
  }, [flatWebsites]);

  function handleQuickSubmit(e: React.FormEvent) {
    e.preventDefault();
    const targetClientId = quickClientId || clients[0]?.id;
    if (!targetClientId) {
      setQuickError("Add a client first before connecting a website.");
      return;
    }
    const normalized = normalizeUrl(quickUrl);
    if (!normalized || !extractDomain(normalized).includes(".")) {
      setQuickError("Enter a valid URL (e.g. https://example.com).");
      return;
    }
    const website: ManagedWebsite = {
      id: `web-${Date.now()}`,
      domain: extractDomain(normalized),
      url: normalized,
      connectorType: quickMode === "connect" ? "wordpress" : "crawler_only",
      status: quickMode === "connect" ? "pending_oauth" : "crawler_only",
      seoScore: null,
    };
    onQuickAddWebsite(targetClientId, website);
    setQuickUrl("");
    setQuickError(null);
  }

  return (
    <div className="bz-section-stack">
      {/* 6 KPI Cards matching Websites mockup */}
      <section className="bz-kpi-grid" aria-label="Websites summary metrics">
        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon blue"><IconGlobe size={18} /></span>
            <span className="bz-kpi-label">Total Websites</span>
          </div>
          <div className="bz-kpi-value">{metrics.total}</div>
          <div className="bz-kpi-foot ok">Across {clients.length} client(s)</div>
        </div>

        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon emerald"><IconCheckCircle size={18} /></span>
            <span className="bz-kpi-label">Connected CMS</span>
          </div>
          <div className="bz-kpi-value">{metrics.connectedCms}</div>
          <div className="bz-kpi-foot warn">API / OAuth linked</div>
        </div>

        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon indigo"><IconChart size={18} /></span>
            <span className="bz-kpi-label">Audits Run</span>
          </div>
          <div className="bz-kpi-value">{metrics.audited}</div>
          <div className="bz-kpi-foot ok">Verified crawl data</div>
        </div>

        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon amber">!</span>
            <span className="bz-kpi-label">SEO Issues</span>
          </div>
          <div className="bz-kpi-value bz-kpi-text">{metrics.audited > 0 ? "See audit" : "—"}</div>
          <div className="bz-kpi-chip warn">{metrics.audited > 0 ? "Reviewed" : "Run audit first"}</div>
        </div>

        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon purple"><IconChart size={18} /></span>
            <span className="bz-kpi-label">Avg. SEO Health</span>
          </div>
          <div className="bz-kpi-value bz-kpi-text">{metrics.avgHealth}</div>
          <div className="bz-kpi-foot muted">{metrics.audited > 0 ? "From live audits" : "No fabricated scores"}</div>
        </div>

        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon violet"><IconBolt size={18} /></span>
            <span className="bz-kpi-label">Daily Scheduler</span>
          </div>
          <div className="bz-kpi-value bz-kpi-text">10:00 AM</div>
          <div className="bz-kpi-chip ok">IST · Scheduled</div>
        </div>
      </section>

      {/* Main 2-column area */}
      <div className="bz-content-grid">
        <div className="bz-card bz-main-card">
          <div className="bz-tabs-bar">
            <div className="bz-tabs" role="tablist">
              <button type="button" className={`bz-tab ${subTab === "all" ? "active" : ""}`} onClick={() => setSubTab("all")}>
                All Websites
              </button>
              <button type="button" className={`bz-tab ${subTab === "by_client" ? "active" : ""}`} onClick={() => setSubTab("by_client")}>
                By Client
              </button>
              <button type="button" className={`bz-tab ${subTab === "audits" ? "active" : ""}`} onClick={() => setSubTab("audits")}>
                Audit History
              </button>
              <button type="button" className={`bz-tab ${subTab === "crawl_logs" ? "active" : ""}`} onClick={() => setSubTab("crawl_logs")}>
                Crawl Logs
              </button>
            </div>
            <button type="button" className="bz-btn-primary bz-btn-sm" onClick={() => onOpenConnectWebsite()}>
              <IconPlus size={14} /> Add Website
            </button>
          </div>

          <div className="bz-toolbar">
            <div className="bz-inline-search" style={{ flex: 1, maxWidth: 260 }}>
              <IconSearch size={15} />
              <input
                id="websites-search-input"
                name="websiteSearch"
                aria-label="Search website or domain"
                type="text"
                placeholder="Search website or domain..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                style={{ width: "100%" }}
              />
            </div>

            <div className="bz-toolbar-controls">
              <select
                className="bz-select"
                value={clientFilter}
                onChange={(e) => setClientFilter(e.target.value)}
                aria-label="Filter by client"
              >
                <option value="all">All Clients</option>
                {clients.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>

              <select
                className="bz-select"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
                aria-label="Filter by status"
              >
                <option value="all">All Status</option>
                <option value="connected">Connected CMS</option>
                <option value="crawler_only">Read-Only Crawler</option>
                <option value="pending_oauth">Setup Pending</option>
              </select>
            </div>
          </div>

          {subTab === "all" && (
            <div className="bz-table-wrap">
              <table className="bz-table">
                <thead>
                  <tr>
                    <th>Website</th>
                    <th>Client</th>
                    <th>Tech Stack</th>
                    <th>Connections</th>
                    <th>SEO Health</th>
                    <th>Last Audit</th>
                    <th style={{ textAlign: "right" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="bz-empty-cell">
                        No websites found. Use <strong>Add / Connect Website</strong> on the right to link one.
                      </td>
                    </tr>
                  ) : (
                    filtered.map(({ client, website }) => (
                      <tr key={website.id} className="bz-row">
                        <td>
                          <div className="bz-site-cell">
                            <span className="bz-avatar bz-avatar-sm" style={{ background: client.avatarColor }}>
                              {website.domain.slice(0, 1).toUpperCase()}
                            </span>
                            <div>
                              <a href={website.url} target="_blank" rel="noreferrer" className="bz-domain-link">
                                {website.domain} <IconExternal size={11} />
                              </a>
                              <div className="bz-sub-text">
                                <span className="bz-live-dot" />{" "}
                                {website.status === "connected"
                                  ? "Connected"
                                  : website.status === "pending_oauth"
                                  ? "Setup Pending"
                                  : "Read-Only"}{" "}
                                · {website.url}
                              </div>
                            </div>
                          </div>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="bz-client-pill-btn"
                            onClick={() => onOpenClientDetail(client.id)}
                          >
                            {client.name}
                          </button>
                        </td>
                        <td>
                          <span className="bz-tech-pill">
                            {website.connectorType === "nextjs"
                              ? "Next.js"
                              : website.connectorType === "laravel"
                              ? "Laravel"
                              : website.connectorType === "wordpress"
                              ? "WordPress"
                              : website.connectorType === "react"
                              ? "React"
                              : website.connectorType === "rest_api"
                              ? "REST API"
                              : "Auto-detect"}
                          </span>
                        </td>
                        <td>
                          <div className="bz-int-row">
                            {client.integrations.length > 0 ? (
                              client.integrations.map((k) => <IntegrationMiniIcon key={k} kind={k} />)
                            ) : (
                              <span className="bz-muted-xs">None</span>
                            )}
                          </div>
                        </td>
                        <td>
                          {website.seoScore !== null ? (
                            <div className="bz-health">
                              <span className="bz-health-num">{website.seoScore}%</span>
                              <div className="bz-bar-track">
                                <div className="bz-bar-fill good" style={{ width: `${website.seoScore}%` }} />
                              </div>
                            </div>
                          ) : (
                            <div className="bz-health">
                              <span className="bz-health-pending">Pending</span>
                              <div className="bz-bar-track">
                                <div className="bz-bar-fill empty" style={{ width: "100%" }} />
                              </div>
                            </div>
                          )}
                        </td>
                        <td className="bz-muted-xs">
                          {website.lastAuditAt ? website.lastAuditAt : "Not run yet"}
                        </td>
                        <td style={{ textAlign: "right" }}>
                          <div className="bz-row-actions">
                            <button
                              type="button"
                              className="bz-play-btn"
                              title="Queue SEO Audit"
                              onClick={() => onTriggerAuditNote(website.domain)}
                            >
                              ▶
                            </button>
                            <button
                              type="button"
                              className="bz-text-action"
                              onClick={() => onOpenConnectWebsite(client.id, website.connectorType)}
                            >
                              CMS
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}

          {subTab === "by_client" && (
            <div className="bz-grouped-list">
              {clients.map((client) => (
                <div key={client.id} className="bz-group-card">
                  <div className="bz-group-head">
                    <strong>{client.name}</strong>
                    <button
                      type="button"
                      className="bz-chip-btn"
                      onClick={() => onOpenConnectWebsite(client.id)}
                    >
                      + Connect Website
                    </button>
                  </div>
                  {client.websites.length === 0 ? (
                    <p className="bz-muted-text">No website connected yet.</p>
                  ) : (
                    <div className="bz-group-items">
                      {client.websites.map((w) => (
                        <div key={w.id} className="bz-detail-item">
                          <a href={w.url} target="_blank" rel="noreferrer" className="bz-domain-link">
                            {w.domain} <IconExternal size={11} />
                          </a>
                          <span className="bz-tech-pill">{CONNECTOR_LABELS[w.connectorType]}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {(subTab === "audits" || subTab === "crawl_logs") && (
            <div className="bz-empty-panel">
              <strong>
                {subTab === "audits" ? "Audit History" : "Crawl Logs"} — Ready for live backend run
              </strong>
              <p>
                Connect the FastAPI + Playwright engine or run an audit in{" "}
                <Link href="/agents">AI Agents (/agents)</Link> or{" "}
                <Link href="/integrations">Integrations (/integrations)</Link> to record real crawl outputs and historical SEO scores.
              </p>
            </div>
          )}
        </div>

        {/* Right Rail: Add / Connect Website + Website Connections */}
        <aside className="bz-rail">
          <div className="bz-card bz-rail-card">
            <div className="bz-rail-title-row">
              <IconGlobe size={18} />
              <h3 className="bz-rail-title" style={{ margin: 0 }}>Add / Connect Website</h3>
            </div>

            <div className="bz-mini-tabs">
              <button
                type="button"
                className={quickMode === "add" ? "active" : ""}
                onClick={() => setQuickMode("add")}
              >
                Add Website
              </button>
              <button
                type="button"
                className={quickMode === "connect" ? "active" : ""}
                onClick={() => setQuickMode("connect")}
              >
                Connect Existing
              </button>
            </div>

            <form onSubmit={handleQuickSubmit} className="bz-quick-web-form">
              <select
                className="bz-select"
                value={quickClientId || clients[0]?.id || ""}
                onChange={(e) => setQuickClientId(e.target.value)}
                aria-label="Client for website"
                style={{ width: "100%" }}
              >
                {clients.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>

              <input
                id="quick-website-url"
                name="quickWebsiteUrl"
                aria-label="Website URL to add"
                type="url"
                autoComplete="url"
                className="bz-quick-input"
                placeholder="https://example.com"
                value={quickUrl}
                onChange={(e) => setQuickUrl(e.target.value)}
              />

              {quickError && <p className="bz-form-error" style={{ margin: 0 }}>{quickError}</p>}

              <button type="submit" className="bz-btn-primary" style={{ width: "100%", justifyContent: "center" }}>
                <IconPlus size={15} /> {quickMode === "connect" ? "Connect Website" : "Add & Analyze Website"}
              </button>
            </form>
          </div>

          <div className="bz-card bz-rail-card">
            <div className="bz-rail-title-row">
              <IconLayers size={18} />
              <div>
                <h3 className="bz-rail-title" style={{ margin: 0 }}>Website Connections</h3>
                <small className="bz-muted-xs">Connect your website with CMS and tools</small>
              </div>
            </div>

            <div className="bz-conn-list">
              {CONNECTION_ITEMS.map((item) => (
                <div key={item.id} className="bz-conn-item">
                  <div className="bz-conn-left">
                    <IntegrationMiniIcon kind={item.icon} />
                    <div>
                      <strong>{item.label}</strong>
                      <small>{item.desc}</small>
                    </div>
                  </div>
                  {item.href ? (
                    <Link href={item.href} className="bz-conn-btn">
                      Connect
                    </Link>
                  ) : (
                    <button
                      type="button"
                      className="bz-conn-btn"
                      onClick={() => onOpenConnectWebsite(undefined, item.preset)}
                    >
                      Connect
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>
        </aside>
      </div>

      {/* Bottom 5 Shortcut Cards */}
      <div className="bz-bottom-strip">
        <Link href="/agents" className="bz-shortcut-card">
          <span className="bz-shortcut-icon purple"><IconSearch size={18} /></span>
          <div>
            <strong>Run SEO Audit</strong>
            <small>Complete website SEO analysis</small>
          </div>
          <span className="bz-shortcut-arrow">›</span>
        </Link>

        <button type="button" className="bz-shortcut-card" onClick={() => onNavigateSection("SEO / AEO / GEO")}>
          <span className="bz-shortcut-icon violet"><IconLayers size={18} /></span>
          <div>
            <strong>Technical SEO</strong>
            <small>Crawl, issues &amp; fixes</small>
          </div>
          <span className="bz-shortcut-arrow">›</span>
        </button>

        <Link href="/content" className="bz-shortcut-card">
          <span className="bz-shortcut-icon indigo"><IconFile size={18} /></span>
          <div>
            <strong>On-Page SEO</strong>
            <small>Meta, content, headings</small>
          </div>
          <span className="bz-shortcut-arrow">›</span>
        </Link>

        <button type="button" className="bz-shortcut-card" onClick={() => onNavigateSection("Keyword & Competitor Intelligence")}>
          <span className="bz-shortcut-icon blue"><IconChart size={18} /></span>
          <div>
            <strong>Keywords</strong>
            <small>Rankings &amp; opportunities</small>
          </div>
          <span className="bz-shortcut-arrow">›</span>
        </button>

        <Link href="/integrations" className="bz-shortcut-card">
          <span className="bz-shortcut-icon purple"><IconSettings size={18} /></span>
          <div>
            <strong>Integration Settings</strong>
            <small>Manage connected tools</small>
          </div>
          <span className="bz-shortcut-arrow">›</span>
        </Link>
      </div>
    </div>
  );
}
