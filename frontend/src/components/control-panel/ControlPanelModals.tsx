"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  CONNECTOR_LABELS,
  extractDomain,
  normalizeUrl,
  type ManagedClient,
  type ManagedGmbProfile,
  type ManagedWebsite,
  type WebsiteConnectorType,
} from "./types";
import {
  GmbPinIcon,
  GoogleBadgeIcon,
  IconExternal,
  IconGlobe,
  IntegrationMiniIcon,
} from "./ControlPanelIcons";

interface AddClientModalProps {
  open: boolean;
  onClose: () => void;
  onCreate: (payload: {
    name: string;
    industry: string;
    location: string;
    email: string;
    whatsapp: string;
    websiteUrl: string;
    gmbShareLink: string;
  }) => void;
}

export function AddClientModal({ open, onClose, onCreate }: AddClientModalProps) {
  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("");
  const [location, setLocation] = useState("");
  const [email, setEmail] = useState("");
  const [whatsapp, setWhatsapp] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [gmbShareLink, setGmbShareLink] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setName("");
      setIndustry("");
      setLocation("");
      setEmail("");
      setWhatsapp("");
      setWebsiteUrl("");
      setGmbShareLink("");
      setError(null);
    }
  }, [open]);

  if (!open) return null;

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) {
      setError("Client / business name is required.");
      return;
    }
    onCreate({
      name: name.trim(),
      industry: industry.trim() || "Business",
      location: location.trim() || "India",
      email: email.trim(),
      whatsapp: whatsapp.trim(),
      websiteUrl: websiteUrl.trim(),
      gmbShareLink: gmbShareLink.trim(),
    });
    onClose();
  }

  return (
    <div className="bz-modal-backdrop" role="dialog" aria-modal="true" aria-label="Add New Client">
      <div className="bz-modal">
        <div className="bz-modal-header">
          <div>
            <h3>Add New Client</h3>
            <p>Onboard once — daily 10:00 AM IST workflows run automatically for connected assets.</p>
          </div>
          <button type="button" className="bz-modal-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>

        <form onSubmit={handleSubmit} className="bz-modal-form">
          <div className="bz-form-grid">
            <label className="bz-field bz-span-2" htmlFor="add-client-name">
              <span>Business / Client Name *</span>
              <input
                id="add-client-name"
                name="clientName"
                type="text"
                autoComplete="organization"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g., Sharma Dental Clinic"
                autoFocus
              />
            </label>

            <label className="bz-field" htmlFor="add-client-industry">
              <span>Industry</span>
              <input
                id="add-client-industry"
                name="industry"
                type="text"
                autoComplete="off"
                value={industry}
                onChange={(e) => setIndustry(e.target.value)}
                placeholder="e.g., Healthcare, Real Estate"
              />
            </label>

            <label className="bz-field" htmlFor="add-client-location">
              <span>City / State</span>
              <input
                id="add-client-location"
                name="location"
                type="text"
                autoComplete="address-level2"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="e.g., Hisar, Haryana"
              />
            </label>

            <label className="bz-field" htmlFor="add-client-email">
              <span>Report Email (6:00 PM IST)</span>
              <input
                id="add-client-email"
                name="email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="client@company.com"
              />
            </label>

            <label className="bz-field" htmlFor="add-client-whatsapp">
              <span>WhatsApp Number (Msggo)</span>
              <input
                id="add-client-whatsapp"
                name="whatsapp"
                type="tel"
                autoComplete="tel"
                value={whatsapp}
                onChange={(e) => setWhatsapp(e.target.value)}
                placeholder="+91 98xxxxxxxx"
              />
            </label>

            <label className="bz-field" htmlFor="add-client-website">
              <span>Website URL (Optional)</span>
              <input
                id="add-client-website"
                name="websiteUrl"
                type="url"
                autoComplete="url"
                value={websiteUrl}
                onChange={(e) => setWebsiteUrl(e.target.value)}
                placeholder="https://example.com"
              />
            </label>

            <label className="bz-field" htmlFor="add-client-gmb-link">
              <span>Google Business Profile Link (Optional)</span>
              <input
                id="add-client-gmb-link"
                name="gmbShareLink"
                type="url"
                autoComplete="off"
                value={gmbShareLink}
                onChange={(e) => setGmbShareLink(e.target.value)}
                placeholder="https://share.google/..."
              />
            </label>
          </div>

          {error && <p className="bz-form-error">{error}</p>}

          <div className="bz-modal-actions">
            <button type="button" className="bz-btn-ghost" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="bz-btn-primary">
              Save Client
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

interface ConnectWebsiteModalProps {
  open: boolean;
  clients: ManagedClient[];
  defaultClientId: string;
  defaultConnectorType?: WebsiteConnectorType;
  onClose: () => void;
  onConnect: (clientId: string, website: ManagedWebsite) => void;
}

export function ConnectWebsiteModal({
  open,
  clients,
  defaultClientId,
  defaultConnectorType = "wordpress",
  onClose,
  onConnect,
}: ConnectWebsiteModalProps) {
  const [clientId, setClientId] = useState(defaultClientId);
  const [url, setUrl] = useState("");
  const [connectorType, setConnectorType] = useState<WebsiteConnectorType>(defaultConnectorType);
  const [endpointOrRepo, setEndpointOrRepo] = useState("");
  const [apiSecret, setApiSecret] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setClientId(defaultClientId || clients[0]?.id || "");
      setUrl("");
      setConnectorType(defaultConnectorType || "wordpress");
      setEndpointOrRepo("");
      setApiSecret("");
      setError(null);
    }
  }, [open, defaultClientId, defaultConnectorType, clients]);

  if (!open) return null;

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!clientId) {
      setError("Please select a client first.");
      return;
    }
    const normalized = normalizeUrl(url);
    if (!normalized || !extractDomain(normalized).includes(".")) {
      setError("Please enter a valid website URL (e.g., https://example.com).");
      return;
    }
    const isReadOnly = connectorType === "crawler_only";
    const website: ManagedWebsite = {
      id: `web-${Date.now()}`,
      domain: extractDomain(normalized),
      url: normalized,
      connectorType,
      endpointOrRepo: endpointOrRepo.trim() || undefined,
      // Prototype UI never persists or verifies secrets client-side; keep honest pending status.
      status: isReadOnly ? "crawler_only" : "pending_oauth",
      seoScore: null,
    };
    onConnect(clientId, website);
    onClose();
  }

  return (
    <div className="bz-modal-backdrop" role="dialog" aria-modal="true" aria-label="Connect Website">
      <div className="bz-modal">
        <div className="bz-modal-header">
          <div className="bz-modal-title-row">
            <span className="bz-modal-icon blue">
              <IconGlobe size={20} />
            </span>
            <div>
              <h3>Connect Client Website</h3>
              <p>Connect WordPress, Laravel, Next.js/GitHub, REST API, or read-only crawler.</p>
            </div>
          </div>
          <button type="button" className="bz-modal-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>

        <form onSubmit={handleSubmit} className="bz-modal-form">
          <div className="bz-form-grid">
            <label className="bz-field bz-span-2" htmlFor="connect-web-client">
              <span>Select Client *</span>
              <select
                id="connect-web-client"
                name="clientId"
                value={clientId}
                onChange={(e) => setClientId(e.target.value)}
              >
                {clients.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.location})
                  </option>
                ))}
              </select>
            </label>

            <label className="bz-field bz-span-2" htmlFor="connect-web-url">
              <span>Website URL *</span>
              <input
                id="connect-web-url"
                name="websiteUrl"
                type="text"
                autoComplete="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://clientwebsite.com"
                autoFocus
              />
            </label>

            <label className="bz-field bz-span-2" htmlFor="connect-web-type">
              <span>Website Platform / Connector</span>
              <select
                id="connect-web-type"
                name="connectorType"
                value={connectorType}
                onChange={(e) => setConnectorType(e.target.value as WebsiteConnectorType)}
              >
                {(Object.keys(CONNECTOR_LABELS) as WebsiteConnectorType[]).map((key) => (
                  <option key={key} value={key}>
                    {CONNECTOR_LABELS[key]}
                  </option>
                ))}
              </select>
            </label>

            {connectorType !== "crawler_only" && (
              <>
                <label className="bz-field bz-span-2" htmlFor="connect-web-endpoint">
                  <span>
                    {connectorType === "nextjs"
                      ? "GitHub Repository URL"
                      : "REST API / Webhook Endpoint"}
                  </span>
                  <input
                    id="connect-web-endpoint"
                    name="endpointOrRepo"
                    type="text"
                    autoComplete="off"
                    value={endpointOrRepo}
                    onChange={(e) => setEndpointOrRepo(e.target.value)}
                    placeholder={
                      connectorType === "nextjs"
                        ? "https://github.com/org/repo"
                        : "https://clientwebsite.com/wp-json/wp/v2"
                    }
                  />
                </label>

                <label className="bz-field bz-span-2" htmlFor="connect-web-secret">
                  <span>API Key / Application Password (Optional)</span>
                  <input
                    id="connect-web-secret"
                    name="apiSecret"
                    type="password"
                    autoComplete="new-password"
                    value={apiSecret}
                    onChange={(e) => setApiSecret(e.target.value)}
                    placeholder="Never stored in browser — encrypted server-side"
                  />
                  <small className="bz-hint">
                    Prototype notice: Leave blank here and complete encrypted server-side credential entry in{" "}
                    <Link href="/integrations">Integrations</Link>. We do not persist secrets in localStorage, so this site remains <strong>Setup Pending</strong> until verified server-side.
                  </small>
                </label>
              </>
            )}
          </div>

          {error && <p className="bz-form-error">{error}</p>}

          <div className="bz-modal-actions">
            <button type="button" className="bz-btn-ghost" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="bz-btn-primary">
              Connect Website
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

