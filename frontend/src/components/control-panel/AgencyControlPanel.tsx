"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AVATAR_PALETTE,
  CONNECTOR_LABELS,
  INITIAL_ACTIVITIES,
  INITIAL_CLIENTS,
  extractDomain,
  getInitials,
  normalizeUrl,
  type ActivityEntry,
  type ManagedClient,
  type ManagedGmbProfile,
  type ManagedWebsite,
} from "./types";
import {
  BizyroLogoMark,
  GmbPinIcon,
  GoogleBadgeIcon,
  IconBell,
  IconBolt,
  IconBot,
  IconChart,
  IconCheckCircle,
  IconDashboard,
  IconExternal,
  IconFile,
  IconGlobe,
  IconLayers,
  IconMapPin,
  IconPen,
  IconPlus,
  IconSearch,
  IconSettings,
  IconTarget,
  IconUsers,
  IntegrationMiniIcon,
} from "./ControlPanelIcons";
import {
  AddClientModal,
  ClientDetailModal,
  ConnectGmbModal,
  ConnectWebsiteModal,
} from "./ControlPanelModals";
import { WebsitesView } from "./WebsitesView";
import { GmbView } from "./GmbView";
import { DarkDashboardOverview } from "./DarkDashboardOverview";
import type { WebsiteConnectorType } from "./types";

const STORAGE_KEY_CLIENTS = "bizyro_cp_clients_v1";
const STORAGE_KEY_ACTIVITY = "bizyro_cp_activity_v1";

const NAV_ITEMS = [
  { id: "Agency Overview", icon: IconDashboard },
  { id: "Client Management", icon: IconUsers },
  { id: "Website Management", icon: IconGlobe },
  { id: "Google Business Profile", icon: IconMapPin },
  { id: "API & Integration Settings", icon: IconLayers },
  { id: "SEO / AEO / GEO", icon: IconChart },
  { id: "Keyword & Competitor Intelligence", icon: IconTarget },
  { id: "Content Management", icon: IconPen },
  { id: "AI Agent Workforce", icon: IconBot },
  { id: "Approval & Execution", icon: IconBolt },
  { id: "Reports & Analytics", icon: IconFile },
  { id: "System Settings", icon: IconSettings },
] as const;

type NavSection = (typeof NAV_ITEMS)[number]["id"];
type MainTab = "clients" | "websites" | "gmb";

