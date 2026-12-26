"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { getInitials, type ManagedClient } from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000/api";
import {
  GmbPinIcon,
  GoogleBadgeIcon,
  IconChart,
  IconCheckCircle,
  IconExternal,
  IconFile,
  IconMapPin,
  IconPlus,
  IconSearch,
} from "./ControlPanelIcons";

interface GmbViewProps {
  clients: ManagedClient[];
  pilotAuditResult: string | null;
  onRunPilotAudit: () => void;
  onOpenConnectGmb: (clientId?: string) => void;
  onSyncNote: () => void;
}

type GmbSubTab = "profiles" | "accounts" | "reviews" | "local_seo" | "audits";

export function GmbView({
  clients,
  pilotAuditResult,
  onRunPilotAudit,
  onOpenConnectGmb,
  onSyncNote,
}: GmbViewProps) {
  const [subTab, setSubTab] = useState<GmbSubTab>("profiles");
  const [clientFilter, setClientFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState<"all" | "oauth_connected" | "share_link_saved" | "not_connected">("all");
  const [search, setSearch] = useState("");
  const [googleKeysReady, setGoogleKeysReady] = useState<boolean>(false);
  const [gbpAuthorizedCount, setGbpAuthorizedCount] = useState<number>(0);
  const [redirectUri, setRedirectUri] = useState<string>("");
  const [oauthUrlMsg, setOauthUrlMsg] = useState<{ kind: "ok" | "err"; text: string; url?: string } | null>(null);
  const [startingOauth, setStartingOauth] = useState(false);

  useEffect(() => {
    fetch(`${API_BASE}/live/credentials-status`)
      .then((r) => (r.ok ? r.json() : null))
      .then((json) => {
        if (json) {
          setGoogleKeysReady(Boolean(json.google_oauth));
          setRedirectUri(String(json.local_callback_uri || json.redirect_uris || ""));
        }
      })
      .catch(() => {});

    fetch(`${API_BASE}/live/google/status`)
      .then((r) => (r.ok ? r.json() : null))
      .then((json) => {
        if (json) setGbpAuthorizedCount(Number(json.connected_count || 0));
      })
      .catch(() => {});

    const params = new URLSearchParams(window.location.search);
    const oauthState = params.get("oauth");
    if (oauthState === "connected") {
      setOauthUrlMsg({
        kind: "ok",
        text: "Google Business Profile authorized! Encrypted tokens saved in MySQL.",
      });
    } else if (oauthState === "error") {
      setOauthUrlMsg({
        kind: "err",
        text: `Google OAuth did not complete (${params.get("reason") || "cancelled"}).`,
      });
    }
  }, []);

  async function handleStartGoogleSignIn() {
    setStartingOauth(true);
    setOauthUrlMsg(null);
    try {
      const res = await fetch(`${API_BASE}/live/google/start?provider=google_business_profile`);
      const json = await res.json();
      if (!res.ok || !json.auth_url) {
        throw new Error(json.detail || json.error || "Failed to generate Google OAuth URL");
      }
      setOauthUrlMsg({
        kind: "ok",
        text: `Real PKCE OAuth URL generated! Callback URI: ${json.redirect_uri} (add this in Google Cloud Console before clicking Allow).`,
        url: json.auth_url,
      });
      window.open(json.auth_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setOauthUrlMsg({
        kind: "err",
        text: err instanceof Error ? err.message : String(err),
      });
    } finally {
      setStartingOauth(false);
    }
  }

  const metrics = useMemo(() => {
    const oauthConnected = clients.filter((c) => c.gmb?.status === "oauth_connected").length;
    const totalProfiles = clients.filter((c) => c.gmb !== null).length;
    const totalLocations = clients.reduce((sum, c) => sum + (c.gmb?.locationsCount ?? 0), 0);
    return { oauthConnected, totalProfiles, totalLocations };
  }, [clients]);

  const hasOauthAuthorization = metrics.oauthConnected > 0 || gbpAuthorizedCount > 0;

  const filteredClients = useMemo(() => {
    const q = search.trim().toLowerCase();
    return clients.filter((c) => {
      if (clientFilter !== "all" && c.id !== clientFilter) return false;
      const st = c.gmb ? c.gmb.status : "not_connected";
      if (statusFilter !== "all" && st !== statusFilter) return false;
      if (!q) return true;
      return (
        c.name.toLowerCase().includes(q) ||
        c.location.toLowerCase().includes(q) ||
        (c.gmb?.businessName.toLowerCase().includes(q) ?? false) ||
        (c.gmb?.location.toLowerCase().includes(q) ?? false)
      );
    });
  }, [clients, clientFilter, statusFilter, search]);

  return (
    <div className="bz-section-stack">
      {/* 6 KPI Cards matching GMB mockup — honest placeholders when OAuth not live */}
      <section className="bz-kpi-grid" aria-label="Google Business Profile metrics">
        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon blue"><GoogleBadgeIcon size={18} /></span>
            <span className="bz-kpi-label">Connected Google Accounts</span>
          </div>
          <div className="bz-kpi-value">{Math.max(metrics.oauthConnected, gbpAuthorizedCount)}</div>
          <div className={`bz-kpi-foot ${googleKeysReady || gbpAuthorizedCount > 0 ? "ok" : "warn"}`}>
            {gbpAuthorizedCount > 0 || metrics.oauthConnected > 0
              ? "OAuth active ✓"
              : googleKeysReady
              ? "App Keys ✓ · Sign-in pending"
              : "Connect OAuth"}
          </div>
        </div>

        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon blue"><IconMapPin size={18} /></span>
            <span className="bz-kpi-label">Total Business Profiles</span>
          </div>
          <div className="bz-kpi-value">{metrics.totalProfiles}</div>
          <div className="bz-kpi-foot ok">{clients.length} client(s) total</div>
        </div>

        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon emerald"><IconCheckCircle size={18} /></span>
            <span className="bz-kpi-label">Saved Locations</span>
          </div>
          <div className="bz-kpi-value">{metrics.totalLocations}</div>
          <div className="bz-kpi-chip ok">
            {hasOauthAuthorization ? "OAuth ready" : "OAuth pending"}
          </div>
        </div>

        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon amber">★</span>
            <span className="bz-kpi-label">Total Reviews</span>
          </div>
          <div className="bz-kpi-value bz-kpi-text">—</div>
          <div className="bz-kpi-foot muted">Requires GBP OAuth</div>
        </div>

        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon purple"><IconChart size={18} /></span>
            <span className="bz-kpi-label">Avg. Rating</span>
          </div>
          <div className="bz-kpi-value bz-kpi-text">—</div>
          <div className="bz-kpi-foot muted">No fabricated ratings</div>
        </div>

        <div className="bz-kpi-card bz-kpi-static">
          <div className="bz-kpi-head">
            <span className="bz-kpi-icon violet"><IconFile size={18} /></span>
            <span className="bz-kpi-label">Unreplied Reviews</span>
          </div>
          <div className="bz-kpi-value bz-kpi-text">—</div>
          <div className="bz-kpi-chip warn">Connect Google</div>
        </div>
      </section>

      {/* Main 2-column area */}
      <div className="bz-content-grid">
        <div className="bz-card bz-main-card">
          <div className="bz-tabs-bar">
            <div className="bz-tabs" role="tablist">
              <button type="button" className={`bz-tab ${subTab === "profiles" ? "active" : ""}`} onClick={() => setSubTab("profiles")}>
                Business Profiles
              </button>
              <button type="button" className={`bz-tab ${subTab === "accounts" ? "active" : ""}`} onClick={() => setSubTab("accounts")}>
                Google Accounts
              </button>
              <button type="button" className={`bz-tab ${subTab === "reviews" ? "active" : ""}`} onClick={() => setSubTab("reviews")}>
                Review Management
              </button>
              <button type="button" className={`bz-tab ${subTab === "local_seo" ? "active" : ""}`} onClick={() => setSubTab("local_seo")}>
                Local SEO
              </button>
              <button type="button" className={`bz-tab ${subTab === "audits" ? "active" : ""}`} onClick={() => setSubTab("audits")}>
                Audit History
              </button>
            </div>
            <Link href="/integrations" className="bz-btn-primary bz-btn-sm">
              <IconPlus size={14} /> Connect Google Account
            </Link>
          </div>

          <div className="bz-toolbar">
            <div>
              <h2 className="bz-section-title">All Business Profiles ({metrics.totalProfiles})</h2>
              <p className="bz-section-sub">
                Manage all Google Business Profiles (GMB) locations across clients.
              </p>
            </div>

            <div className="bz-toolbar-controls">
              <select
                className="bz-select"
                value={clientFilter}
                onChange={(e) => setClientFilter(e.target.value)}
                aria-label="Filter GMB by client"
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
                aria-label="Filter GMB by status"
              >
                <option value="all">All Status</option>
                <option value="oauth_connected">OAuth Connected</option>
                <option value="share_link_saved">OAuth Pending</option>
                <option value="not_connected">Not Connected</option>
              </select>

              <div className="bz-inline-search">
                <IconSearch size={15} />
                <input
                  id="gmb-search-input"
                  name="gmbSearch"
                  aria-label="Search business or location"
                  type="text"
                  placeholder="Search business or location..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>
            </div>
          </div>

          {/* Clear 2-Step OAuth Status Banner */}
          <div className="bz-pilot-banner" style={{ marginBottom: 12 }}>
            <div>
              <strong>Why it still shows &ldquo;OAuth Pending&rdquo; (2-Step Google Auth):</strong>
              <p style={{ marginTop: 4 }}>
                <strong>Step 1 — App OAuth Keys:</strong>{" "}
                {googleKeysReady ? (
                  <span style={{ color: "#15803d", fontWeight: 700 }}>✓ Saved &amp; Verified in .env</span>
                ) : (
                  <span style={{ color: "#b45309", fontWeight: 700 }}>Pending</span>
                )}{" "}
                · <strong>Step 2 — Account Sign-In (Refresh Token):</strong>{" "}
                <span style={{ color: hasOauthAuthorization ? "#15803d" : "#b45309", fontWeight: 700 }}>
                  {hasOauthAuthorization ? "✓ Authorized" : "Waiting for Google Consent"}
                </span>
              </p>
              <p style={{ marginTop: 3 }}>
                Reviews, ratings &amp; categories require an authorized Google account token (and Google Business Profile API access approval). Redirect URI configured:{" "}
                <code>{redirectUri || "not set"}</code>
              </p>
            </div>
            <div className="bz-pilot-banner-actions">
              <button
                type="button"
                className="bz-btn-primary bz-btn-sm"
                disabled={startingOauth}
                onClick={handleStartGoogleSignIn}
              >
                {startingOauth ? "Opening Google..." : "Sign in with Google"}
              </button>
              <button type="button" className="bz-btn-google bz-btn-sm" onClick={onRunPilotAudit}>
                Run Read-Only Local SEO Check
              </button>
              <Link href="/integrations?tab=gmb" className="bz-btn-ghost bz-btn-sm">
                Keys
              </Link>
            </div>
          </div>

          {oauthUrlMsg && (
            <div
              role="status"
              className={oauthUrlMsg.kind === "ok" ? "bz-pilot-result" : "bz-error-banner"}
              style={{ margin: "0 20px 12px" }}
            >
              <div>{oauthUrlMsg.text}</div>
              {oauthUrlMsg.url && (
                <a
                  href={oauthUrlMsg.url}
                  target="_blank"
                  rel="noreferrer"
                  className="bz-domain-link"
                  style={{ marginTop: 4, display: "inline-flex" }}
                >
                  Open Google Sign-In Page Again ↗
                </a>
              )}
            </div>
          )}

          {pilotAuditResult && (
            <p data-testid="gbp-pilot-status" className="bz-pilot-result">
              {pilotAuditResult}
            </p>
          )}

          {subTab === "profiles" && (
            <div className="bz-table-wrap">
              <table className="bz-table bz-table-compact">
                <thead>
                  <tr>
                    <th>Business Profile</th>
                    <th>Client</th>
                    <th>Category</th>
                    <th>Rating / Rev.</th>
                    <th>Local SEO</th>
                    <th>Status</th>
                    <th style={{ textAlign: "right" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredClients.map((client) => (
                    <tr key={client.id} className="bz-row">
                      <td>
                        <div className="bz-site-cell">
                          <span className="bz-avatar bz-avatar-sm" style={{ background: client.avatarColor }}>
                            {getInitials(client.gmb?.businessName || client.name)}
                          </span>
                          <div>
                            <strong style={{ fontSize: 12 }}>{client.gmb?.businessName || client.name}</strong>
                            <div className="bz-sub-text">
                              {client.gmb?.location || client.location}
                            </div>
                          </div>
                        </div>
                      </td>

                      <td>
                        <span className="bz-client-pill-btn bz-truncate-pill" title={client.name}>
                          {client.name}
                        </span>
                      </td>

                      <td>
                        <span
                          className="bz-tech-pill bz-truncate-pill"
                          title={client.gmb?.category || client.industry}
                        >
                          {client.gmb?.category || client.industry}
                        </span>
                      </td>

                      <td className="bz-muted-xs" style={{ whiteSpace: "nowrap" }}>
                        {client.gmb?.status === "oauth_connected" ? "Synced" : "— / —"}
                      </td>

                      <td>
                        <div className="bz-health" style={{ width: 64 }}>
                          <span className="bz-health-pending">Pending</span>
                          <div className="bz-bar-track">
                            <div className="bz-bar-fill empty" style={{ width: "100%" }} />
                          </div>
                        </div>
                      </td>

                      <td style={{ whiteSpace: "nowrap" }}>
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
                            ? "Connected"
                            : client.gmb
                            ? "OAuth Pending"
                            : "Not Connected"}
                        </span>
                      </td>

                      <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                        <div className="bz-row-actions">
                          {client.gmb?.shareLink && (
                            <a
                              href={client.gmb.shareLink}
                              target="_blank"
                              rel="noreferrer"
                              className="bz-icon-btn"
                              title="Open Google Profile Link"
                            >
                              <IconExternal size={13} />
                            </a>
                          )}
                          <button
                            type="button"
                            className="bz-text-action green"
                            onClick={() => onOpenConnectGmb(client.id)}
                          >
                            {client.gmb ? "Manage" : "Connect"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {subTab !== "profiles" && (
            <div className="bz-empty-panel">
              <strong>
                {subTab === "accounts"
                  ? "Connected Google Accounts"
                  : subTab === "reviews"
                  ? "Review Management & Reply Drafts"
                  : subTab === "local_seo"
                  ? "Local SEO Signals"
                  : "GMB Audit History"}
              </strong>
              <p>
                Authorize Google Business Profile API scopes via{" "}
                <Link href="/integrations">Integrations (/integrations)</Link> to load live Google accounts, customer reviews, and verified Local SEO insights. Review replies always require approval before sending.
              </p>
            </div>
          )}
        </div>

        {/* Right Rail: Connect Google Business Profile + Sync & Audit */}
        <aside className="bz-rail">
          <div className="bz-card bz-rail-card">
            <div className="bz-rail-title-row">
              <GoogleBadgeIcon size={24} />
              <div>
                <h3 className="bz-rail-title" style={{ margin: 0 }}>Connect Google Business Profile</h3>
              </div>
            </div>
            <p className="bz-rail-desc">
              Connect your Google account to access and manage business profiles (GMB).
            </p>

            <button
              type="button"
              className="bz-btn-google-solid"
              style={{ border: "none", cursor: "pointer" }}
              disabled={startingOauth}
              onClick={handleStartGoogleSignIn}
            >
              <GoogleBadgeIcon size={17} /> {startingOauth ? "Opening Google..." : "Connect with Google"}
            </button>

            <div className="bz-checklist">
              <strong>What you can do:</strong>
              <ul>
                <li><span className="bz-check-dot">✓</span> Access all your business locations</li>
                <li><span className="bz-check-dot">✓</span> View and draft replies for reviews</li>
                <li><span className="bz-check-dot">✓</span> Run Local SEO audits</li>
                <li><span className="bz-check-dot">✓</span> Get profile optimization suggestions</li>
                <li><span className="bz-check-dot">✓</span> Track local performance cleanly</li>
              </ul>
            </div>

            <button
              type="button"
              className="bz-btn-ghost"
              style={{ width: "100%", justifyContent: "center", marginTop: 10 }}
              onClick={() => onOpenConnectGmb()}
            >
              + Save Share Link / Profile
            </button>
          </div>

          <div className="bz-card bz-rail-card">
            <h3 className="bz-rail-title">Sync &amp; Audit</h3>
            <p className="bz-rail-desc">
              Keep your GMB data updated and run a Local SEO audit.
            </p>
            <div className="bz-qa-list">
              <button type="button" className="bz-btn-google" style={{ width: "100%", justifyContent: "center" }} onClick={onSyncNote}>
                ↻ Sync All Locations
              </button>
              <button type="button" className="bz-btn-ghost" style={{ width: "100%", justifyContent: "center" }} onClick={onRunPilotAudit}>
                <IconSearch size={15} /> Run Local SEO Audit
              </button>
            </div>
          </div>
        </aside>
      </div>

      {/* Bottom 5 Shortcut Cards */}
      <div className="bz-bottom-strip">
        <button type="button" className="bz-shortcut-card" onClick={onRunPilotAudit}>
          <span className="bz-shortcut-icon purple"><GmbPinIcon size={18} /></span>
          <div>
            <strong>Run GMB Audit</strong>
            <small>Completeness, NAP &amp; categories</small>
          </div>
          <span className="bz-shortcut-arrow">›</span>
        </button>

        <button type="button" className="bz-shortcut-card" onClick={() => setSubTab("reviews")}>
          <span className="bz-shortcut-icon violet">★</span>
          <div>
            <strong>Manage Reviews</strong>
            <small>View, analyze &amp; draft replies</small>
          </div>
          <span className="bz-shortcut-arrow">›</span>
        </button>

        <button type="button" className="bz-shortcut-card" onClick={() => setSubTab("local_seo")}>
          <span className="bz-shortcut-icon indigo"><IconChart size={18} /></span>
          <div>
            <strong>Local SEO Performance</strong>
            <small>Visibility &amp; opportunities</small>
          </div>
          <span className="bz-shortcut-arrow">›</span>
        </button>

        <button type="button" className="bz-shortcut-card" onClick={() => onOpenConnectGmb()}>
          <span className="bz-shortcut-icon blue"><IconMapPin size={18} /></span>
          <div>
            <strong>Optimize Profile</strong>
            <small>Improve client GMB details</small>
          </div>
          <span className="bz-shortcut-arrow">›</span>
        </button>

        <Link href="/agents" className="bz-shortcut-card">
          <span className="bz-shortcut-icon purple"><IconFile size={18} /></span>
          <div>
            <strong>Location Report</strong>
            <small>6:00 PM IST client reporting</small>
          </div>
          <span className="bz-shortcut-arrow">›</span>
        </Link>
      </div>
    </div>
  );
}