interface ConnectGmbModalProps {
  open: boolean;
  clients: ManagedClient[];
  defaultClientId: string;
  onClose: () => void;
  onConnect: (clientId: string, profile: ManagedGmbProfile) => void;
}

export function ConnectGmbModal({
  open,
  clients,
  defaultClientId,
  onClose,
  onConnect,
}: ConnectGmbModalProps) {
  const [clientId, setClientId] = useState(defaultClientId);
  const [businessName, setBusinessName] = useState("");
  const [location, setLocation] = useState("");
  const [category, setCategory] = useState("");
  const [shareLink, setShareLink] = useState("");
  const [locationsCount, setLocationsCount] = useState(1);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      const target = clients.find((c) => c.id === defaultClientId) || clients[0];
      setClientId(target?.id || "");
      setBusinessName(target?.gmb?.businessName || target?.name || "");
      setLocation(target?.gmb?.location || target?.location || "");
      setCategory(target?.gmb?.category || target?.industry || "");
      setShareLink(target?.gmb?.shareLink || "");
      setLocationsCount(target?.gmb?.locationsCount || 1);
      setError(null);
    }
  }, [open, defaultClientId, clients]);

  if (!open) return null;

  function handleClientChange(nextId: string) {
    setClientId(nextId);
    const target = clients.find((c) => c.id === nextId);
    if (target) {
      setBusinessName(target.gmb?.businessName || target.name);
      setLocation(target.gmb?.location || target.location);
      setCategory(target.gmb?.category || target.industry);
      setShareLink(target.gmb?.shareLink || "");
      setLocationsCount(target.gmb?.locationsCount || 1);
    }
  }

  function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!clientId) {
      setError("Please select a client.");
      return;
    }
    if (!businessName.trim()) {
      setError("Google Business Profile name is required.");
      return;
    }
    onConnect(clientId, {
      businessName: businessName.trim(),
      location: location.trim() || "India",
      category: category.trim() || undefined,
      shareLink: shareLink.trim(),
      locationsCount: Math.max(1, Number(locationsCount) || 1),
      status: "share_link_saved",
      lastCheckedAt: new Date().toISOString(),
    });
    onClose();
  }

  return (
    <div
      className="bz-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Connect Google Business Profile"
    >
      <div className="bz-modal">
        <div className="bz-modal-header">
          <div className="bz-modal-title-row">
            <span className="bz-modal-icon green">
              <GmbPinIcon size={22} />
            </span>
            <div>
              <h3>Connect Google Business Profile (GMB)</h3>
              <p>Link a client&apos;s Google profile via OAuth 2.0 or save share link for Local SEO audits.</p>
            </div>
          </div>
          <button type="button" className="bz-modal-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>

        <div className="bz-oauth-callout">
          <div className="bz-oauth-callout-left">
            <GoogleBadgeIcon size={22} />
            <div>
              <strong>Live Google OAuth 2.0 Connection</strong>
              <span>Pulls real categories, services, reviews &amp; insights via Business Profile API.</span>
            </div>
          </div>
          <Link href="/integrations" className="bz-btn-google">
            Connect via Google
          </Link>
        </div>

        <div className="bz-divider-label">
          <span>OR SAVE PROFILE DETAILS (READ-ONLY AUDIT)</span>
        </div>

        <form onSubmit={handleSave} className="bz-modal-form">
          <div className="bz-form-grid">
            <label className="bz-field bz-span-2" htmlFor="connect-gmb-client">
              <span>Select Client *</span>
              <select
                id="connect-gmb-client"
                name="gmbClientId"
                value={clientId}
                onChange={(e) => handleClientChange(e.target.value)}
              >
                {clients.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.location})
                  </option>
                ))}
              </select>
            </label>

            <label className="bz-field bz-span-2" htmlFor="connect-gmb-name">
              <span>Google Profile Business Name *</span>
              <input
                id="connect-gmb-name"
                name="gmbBusinessName"
                type="text"
                autoComplete="organization"
                value={businessName}
                onChange={(e) => setBusinessName(e.target.value)}
                placeholder="Exact business name on Google Maps"
              />
            </label>

            <label className="bz-field" htmlFor="connect-gmb-location">
              <span>Primary Location / City</span>
              <input
                id="connect-gmb-location"
                name="gmbLocation"
                type="text"
                autoComplete="address-level2"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="e.g., Hisar, Haryana"
              />
            </label>

            <label className="bz-field" htmlFor="connect-gmb-count">
              <span>Locations Count</span>
              <input
                id="connect-gmb-count"
                name="locationsCount"
                type="number"
                min={1}
                value={locationsCount}
                onChange={(e) => setLocationsCount(Number(e.target.value))}
              />
            </label>

            <label className="bz-field bz-span-2" htmlFor="connect-gmb-category">
              <span>Primary Category</span>
              <input
                id="connect-gmb-category"
                name="gmbCategory"
                type="text"
                autoComplete="off"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="e.g., Software Company, Dental Clinic"
              />
            </label>

            <label className="bz-field bz-span-2" htmlFor="connect-gmb-sharelink">
              <span>Google Business Profile Share Link / Maps URL</span>
              <input
                id="connect-gmb-sharelink"
                name="gmbShareLink"
                type="text"
                autoComplete="url"
                value={shareLink}
                onChange={(e) => setShareLink(e.target.value)}
                placeholder="https://share.google/..."
              />
              <small className="bz-hint">
                Saved as <strong>OAuth Pending</strong> until you authorize Google Business Profile API scopes in{" "}
                <Link href="/integrations">Integrations</Link>.
              </small>
            </label>
          </div>

          {error && <p className="bz-form-error">{error}</p>}

          <div className="bz-modal-actions">
            <button type="button" className="bz-btn-ghost" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="bz-btn-primary">
              Save GMB Profile
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