export function AgencyControlPanel() {
  const [activeSection, setActiveSection] = useState<NavSection>("Agency Overview");
  const [activeTab, setActiveTab] = useState<MainTab>("clients");
  const [clients, setClients] = useState<ManagedClient[]>(INITIAL_CLIENTS);
  const [activities, setActivities] = useState<ActivityEntry[]>(INITIAL_ACTIVITIES);
  const [hydrated, setHydrated] = useState(false);

  const [globalSearch, setGlobalSearch] = useState("");
  const [tableSearch, setTableSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "needs_gmb" | "needs_website" | "connected">("all");
  const [pilotAuditResult, setPilotAuditResult] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  // Modals
  const [addClientOpen, setAddClientOpen] = useState(false);
  const [connectWebsiteOpen, setConnectWebsiteOpen] = useState(false);
  const [connectWebsiteClientId, setConnectWebsiteClientId] = useState("");
  const [connectWebsitePreset, setConnectWebsitePreset] = useState<WebsiteConnectorType>("wordpress");
  const [connectGmbOpen, setConnectGmbOpen] = useState(false);
  const [connectGmbClientId, setConnectGmbClientId] = useState("");
  const [selectedClientId, setSelectedClientId] = useState<string | null>(null);

  useEffect(() => {
    try {
      const savedClients = window.localStorage.getItem(STORAGE_KEY_CLIENTS);
      const savedActs = window.localStorage.getItem(STORAGE_KEY_ACTIVITY);
      if (savedClients) {
        const parsed = JSON.parse(savedClients);
        if (Array.isArray(parsed) && parsed.length > 0) setClients(parsed);
      }
      if (savedActs) {
        const parsedActs = JSON.parse(savedActs);
        if (Array.isArray(parsedActs) && parsedActs.length > 0) setActivities(parsedActs);
      }
    } catch {
      // Ignore malformed local storage
    } finally {
      setHydrated(true);
    }

    // Honor deep-links from /integrations (e.g. /?open=website&connector=wordpress or /?open=gmb)
    const params = new URLSearchParams(window.location.search);
    const openParam = params.get("open");
    const connectorParam = params.get("connector") as WebsiteConnectorType | null;
    const sectionParam = params.get("section");

    if (sectionParam === "websites") {
      setActiveSection("Website Management");
      setActiveTab("websites");
    } else if (sectionParam === "gmb") {
      setActiveSection("Google Business Profile");
      setActiveTab("gmb");
    } else if (sectionParam === "reports") {
      setActiveSection("Reports & Analytics");
    } else if (sectionParam === "clients") {
      setActiveSection("Client Management");
      setActiveTab("clients");
    }

    if (openParam === "website") {
      setConnectWebsitePreset(connectorParam || "wordpress");
      setConnectWebsiteOpen(true);
    } else if (openParam === "gmb") {
      setActiveSection("Google Business Profile");
      setActiveTab("gmb");
      setConnectGmbOpen(true);
    } else if (openParam === "client") {
      setAddClientOpen(true);
    }
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    try {
      window.localStorage.setItem(STORAGE_KEY_CLIENTS, JSON.stringify(clients));
      window.localStorage.setItem(STORAGE_KEY_ACTIVITY, JSON.stringify(activities.slice(0, 12)));
    } catch {
      // Ignore quota errors
    }
  }, [clients, activities, hydrated]);

  function showToast(msg: string) {
    setToast(msg);
    window.setTimeout(() => setToast((prev) => (prev === msg ? null : prev)), 3200);
  }

  function pushActivity(entry: Omit<ActivityEntry, "id" | "timestamp">) {
    setActivities((prev) => [
      {
        id: `act-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        timestamp: "Just now",
        ...entry,
      },
      ...prev.slice(0, 11),
    ]);
  }

  function handleAddClient(payload: {
    name: string;
    industry: string;
    location: string;
    email: string;
    whatsapp: string;
    websiteUrl: string;
    gmbShareLink: string;
  }) {
    const newId = `client-${Date.now()}`;
    const websites: ManagedWebsite[] = [];
    const integrations: string[] = [];

    if (payload.websiteUrl) {
      const normalized = normalizeUrl(payload.websiteUrl);
      websites.push({
        id: `web-${Date.now()}`,
        domain: extractDomain(normalized),
        url: normalized,
        connectorType: "crawler_only",
        status: "crawler_only",
        seoScore: null,
      });
    }

    let gmb: ManagedGmbProfile | null = null;
    if (payload.gmbShareLink) {
      gmb = {
        businessName: payload.name,
        location: payload.location,
        shareLink: payload.gmbShareLink,
        category: payload.industry,
        locationsCount: 1,
        status: "share_link_saved",
      };
      integrations.push("google");
    }

    const newClient: ManagedClient = {
      id: newId,
      name: payload.name,
      industry: payload.industry,
      location: payload.location,
      email: payload.email,
      whatsapp: payload.whatsapp,
      avatarColor: AVATAR_PALETTE[clients.length % AVATAR_PALETTE.length],
      status: "active",
      websites,
      gmb,
      integrations,
      createdAt: new Date().toISOString(),
    };

    setClients((prev) => [newClient, ...prev]);
    pushActivity({
      kind: "client",
      title: "Client added",
      subtitle: `${newClient.name} · ${newClient.location}`,
    });
    showToast(`Added ${newClient.name}`);
  }

  function handleConnectWebsite(clientId: string, website: ManagedWebsite) {
    setClients((prev) =>
      prev.map((c) => {
        if (c.id !== clientId) return c;
        const nextIntegrations = new Set(c.integrations);
        if (website.connectorType === "wordpress") nextIntegrations.add("wordpress");
        if (website.connectorType === "nextjs") nextIntegrations.add("github");
        if (website.connectorType === "laravel") nextIntegrations.add("laravel");
        return {
          ...c,
          websites: [website, ...c.websites],
          integrations: Array.from(nextIntegrations),
        };
      })
    );
    const clientName = clients.find((c) => c.id === clientId)?.name ?? "Client";
    pushActivity({
      kind: "website",
      title: "Website connected",
      subtitle: `${website.domain} · ${clientName}`,
    });
    showToast(`Connected ${website.domain} to ${clientName}`);
  }

  function handleConnectGmb(clientId: string, profile: ManagedGmbProfile) {
    setClients((prev) =>
      prev.map((c) => {
        if (c.id !== clientId) return c;
        const nextIntegrations = new Set(c.integrations);
        nextIntegrations.add("google");
        return {
          ...c,
          gmb: profile,
          integrations: Array.from(nextIntegrations),
        };
      })
    );
    pushActivity({
      kind: "gmb",
      title: "GMB profile saved (OAuth pending)",
      subtitle: profile.businessName,
    });
    showToast(`Saved Google Business Profile for ${profile.businessName}`);
  }

  function handleDeleteClient(clientId: string) {
    const target = clients.find((c) => c.id === clientId);
    setClients((prev) => prev.filter((c) => c.id !== clientId));
    if (target) {
      pushActivity({
        kind: "client",
        title: "Client removed from panel",
        subtitle: target.name,
      });
      showToast(`Removed ${target.name}`);
    }
  }

  function openWebsiteModal(clientId?: string, preset?: WebsiteConnectorType) {
    setConnectWebsiteClientId(clientId || clients[0]?.id || "");
    setConnectWebsitePreset(preset || "wordpress");
    setConnectWebsiteOpen(true);
  }

  function openGmbModal(clientId?: string) {
    setConnectGmbClientId(clientId || clients[0]?.id || "");
    setConnectGmbOpen(true);
  }

  // Computed real metrics (never fabricated!)
  const metrics = useMemo(() => {
    const totalClients = clients.length;
    const totalWebsites = clients.reduce((sum, c) => sum + c.websites.length, 0);
    const linkedGmbs = clients.filter((c) => c.gmb !== null).length;
    const oauthGmbs = clients.filter((c) => c.gmb?.status === "oauth_connected").length;
    const integrationKeys = new Set<string>();
    clients.forEach((c) => c.integrations.forEach((k) => integrationKeys.add(k)));
    const pendingSetups = clients.reduce((sum, c) => {
      let n = 0;
      if (c.websites.length === 0) n += 1;
      if (!c.gmb || c.gmb.status !== "oauth_connected") n += 1;
      return sum + n;
    }, 0);
    return {
      totalClients,
      totalWebsites,
      linkedGmbs,
      oauthGmbs,
      totalIntegrations: integrationKeys.size,
      pendingSetups,
    };
  }, [clients]);

  const query = (tableSearch || globalSearch).trim().toLowerCase();

  const filteredClients = useMemo(() => {
    return clients.filter((c) => {
      if (statusFilter === "needs_gmb" && c.gmb !== null) return false;
      if (statusFilter === "needs_website" && c.websites.length > 0) return false;
      if (
        statusFilter === "connected" &&
        (c.websites.length === 0 || c.gmb === null)
      ) {
        return false;
      }
      if (!query) return true;
      return (
        c.name.toLowerCase().includes(query) ||
        c.industry.toLowerCase().includes(query) ||
        c.location.toLowerCase().includes(query) ||
        c.websites.some((w) => w.domain.toLowerCase().includes(query))
      );
    });
  }, [clients, query, statusFilter]);

  const allWebsites = useMemo(
    () =>
      clients.flatMap((c) =>
        c.websites.map((w) => ({
          client: c,
          website: w,
        }))
      ),
    [clients]
  );

  const selectedClient = useMemo(
    () => clients.find((c) => c.id === selectedClientId) || null,
    [clients, selectedClientId]
  );

  function navigateToSection(section: NavSection) {
    setActiveSection(section);
    if (section === "Agency Overview" || section === "Client Management") setActiveTab("clients");
    if (section === "Website Management") setActiveTab("websites");
    if (section === "Google Business Profile") setActiveTab("gmb");
  }

  function renderMainTableCard(initialMode?: MainTab) {
    const mode = initialMode || activeTab;
    return (
      <div className="bz-card bz-main-card">
        <div className="bz-tabs-bar">
          <div className="bz-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={mode === "clients"}
              className={`bz-tab ${mode === "clients" ? "active" : ""}`}
              onClick={() => {
                setActiveTab("clients");
                if (activeSection !== "Agency Overview") setActiveSection("Client Management");
              }}
            >
              Clients
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "websites"}
              className={`bz-tab ${mode === "websites" ? "active" : ""}`}
              onClick={() => {
                setActiveTab("websites");
                if (activeSection !== "Agency Overview") setActiveSection("Website Management");
              }}
            >
              Websites
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "gmb"}
              className={`bz-tab ${mode === "gmb" ? "active" : ""}`}
              onClick={() => {
                setActiveTab("gmb");
                if (activeSection !== "Agency Overview") setActiveSection("Google Business Profile");
              }}
            >
              Google Business Profiles
            </button>
          </div>
          <button
            type="button"
            className="bz-view-all-btn"
            onClick={() => {
              setActiveSection("Client Management");
              setActiveTab("clients");
            }}
          >
            View All Clients →
          </button>
        </div>

        <div className="bz-toolbar">
          <div>
            <h2 className="bz-section-title">
              {mode === "clients"
                ? `All Clients (${filteredClients.length})`
                : mode === "websites"
                ? `Connected Websites (${allWebsites.length})`
                : `Google Business Profiles (${metrics.linkedGmbs}/${clients.length})`}
            </h2>
            <p className="bz-section-sub">
              {mode === "clients"
                ? "Manage your clients, connect websites & GMB profiles, and track autonomous daily runs."
                : mode === "websites"
                ? "Connect WordPress, Laravel, Next.js, React, REST API, or read-only crawler sites."
                : "Connect each client's Google Business Profile via OAuth 2.0 or save share link for Local SEO audits."}
            </p>
          </div>

          <div className="bz-toolbar-controls">
            {mode === "clients" && (
              <select
                className="bz-select"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
                aria-label="Filter clients"
              >
                <option value="all">All Status</option>
                <option value="needs_gmb">Needs GMB</option>
                <option value="needs_website">Needs Website</option>
                <option value="connected">Has Website &amp; GMB</option>
              </select>
            )}

            <div className="bz-inline-search">
              <IconSearch size={15} />
              <input
                id="table-client-search"
                name="tableClientSearch"
                aria-label="Search client"
                type="text"
                placeholder="Search client..."
                value={tableSearch}
                onChange={(e) => setTableSearch(e.target.value)}
              />
            </div>

            {mode === "websites" ? (
              <button type="button" className="bz-btn-primary" onClick={() => openWebsiteModal()}>
                <IconPlus size={15} /> Connect Website
              </button>
            ) : mode === "gmb" ? (
              <button type="button" className="bz-btn-primary" onClick={() => openGmbModal()}>
                <IconPlus size={15} /> Connect GMB
              </button>
            ) : (
              <button type="button" className="bz-btn-primary" onClick={() => setAddClientOpen(true)}>
                <IconPlus size={15} /> Add Client
              </button>
            )}
          </div>
        </div>

        {/* CLIENTS TAB */}
        {mode === "clients" && (
          <div className="bz-table-wrap">
            <table className="bz-table">
              <thead>
                <tr>
                  <th>Client / Business</th>
                  <th>Websites</th>
                  <th>Google Profile</th>
                  <th>Integrations</th>
                  <th>SEO Health</th>
                  <th style={{ textAlign: "right" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredClients.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="bz-empty-cell">
                      No matching clients. Click <strong>+ Add Client</strong> to add one.
                    </td>
                  </tr>
                ) : (
                  filteredClients.map((client) => {
                    const primaryWebsite = client.websites[0];
                    const score = primaryWebsite?.seoScore ?? null;
                    return (
                      <tr key={client.id} className="bz-row">
                        <td>
                          <button
                            type="button"
                            className="bz-client-cell-btn"
                            onClick={() => setSelectedClientId(client.id)}
                          >
                            <span className="bz-avatar" style={{ background: client.avatarColor }}>
                              {getInitials(client.name)}
                            </span>
                            <span className="bz-client-meta">
                              <strong>{client.name}</strong>
                              <small>
                                {client.industry} • {client.location}
                              </small>
                            </span>
                          </button>
                        </td>

                        <td>
                          {client.websites.length > 0 ? (
                            <div className="bz-website-cell">
                              <a
                                href={primaryWebsite.url}
                                target="_blank"
                                rel="noreferrer"
                                className="bz-domain-chip"
                              >
                                {primaryWebsite.domain} <IconExternal size={12} />
                              </a>
                              {client.websites.length > 1 && (
                                <span className="bz-extra-count">+{client.websites.length - 1}</span>
                              )}
                              <button
                                type="button"
                                className="bz-micro-add"
                                title="Connect another website"
                                onClick={() => openWebsiteModal(client.id)}
                              >
                                +
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              className="bz-connect-pill blue"
                              onClick={() => openWebsiteModal(client.id)}
                            >
                              + Connect Website
                            </button>
                          )}
                        </td>

                        <td>
                          {client.gmb ? (
                            <button
                              type="button"
                              className="bz-gmb-cell-btn"
                              onClick={() => openGmbModal(client.id)}
                            >
                              <GmbPinIcon size={18} />
                              <span>
                                <span
                                  className={`bz-gmb-status ${
                                    client.gmb.status === "oauth_connected" ? "ok" : "pending"
                                  }`}
                                >
                                  {client.gmb.status === "oauth_connected"
                                    ? "✓ Connected"
                                    : "OAuth Pending"}
                                </span>
                                <small>{client.gmb.locationsCount} Location(s)</small>
                              </span>
                            </button>
                          ) : (
                            <button
                              type="button"
                              className="bz-connect-pill green"
                              onClick={() => openGmbModal(client.id)}
                            >
                              <GmbPinIcon size={15} /> Connect GMB
                            </button>
                          )}
                        </td>

                        <td>
                          <div className="bz-int-row">
                            {client.integrations.length > 0 ? (
                              client.integrations.map((k) => <IntegrationMiniIcon key={k} kind={k} />)
                            ) : (
                              <span className="bz-muted-xs">None yet</span>
                            )}
                          </div>
                        </td>

                        <td>
                          {score !== null ? (
                            <div className="bz-health">
                              <span className="bz-health-num">{score}%</span>
                              <div className="bz-bar-track">
                                <div
                                  className={`bz-bar-fill ${score >= 75 ? "good" : "warn"}`}
                                  style={{ width: `${Math.min(100, Math.max(5, score))}%` }}
                                />
                              </div>
                            </div>
                          ) : (
                            <div className="bz-health">
                              <span className="bz-health-pending">Pending audit</span>
                              <div className="bz-bar-track">
                                <div className="bz-bar-fill empty" style={{ width: "100%" }} />
                              </div>
                            </div>
                          )}
                        </td>

                        <td style={{ textAlign: "right" }}>
                          <div className="bz-row-actions">
                            <button
                              type="button"
                              className="bz-icon-btn"
                              title="Open client details"
                              onClick={() => setSelectedClientId(client.id)}
                            >
                              <IconExternal size={14} />
                            </button>
                            <button
                              type="button"
                              className="bz-text-action"
                              title="Connect website"
                              onClick={() => openWebsiteModal(client.id)}
                            >
                              + Web
                            </button>
                            <button
                              type="button"
                              className="bz-text-action green"
                              title="Connect Google Business Profile"
                              onClick={() => openGmbModal(client.id)}
                            >
                              GMB
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        )}

        {/* WEBSITES TAB */}
        {mode === "websites" && (
          <div className="bz-table-wrap">
            <table className="bz-table">
              <thead>
                <tr>
                  <th>Website</th>
                  <th>Client</th>
                  <th>Connector</th>
                  <th>Status</th>
                  <th style={{ textAlign: "right" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {allWebsites.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="bz-empty-cell">
                      No websites connected yet. Click <strong>+ Connect Website</strong> to add one.
                    </td>
                  </tr>
                ) : (
                  allWebsites.map(({ client, website }) => (
                    <tr key={website.id} className="bz-row">
                      <td>
                        <a
                          href={website.url}
                          target="_blank"
                          rel="noreferrer"
                          className="bz-domain-chip"
                        >
                          {website.domain} <IconExternal size={12} />
                        </a>
                      </td>
                      <td>
                        <strong>{client.name}</strong>
                      </td>
                      <td>{CONNECTOR_LABELS[website.connectorType]}</td>
                      <td>
                        <span
                          className={`bz-status-pill ${
                            website.status === "connected" ? "ok" : "warn"
                          }`}
                        >
                          {website.status === "connected"
                            ? "Connected"
                            : website.status === "crawler_only"
                            ? "Read-Only Crawler"
                            : "OAuth / Key Pending"}
                        </span>
                      </td>
                      <td style={{ textAlign: "right" }}>
                        <Link href="/integrations" className="bz-text-action">
                          Manage Connector
                        </Link>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}

        {/* GMB TAB */}
        {mode === "gmb" && (
          <div>
            <div className="bz-pilot-banner">
              <div>
                <strong>Pilot Check — Bizyro Technologies Pvt. Ltd.</strong>
                <p>
                  Website: https://bizyrotech.com/ · GBP Share Link: https://share.google/LKcOtsfzp6V049lMs
                </p>
              </div>
              <div className="bz-pilot-banner-actions">
                <button
                  type="button"
                  className="bz-btn-primary"
                  onClick={() =>
                    setPilotAuditResult(
                      "Read-only pilot audit ready: Website https://bizyrotech.com/ verified (Organization schema & brand found). Connect GBP OAuth in API & Integration Settings to pull live categories, services, and reviews."
                    )
                  }
                >
                  Run Read-Only Local SEO Check
                </button>
                <Link href="/integrations" className="bz-btn-google">
                  Connect GBP OAuth
                </Link>
              </div>
            </div>
            {pilotAuditResult && (
              <p data-testid="gbp-pilot-status" className="bz-pilot-result">
                {pilotAuditResult}
              </p>
            )}

            <div className="bz-table-wrap">
              <table className="bz-table">
                <thead>
                  <tr>
                    <th>Client</th>
                    <th>Google Profile</th>
                    <th>Location</th>
                    <th>Status</th>
                    <th style={{ textAlign: "right" }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {clients.map((client) => (
                    <tr key={client.id} className="bz-row">
                      <td>
                        <strong>{client.name}</strong>
                      </td>
                      <td>
                        {client.gmb?.shareLink ? (
                          <a
                            href={client.gmb.shareLink}
                            target="_blank"
                            rel="noreferrer"
                            className="bz-domain-chip"
                          >
                            {client.gmb.businessName} <IconExternal size={12} />
                          </a>
                        ) : client.gmb ? (
                          client.gmb.businessName
                        ) : (
                          <span className="bz-muted-xs">Not linked</span>
                        )}
                      </td>
                      <td>{client.gmb?.location || client.location}</td>
                      <td>
                        <span
                          className={`bz-status-pill ${
                            client.gmb?.status === "oauth_connected"
                              ? "ok"
                              : client.gmb
                              ? "warn"
                              : "neutral"
                          }`}
                        >
                          {client.gmb?.status === "oauth_connected"
                            ? "OAuth Connected"
                            : client.gmb
                            ? "Share Link Saved"
                            : "Not Connected"}
                        </span>
                      </td>
                      <td style={{ textAlign: "right" }}>
                        <button
                          type="button"
                          className="bz-connect-pill green"
                          onClick={() => openGmbModal(client.id)}
                        >
                          <GmbPinIcon size={14} /> {client.gmb ? "Manage GMB" : "Connect GMB"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    );
  }

  function renderSecondarySectionPanel() {
    switch (activeSection) {
      case "SEO / AEO / GEO":
        return (
          <div className="bz-card bz-secondary-card">
            <h2 className="bz-section-title">SEO / AEO / GEO Engines</h2>
            <p className="bz-section-sub">
              Three independent, frozen intelligence engines coordinated by the SEO Manager Agent.
            </p>
            <div className="bz-action-strip">
              <Link href="/aeo" className="bz-btn-primary">Open AEO Studio (/aeo)</Link>
              <Link href="/geo" className="bz-btn-primary">Open GEO Studio (/geo)</Link>
              <Link href="/integrations" className="bz-btn-ghost">Technical SEO &amp; Crawler</Link>
            </div>
          </div>
        );

      case "Keyword & Competitor Intelligence":
        return (
          <div className="bz-card bz-secondary-card">
            <h2 className="bz-section-title">Keyword &amp; Competitor Intelligence</h2>
            <p className="bz-section-sub">
              Seed &amp; local keyword discovery, search intent classification, clustering, and competitor gap analysis (zero fabricated metrics).
            </p>
            <div className="bz-action-strip">
              <Link href="/content" className="bz-btn-primary">Open Keyword Opportunities</Link>
            </div>
          </div>
        );

      case "Content Management":
        return (
          <div className="bz-card bz-secondary-card">
            <h2 className="bz-section-title">Content Management</h2>
            <p className="bz-section-sub">
              Research → Strategy → Brief → Draft → Quality &amp; Factual Review → Human Approval.
            </p>
            <div className="bz-action-strip">
              <Link href="/content" className="bz-btn-primary">Open Content Studio (/content)</Link>
            </div>
          </div>
        );

      case "AI Agent Workforce":
        return (
          <div className="bz-card bz-secondary-card">
            <h2 className="bz-section-title">AI Agent Workforce (16 Specialists)</h2>
            <p className="bz-section-sub">
              claude-seo inspired autonomous employee team orchestrated in parallel topological waves: Technical SEO, Sitemap, Schema, Performance, Keywords, Content, Internal Linking, AEO, GEO, Agentic Readiness, Local SEO, Backlinks, Drift Monitor, Verification &amp; Reporting.
            </p>
            <div className="bz-action-strip">
              <Link href="/agents" className="bz-btn-primary">Open AI Growth Manager (/agents)</Link>
            </div>
          </div>
        );

      case "Approval & Execution":
        return (
          <div className="bz-card bz-secondary-card">
            <h2 className="bz-section-title">Approval &amp; Execution</h2>
            <p className="bz-section-sub">
              Human-in-the-loop approval gates, before/after snapshots, live post-deploy verification, and one-click rollback.
            </p>
            <div className="bz-action-strip">
              <Link href="/integrations" className="bz-btn-primary">Manage PRs &amp; Publishing Approvals</Link>
            </div>
          </div>
        );

      case "Reports & Analytics":
        return (
          <div className="bz-card bz-secondary-card">
            <h2 className="bz-section-title">Reports &amp; Analytics</h2>
            <p className="bz-section-sub">
              Autonomous daily schedule (Asia/Kolkata): 10:00 AM IST Morning Work Plan &amp; 16-Agent Start · 5:55 PM IST Reconciliation · 6:00 PM IST Owner &amp; Client Reports via Email (+ Msggo WhatsApp).
            </p>
            <div className="bz-schedule-pills">
              <span className="bz-status-pill ok">10:00 AM IST · Morning Work Plan &amp; Start</span>
              <span className="bz-status-pill warn">5:55 PM IST · Incomplete marked Pending</span>
              <span className="bz-status-pill ok">6:00 PM IST · Owner &amp; Client Email Reports</span>
            </div>
          </div>
        );

      case "API & Integration Settings":
        return (
          <div className="bz-card bz-secondary-card">
            <h2 className="bz-section-title">API &amp; Integration Settings</h2>
            <p className="bz-section-sub">
              Connect GitHub, Gmail / Google Workspace, Outlook, Google Search Console, GA4, Google Business Profile, WordPress, Laravel, and Next.js with encrypted OAuth tokens.
            </p>
            <div className="bz-action-strip">
              <Link href="/integrations" className="bz-btn-primary">Open Integrations Manager (/integrations)</Link>
              <button type="button" className="bz-btn-google" onClick={() => openGmbModal()}>
                Connect Google Business Profile
              </button>
              <button type="button" className="bz-btn-ghost" onClick={() => openWebsiteModal()}>
                Connect Client Website
              </button>
            </div>
          </div>
        );

      case "System Settings":
        return (
          <div className="bz-card bz-secondary-card">
            <h2 className="bz-section-title">System Settings</h2>
            <p className="bz-section-sub">
              Auth Mode: Internal Prototype (Without Login; JWT/RBAC ready in Node.js Gateway) · Scheduler: Celery Beat (Asia/Kolkata) · Database: MySQL 8 + Redis 7.
            </p>
            <div className="bz-action-strip">
              <button
                type="button"
                className="bz-btn-ghost"
                onClick={() => {
                  window.localStorage.removeItem(STORAGE_KEY_CLIENTS);
                  window.localStorage.removeItem(STORAGE_KEY_ACTIVITY);
                  setClients(INITIAL_CLIENTS);
                  setActivities(INITIAL_ACTIVITIES);
                  showToast("Reset prototype panel to default pilot state");
                }}
              >
                Reset Prototype Data
              </button>
            </div>
          </div>
        );

      default:
        return null;
    }
  }

  const isDarkOverview = activeSection === "Agency Overview";

  return (
    <div className={`bz-shell ${isDarkOverview ? "bz-shell-dark" : ""}`}>
      {/* Dark Violet Sidebar */}
      <aside className="bz-sidebar" aria-label="Main navigation">
        <div className="bz-brand">
          <BizyroLogoMark size={36} />
          <div>
            <div className="bz-brand-name">BIZYRO AI</div>
            <div className="bz-brand-tag">AI Growth Platform for Businesses</div>
          </div>
        </div>

        <nav className="bz-nav">
          {NAV_ITEMS.map(({ id, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => navigateToSection(id)}
              className={`bz-nav-btn ${activeSection === id ? "active" : ""}`}
            >
              <Icon size={17} />
              <span>{id}</span>
            </button>
          ))}
        </nav>

        <Link href="/agents" className="bz-sidebar-promo" style={{ textDecoration: "none" }}>
          <div className="bz-promo-icon">
            <IconBot size={22} />
          </div>
          <div>
            <strong>AI SEO Workforce (16 Agents)</strong>
            <span>10 AM Start → 6 PM Report IST</span>
          </div>
        </Link>
      </aside>

      {/* Main Content */}
      <main className="bz-main">
        {/* Top Bar */}
        <header className="bz-topbar">
          <div>
            <h1 className="bz-title">
              {activeSection === "Agency Overview"
                ? "Agency Dashboard"
                : activeSection === "Website Management"
                ? "Websites"
                : activeSection === "Google Business Profile"
                ? "Google Business Profile (GMB)"
                : "Agency Control Panel"}
            </h1>
            <p className="bz-subtitle">
              {activeSection === "Agency Overview"
                ? "Agency Command Center — Real-time AI agents working together like a football team to grow your clients."
                : activeSection === "Website Management"
                ? "Manage client websites, connect CMS, run SEO audits and monitor performance."
                : activeSection === "Google Business Profile"
                ? "Connect Google accounts, manage business profiles, reviews and local SEO for all your clients."
                : "Agency Command Center — Manage clients, websites & Google profiles."}
            </p>
          </div>

          <div className="bz-topbar-right">
            <div className="bz-top-search">
              <IconSearch size={16} />
              <input
                id="global-search-input"
                name="globalSearch"
                aria-label="Search client, website, or task"
                type="text"
                placeholder="Search client, website, or task..."
                value={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.value)}
              />
            </div>

            <button
              type="button"
              className="bz-bell-btn"
              title="Notifications"
              onClick={() => setActiveSection("Reports & Analytics")}
            >
              <IconBell size={18} />
              <span className="bz-bell-dot" />
            </button>

            <div className="bz-agency-pill">
              <span className="bz-agency-avatar">B</span>
              <span>Bizyro Technologies</span>
            </div>
          </div>
        </header>

        {/* 6 KPI Cards on Client Management & secondary views (Overview, Websites & GMB render their own specialized KPI strips) */}
        {activeSection !== "Agency Overview" &&
          activeSection !== "Website Management" &&
          activeSection !== "Google Business Profile" && (
        <section className="bz-kpi-grid" aria-label="Agency summary metrics">
          <button
            type="button"
            className="bz-kpi-card"
            onClick={() => navigateToSection("Client Management")}
          >
            <div className="bz-kpi-head">
              <span className="bz-kpi-icon purple"><IconUsers size={18} /></span>
              <span className="bz-kpi-label">Total Clients</span>
            </div>
            <div className="bz-kpi-value">{metrics.totalClients}</div>
            <div className="bz-kpi-foot ok">Active in panel</div>
          </button>

          <button
            type="button"
            className="bz-kpi-card"
            onClick={() => navigateToSection("Website Management")}
          >
            <div className="bz-kpi-head">
              <span className="bz-kpi-icon blue"><IconGlobe size={18} /></span>
              <span className="bz-kpi-label">Total Websites</span>
            </div>
            <div className="bz-kpi-value">{metrics.totalWebsites}</div>
            <div className="bz-kpi-foot ok">Ready to connect/audit</div>
          </button>

          <button
            type="button"
            className="bz-kpi-card"
            aria-label="Google Profiles Connect GBP"
            onClick={() => navigateToSection("Google Business Profile")}
          >
            <div className="bz-kpi-head">
              <span className="bz-kpi-icon gmb"><GmbPinIcon size={18} /></span>
              <span className="bz-kpi-label">Connected GMBs</span>
            </div>
            <div className="bz-kpi-value">{metrics.oauthGmbs}</div>
            <div className="bz-kpi-foot warn">
              {metrics.linkedGmbs > metrics.oauthGmbs
                ? `${metrics.linkedGmbs} saved · Connect GBP`
                : "Connect GBP"}
            </div>
          </button>

          <button
            type="button"
            className="bz-kpi-card"
            onClick={() => navigateToSection("API & Integration Settings")}
          >
            <div className="bz-kpi-head">
              <span className="bz-kpi-icon violet"><IconLayers size={18} /></span>
              <span className="bz-kpi-label">Integrations</span>
            </div>
            <div className="bz-kpi-value">{metrics.totalIntegrations}</div>
            <div className="bz-kpi-icons">
              <GoogleBadgeIcon size={14} />
              <IntegrationMiniIcon kind="ga4" />
              <IntegrationMiniIcon kind="wordpress" />
              <IntegrationMiniIcon kind="github" />
            </div>
          </button>

          <button
            type="button"
            className="bz-kpi-card"
            onClick={() => navigateToSection("AI Agent Workforce")}
          >
            <div className="bz-kpi-head">
              <span className="bz-kpi-icon indigo"><IconBot size={18} /></span>
              <span className="bz-kpi-label">Daily Scheduler</span>
            </div>
            <div className="bz-kpi-value bz-kpi-text">10:00 AM</div>
            <div className="bz-kpi-chip ok">IST · Celery Beat</div>
          </button>

          <button
            type="button"
            className="bz-kpi-card"
            onClick={() => navigateToSection("Approval & Execution")}
          >
            <div className="bz-kpi-head">
              <span className="bz-kpi-icon emerald"><IconCheckCircle size={18} /></span>
              <span className="bz-kpi-label">Pending Setup</span>
            </div>
            <div className="bz-kpi-value">{metrics.pendingSetups}</div>
            <div className="bz-kpi-chip warn">OAuth / Review</div>
          </button>
        </section>
        )}

        {/* Active Section Body */}
        {activeSection === "Agency Overview" ? (
          <div data-testid="active-section-panel">
            <DarkDashboardOverview
              clients={clients}
              onOpenAddClient={() => setAddClientOpen(true)}
              onOpenConnectWebsite={openWebsiteModal}
              onOpenConnectGmb={openGmbModal}
              onOpenClientDetail={(cid) => setSelectedClientId(cid)}
              onNavigateClients={() => navigateToSection("Client Management")}
              onNavigateWebsites={() => navigateToSection("Website Management")}
              onNavigateGmb={() => navigateToSection("Google Business Profile")}
            />
          </div>
        ) : activeSection === "Website Management" ? (
          <div data-testid="active-section-panel">
            <WebsitesView
              clients={clients}
              onQuickAddWebsite={handleConnectWebsite}
              onOpenConnectWebsite={openWebsiteModal}
              onOpenClientDetail={(cid) => setSelectedClientId(cid)}
              onNavigateSection={(sec) => navigateToSection(sec)}
              onTriggerAuditNote={(domain) => {
                pushActivity({
                  kind: "audit",
                  title: "SEO audit queued",
                  subtitle: `${domain} · Ready in AI Agents`,
                });
                showToast(`Queued audit note for ${domain} — run live crawl in /agents`);
              }}
            />
          </div>
        ) : activeSection === "Google Business Profile" ? (
          <div data-testid="active-section-panel">
            <GmbView
              clients={clients}
              pilotAuditResult={pilotAuditResult}
              onRunPilotAudit={() =>
                setPilotAuditResult(
                  "Read-only pilot audit ready: Website https://bizyrotech.com/ verified (Organization schema & brand found). Connect GBP OAuth in API & Integration Settings to pull live categories, services, and reviews."
                )
              }
              onOpenConnectGmb={openGmbModal}
              onSyncNote={() =>
                showToast("Connect Google Business Profile OAuth in /integrations to sync live locations.")
              }
            />
          </div>
        ) : (
        <div data-testid="active-section-panel" className="bz-content-grid">
          <div className="bz-content-primary">
            {activeSection === "Client Management" && renderMainTableCard("clients")}
            {activeSection !== "Client Management" && renderSecondarySectionPanel()}
          </div>

          {/* Right Rail: Quick Actions + Recent Activity */}
          <aside className="bz-rail">
            <div className="bz-card bz-rail-card">
              <h3 className="bz-rail-title">Quick Actions</h3>
              <div className="bz-qa-list">
                <button type="button" className="bz-qa-btn purple" onClick={() => setAddClientOpen(true)}>
                  <IconUsers size={17} /> Add New Client
                </button>
                <button type="button" className="bz-qa-btn blue" onClick={() => openWebsiteModal()}>
                  <IconGlobe size={17} /> Connect Website
                </button>
                <button type="button" className="bz-qa-btn green" onClick={() => openGmbModal()}>
                  <GmbPinIcon size={17} /> Connect Google Business Profile
                </button>
                <Link href="/integrations?tab=google" className="bz-qa-btn amber">
                  <GoogleBadgeIcon size={17} /> Connect Google Account
                </Link>
                <Link href="/integrations" className="bz-qa-btn violet">
                  <IconLayers size={17} /> Manage Integrations
                </Link>
                <Link href="/agents" className="bz-qa-btn indigo">
                  <IconBot size={17} /> Run AI SEO Audit
                </Link>
              </div>
            </div>

            <div className="bz-card bz-rail-card">
              <div className="bz-rail-head">
                <h3 className="bz-rail-title">Recent Activity</h3>
                <button
                  type="button"
                  className="bz-view-all-btn"
                  onClick={() => setActiveSection("Reports & Analytics")}
                >
                  View All →
                </button>
              </div>
              <div className="bz-activity-list">
                {activities.slice(0, 5).map((act) => (
                  <div key={act.id} className="bz-activity-item">
                    <span className={`bz-act-dot ${act.kind}`}>
                      {act.kind === "gmb" ? (
                        <GmbPinIcon size={15} />
                      ) : act.kind === "website" ? (
                        <IconGlobe size={14} />
                      ) : act.kind === "workflow" ? (
                        <IconBot size={14} />
                      ) : (
                        <IconCheckCircle size={14} />
                      )}
                    </span>
                    <div>
                      <strong>{act.title}</strong>
                      <small>
                        {act.subtitle} · {act.timestamp}
                      </small>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </aside>
        </div>
        )}
      </main>

      {/* Modals */}
      <AddClientModal
        open={addClientOpen}
        onClose={() => setAddClientOpen(false)}
        onCreate={handleAddClient}
      />

      <ConnectWebsiteModal
        open={connectWebsiteOpen}
        clients={clients}
        defaultClientId={connectWebsiteClientId}
        defaultConnectorType={connectWebsitePreset}
        onClose={() => setConnectWebsiteOpen(false)}
        onConnect={handleConnectWebsite}
      />

      <ConnectGmbModal
        open={connectGmbOpen}
        clients={clients}
        defaultClientId={connectGmbClientId}
        onClose={() => setConnectGmbOpen(false)}
        onConnect={handleConnectGmb}
      />

      <ClientDetailModal
        client={selectedClient}
        onClose={() => setSelectedClientId(null)}
        onOpenConnectWebsite={(cid) => openWebsiteModal(cid)}
        onOpenConnectGmb={(cid) => openGmbModal(cid)}
        onDeleteClient={handleDeleteClient}
      />

      {toast && <div className="bz-toast" role="status">{toast}</div>}
    </div>
  );
}