interface ClientDetailModalProps {
  client: ManagedClient | null;
  onClose: () => void;
  onOpenConnectWebsite: (clientId: string) => void;
  onOpenConnectGmb: (clientId: string) => void;
  onDeleteClient: (clientId: string) => void;
}

export function ClientDetailModal({
  client,
  onClose,
  onOpenConnectWebsite,
  onOpenConnectGmb,
  onDeleteClient,
}: ClientDetailModalProps) {
  if (!client) return null;

  return (
    <div className="bz-modal-backdrop" role="dialog" aria-modal="true" aria-label={client.name}>
      <div className="bz-modal bz-modal-wide">
        <div className="bz-modal-header">
          <div className="bz-modal-title-row">
            <span className="bz-avatar bz-avatar-lg" style={{ background: client.avatarColor }}>
              {client.name
                .split(/\s+/)
                .slice(0, 2)
                .map((w) => w[0]?.toUpperCase() || "")
                .join("")}
            </span>
            <div>
              <h3>{client.name}</h3>
              <p>
                {client.industry} · {client.location}
                {client.email ? ` · ${client.email}` : ""}
              </p>
            </div>
          </div>
          <button type="button" className="bz-modal-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>

        <div className="bz-detail-grid">
          <div className="bz-detail-box">
            <div className="bz-detail-box-head">
              <h4>Websites ({client.websites.length})</h4>
              <button
                type="button"
                className="bz-chip-btn"
                onClick={() => {
                  onClose();
                  onOpenConnectWebsite(client.id);
                }}
              >
                + Connect Website
              </button>
            </div>
            {client.websites.length === 0 ? (
              <p className="bz-muted-text">No website connected yet.</p>
            ) : (
              <div className="bz-detail-list">
                {client.websites.map((w) => (
                  <div key={w.id} className="bz-detail-item">
                    <div>
                      <a href={w.url} target="_blank" rel="noreferrer" className="bz-domain-link">
                        {w.domain} <IconExternal size={12} />
                      </a>
                      <div className="bz-sub-text">
                        {CONNECTOR_LABELS[w.connectorType]} ·{" "}
                        {w.seoScore !== null ? `Health ${w.seoScore}%` : "Audit pending"}
                      </div>
                    </div>
                    <span className={`bz-status-pill ${w.status === "connected" ? "ok" : "warn"}`}>
                      {w.status === "connected"
                        ? "Connected"
                        : w.status === "crawler_only"
                        ? "Read-only"
                        : "Setup Pending"}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="bz-detail-box">
            <div className="bz-detail-box-head">
              <h4>Google Business Profile</h4>
              <button
                type="button"
                className="bz-chip-btn green"
                onClick={() => {
                  onClose();
                  onOpenConnectGmb(client.id);
                }}
              >
                {client.gmb ? "Manage GMB" : "+ Connect GMB"}
              </button>
            </div>
            {!client.gmb ? (
              <p className="bz-muted-text">Google Business Profile not connected yet.</p>
            ) : (
              <div className="bz-detail-list">
                <div className="bz-detail-item">
                  <div>
                    <strong>{client.gmb.businessName}</strong>
                    <div className="bz-sub-text">
                      {client.gmb.location} · {client.gmb.locationsCount} Location(s)
                    </div>
                    {client.gmb.shareLink && (
                      <a
                        href={client.gmb.shareLink}
                        target="_blank"
                        rel="noreferrer"
                        className="bz-domain-link"
                        style={{ marginTop: 4, display: "inline-flex" }}
                      >
                        Open Profile Link <IconExternal size={12} />
                      </a>
                    )}
                  </div>
                  <span
                    className={`bz-status-pill ${
                      client.gmb.status === "oauth_connected" ? "ok" : "warn"
                    }`}
                  >
                    {client.gmb.status === "oauth_connected"
                      ? "OAuth Connected"
                      : "OAuth Pending"}
                  </span>
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="bz-detail-box" style={{ marginTop: 14 }}>
          <div className="bz-detail-box-head">
            <h4>Connected Engines &amp; Workspaces</h4>
            <div className="bz-int-row">
              {client.integrations.map((k) => (
                <IntegrationMiniIcon key={k} kind={k} />
              ))}
            </div>
          </div>
          <div className="bz-quick-links">
            <Link href="/agents" className="bz-link-pill">
              AI Agents (/agents)
            </Link>
            <Link href="/content" className="bz-link-pill">
              Content Studio (/content)
            </Link>
            <Link href="/aeo" className="bz-link-pill">
              AEO Engine (/aeo)
            </Link>
            <Link href="/geo" className="bz-link-pill">
              GEO Engine (/geo)
            </Link>
            <Link href="/integrations" className="bz-link-pill">
              OAuth &amp; GitHub (/integrations)
            </Link>
          </div>
        </div>

        <div className="bz-modal-actions bz-space-between">
          <button
            type="button"
            className="bz-btn-danger-ghost"
            onClick={() => {
              onDeleteClient(client.id);
              onClose();
            }}
          >
            Remove Client
          </button>
          <button type="button" className="bz-btn-primary" onClick={onClose}>
            Done
          </button>
        </div>
      </div>
    </div>
  );
}
