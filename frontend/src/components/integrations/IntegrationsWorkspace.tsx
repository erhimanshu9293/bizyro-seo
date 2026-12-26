"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  BizyroLogoMark,
  GmbPinIcon,
  GoogleBadgeIcon,
  IconBolt,
  IconBot,
  IconChart,
  IconCheckCircle,
  IconDashboard,
  IconExternal,
  IconGlobe,
  IconLayers,
  IconPen,
  IntegrationMiniIcon,
} from "../control-panel/ControlPanelIcons";
import { PROVIDER_DOCS, type ProviderDoc } from "./providerDocs";
import { CredentialsModal, buildUnifiedAgencyFields } from "./CredentialsModal";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000/api";

const TABS = [
  "All Connections",
  "Google Account & OAuth",
  "Google Business Profile",
  "GitHub Connection",
  "Website Connectors",
  "Reports (Email & WhatsApp)",
] as const;

type TabName = (typeof TABS)[number];

export function IntegrationsWorkspace() {
  const [activeTab, setActiveTab] = useState<TabName>("All Connections");
  const [gatewayStatus, setGatewayStatus] = useState<"checking" | "online" | "offline">("checking");
  const [guideProvider, setGuideProvider] = useState<ProviderDoc | null>(null);
  const [credProvider, setCredProvider] = useState<ProviderDoc | null>(null);
  const [allCredsOpen, setAllCredsOpen] = useState(false);
  const [autoNotice, setAutoNotice] = useState<string | null>(null);
  const [copiedEnv, setCopiedEnv] = useState(false);
  const [credStatus, setCredStatus] = useState<Record<string, boolean>>({});
  const [testingGoogleCard, setTestingGoogleCard] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const t = params.get("tab");
    if (t === "google") setActiveTab("Google Account & OAuth");
    if (t === "gmb") setActiveTab("Google Business Profile");
    if (t === "github") setActiveTab("GitHub Connection");
    if (t === "websites") setActiveTab("Website Connectors");
    if (t === "reports") setActiveTab("Reports (Email & WhatsApp)");
  }, []);

  async function loadCredStatus() {
    try {
      const res = await fetch(`${API_BASE}/live/credentials-status`);
      if (res.ok) {
        const json = await res.json();
        setCredStatus({
          google_oauth: Boolean(json.google_oauth),
          gsc: Boolean(json.gsc),
          ga4: Boolean(json.ga4),
          gbp: Boolean(json.gbp),
          github: Boolean(json.github),
          smtp: Boolean(json.smtp),
          msggo: Boolean(json.msggo),
        });
      }
    } catch {
      // Ignore when gateway offline
    }
  }

  async function checkGateway() {
    setGatewayStatus("checking");
    try {
      const res = await fetch(`${API_BASE}/health`, { method: "GET" });
      setGatewayStatus(res.ok ? "online" : "offline");
      if (res.ok) await loadCredStatus();
    } catch {
      setGatewayStatus("offline");
    }
  }

  async function handleQuickTestGoogle() {
    setTestingGoogleCard(true);
    try {
      const res = await fetch(`${API_BASE}/live/credentials/test-google`, { method: "POST" });
      const json = await res.json();
      setAutoNotice(
        json.valid
          ? `LIVE GOOGLE VERIFIED: ${json.message} (redirect_uri: ${json.redirect_uri})`
          : `Google check failed: ${json.message}`
      );
    } catch (err) {
      setAutoNotice(`Google test error: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setTestingGoogleCard(false);
    }
  }

  useEffect(() => {
    void checkGateway();
  }, []);

  const visibleProviders =
    activeTab === "All Connections"
      ? PROVIDER_DOCS
      : PROVIDER_DOCS.filter((p) => p.category === activeTab);

  function openGuide(provider: ProviderDoc) {
    setCopiedEnv(false);
    setGuideProvider(provider);
  }

  async function copySnippet(text: string) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        const ok = document.execCommand("copy");
        ta.remove();
        if (!ok) throw new Error("Copy command rejected by browser.");
      }
      setCopiedEnv(true);
      window.setTimeout(() => setCopiedEnv(false), 2000);
    } catch {
      setCopiedEnv(false);
      setAutoNotice("Clipboard access blocked by browser — copy the snippet manually.");
    }
  }

  function renderConnectAction(provider: ProviderDoc) {
    const isExternal = provider.directAppHref.startsWith("http");
    const label =
      provider.id === "gbp"
        ? "Connect GMB"
        : provider.id === "wordpress"
        ? "Connect WordPress"
        : provider.id === "laravel"
        ? "Connect Laravel"
        : provider.id === "github"
        ? "Link GitHub Repo"
        : provider.id === "gsc"
        ? "Open Search Console"
        : provider.id === "ga4"
        ? "Open GA4"
        : provider.id === "google_oauth"
        ? "Open Google Cloud"
        : provider.id === "smtp"
        ? "Open Report Schedule"
        : "Configure Msggo";

    if (provider.id === "msggo") {
      return (
        <button
          type="button"
          className="bz-btn-primary bz-btn-sm"
          onClick={() => openGuide(provider)}
        >
          {label}
        </button>
      );
    }

    if (isExternal) {
      return (
        <a
          href={provider.directAppHref}
          target="_blank"
          rel="noreferrer"
          className="bz-btn-primary bz-btn-sm"
        >
          {label} <IconExternal size={12} />
        </a>
      );
    }

    return (
      <Link href={provider.directAppHref} className="bz-btn-primary bz-btn-sm">
        {label}
      </Link>
    );
  }

  return (
    <div className="bz-shell">
      {/* Sidebar */}
      <aside className="bz-sidebar" aria-label="Integrations navigation">
        <div className="bz-brand">
          <BizyroLogoMark size={36} />
          <div>
            <div className="bz-brand-name">BIZYRO AI</div>
            <div className="bz-brand-tag">Account Connection Manager</div>
          </div>
        </div>

        <nav className="bz-nav">
          <Link href="/" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconDashboard size={17} /> <span>Back to Control Panel</span>
          </Link>
          <button
            type="button"
            className="bz-nav-btn active"
            onClick={() => setActiveTab("All Connections")}
          >
            <IconLayers size={17} /> <span>Integrations</span>
          </button>
          <Link href="/agents" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconBot size={17} /> <span>AI Agents (16)</span>
          </Link>
          <Link href="/content" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconPen size={17} /> <span>Content Studio</span>
          </Link>
          <Link href="/aeo" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconChart size={17} /> <span>AEO Engine</span>
          </Link>
          <Link href="/geo" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconGlobe size={17} /> <span>GEO Engine</span>
          </Link>
        </nav>

        <div className="bz-sidebar-promo">
          <div className="bz-promo-icon">
            <IconBolt size={20} />
          </div>
          <div>
            <strong>Encrypted OAuth Vault</strong>
            <span>Tokens never saved in browser</span>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="bz-main">
        <header className="bz-topbar">
          <div>
            <h1 className="bz-title">Integrations &amp; Account Connections</h1>
            <p className="bz-subtitle">
              Click Connect to jump straight to the working setup screen, or Setup Guide for complete step-by-step documentation.
            </p>
          </div>
          <div className="bz-topbar-right">
            <span
              className={`bz-status-pill ${
                gatewayStatus === "online"
                  ? "ok"
                  : gatewayStatus === "checking"
                  ? "neutral"
                  : "warn"
              }`}
            >
              {gatewayStatus === "online"
                ? "Gateway Online"
                : gatewayStatus === "checking"
                ? "Checking Gateway..."
                : "Gateway Offline (Prototype UI)"}
            </span>
            <button type="button" className="bz-btn-ghost" onClick={checkGateway}>
              Recheck API
            </button>
            <Link href="/" className="bz-btn-primary">
              ← Control Panel
            </Link>
          </div>
        </header>

        {/* Auto-Connect & Auto-Fetch Strip */}
        <section className="bz-auto-grid" aria-label="Auto-connect and credentials options">
          <div className="bz-card bz-auto-card">
            <div className="bz-auto-head">
              <span className="bz-kpi-icon blue"><GoogleBadgeIcon size={18} /></span>
              <div>
                <strong>Auto-Discover Clients from Email</strong>
                <small>Gmail / Outlook API (`/api/discovery/*`)</small>
              </div>
            </div>
            <p>
              Ek baar Google/Microsoft OAuth connect karein — Bizyro AI automatically client names, domains, GitHub links aur GSC/GA4 invites dhoondh kar suggest karega (aapke Confirm karne par add hoga).
            </p>
            <div className="bz-provider-actions">
              <button
                type="button"
                className="bz-btn-google bz-btn-sm"
                onClick={() =>
                  setAutoNotice(
                    gatewayStatus === "online"
                      ? "Gateway online! Authorize Gmail/Outlook via /api/connections/gmail/start, then run POST /api/discovery/fetch."
                      : "Auto-Discovery needs backend gateway (localhost:4000) + GOOGLE_CLIENT_ID/SECRET. Click 'Configure All Credentials' to generate your .env.local file first."
                  )
                }
              >
                Auto-Fetch from Email
              </button>
              <button
                type="button"
                className="bz-btn-ghost bz-btn-sm"
                onClick={() => openGuide(PROVIDER_DOCS[0])}
              >
                Google OAuth Guide
              </button>
            </div>
          </div>

          <div className="bz-card bz-auto-card">
            <div className="bz-auto-head">
              <span className="bz-kpi-icon indigo"><IconBolt size={18} /></span>
              <div>
                <strong>All-in-One Credentials Vault (.env)</strong>
                <small>Google · GitHub · SMTP · Msggo WhatsApp</small>
              </div>
            </div>
            <p>
              Sabhi API keys ek hi clean form me fill karein aur <strong>1-click `.env.local` download</strong> karein (secrets browser localStorage me kabhi save nahi hote).
            </p>
            <div className="bz-provider-actions">
              <button
                type="button"
                className="bz-btn-primary bz-btn-sm"
                onClick={() => setAllCredsOpen(true)}
              >
                + Add / Edit All Credentials
              </button>
              <Link href="/?open=website" className="bz-btn-ghost bz-btn-sm">
                Auto-Add Website
              </Link>
            </div>
          </div>
        </section>

        {autoNotice && (
          <div className="bz-pilot-banner" style={{ margin: "0 0 16px" }}>
            <p style={{ margin: 0, fontSize: 12.5 }}>{autoNotice}</p>
            <button type="button" className="bz-btn-ghost bz-btn-sm" onClick={() => setAutoNotice(null)}>
              Dismiss
            </button>
          </div>
        )}

        {/* Tabs Card */}
        <div className="bz-card" style={{ padding: "0 0 18px" }}>
          <div className="bz-tabs-bar" style={{ overflowX: "auto" }}>
            <div className="bz-tabs" role="tablist">
              {TABS.map((tab) => (
                <button
                  key={tab}
                  type="button"
                  role="tab"
                  aria-selected={activeTab === tab}
                  className={`bz-tab ${activeTab === tab ? "active" : ""}`}
                  style={{ whiteSpace: "nowrap" }}
                  onClick={() => setActiveTab(tab)}
                >
                  {tab}
                </button>
              ))}
            </div>
          </div>

          <div className="bz-provider-grid">
            {visibleProviders.map((provider) => (
              <div key={provider.id} className="bz-provider-card">
                <div className="bz-provider-head">
                  <div className="bz-provider-title">
                    <span className="bz-provider-icon">
                      {provider.icon === "google" ? (
                        <GoogleBadgeIcon size={20} />
                      ) : provider.icon === "gmb" ? (
                        <GmbPinIcon size={20} />
                      ) : provider.icon === "whatsapp" ? (
                        <IconCheckCircle size={18} />
                      ) : (
                        <IntegrationMiniIcon kind={provider.icon} />
                      )}
                    </span>
                    <div>
                      <strong>{provider.name}</strong>
                      <small>{provider.category}</small>
                    </div>
                  </div>
                  <span className={`bz-status-pill ${credStatus[provider.id] ? "ok" : "warn"}`}>
                    {credStatus[provider.id] ? "Keys Saved ✓" : "Not Connected"}
                  </span>
                </div>

                <p className="bz-provider-desc">{provider.description}</p>

                <div className="bz-provider-env">
                  <code>{provider.envHint}</code>
                </div>

                <div className="bz-provider-actions">
                  {renderConnectAction(provider)}
                  <button
                    type="button"
                    className="bz-btn-google bz-btn-sm"
                    onClick={() => setCredProvider(provider)}
                  >
                    {credStatus[provider.id] ? "Edit Credentials" : "Add Credentials"}
                  </button>
                  {provider.id === "google_oauth" && gatewayStatus === "online" && credStatus.google_oauth && (
                    <button
                      type="button"
                      className="bz-btn-ghost bz-btn-sm"
                      disabled={testingGoogleCard}
                      onClick={handleQuickTestGoogle}
                    >
                      {testingGoogleCard ? "Testing..." : "Test Live"}
                    </button>
                  )}
                  <button
                    type="button"
                    className="bz-btn-ghost bz-btn-sm"
                    onClick={() => openGuide(provider)}
                  >
                    Setup Guide <IconExternal size={12} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bz-card" style={{ marginTop: 16, padding: "16px 20px" }}>
          <div className="bz-detail-box-head" style={{ marginBottom: 4 }}>
            <h3 style={{ margin: 0, fontSize: 15 }}>Quick Links</h3>
          </div>
          <div className="bz-quick-links">
            <Link href="/" className="bz-link-pill">Agency Control Panel (/)</Link>
            <Link href="/?section=websites" className="bz-link-pill">Websites Manager</Link>
            <Link href="/?section=gmb" className="bz-link-pill">GMB Manager</Link>
            <Link href="/agents" className="bz-link-pill">AI Agents Workforce (/agents)</Link>
            <Link href="/content" className="bz-link-pill">Content Studio (/content)</Link>
            <Link href="/aeo" className="bz-link-pill">AEO Studio (/aeo)</Link>
            <Link href="/geo" className="bz-link-pill">GEO Studio (/geo)</Link>
            <span className="bz-link-pill" style={{ color: "#64748b" }}>
              <IconGlobe size={12} /> API Base: {API_BASE}
            </span>
          </div>
        </div>
      </main>

      {/* Proper Interactive Setup Guide Modal */}
      {guideProvider && (
        <div
          className="bz-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label={`${guideProvider.name} Setup Guide`}
          onClick={(e) => {
            if (e.target === e.currentTarget) setGuideProvider(null);
          }}
        >
          <div className="bz-modal bz-modal-wide">
            <div className="bz-modal-header">
              <div className="bz-modal-title-row">
                <span className="bz-provider-icon" style={{ width: 42, height: 42 }}>
                  {guideProvider.icon === "google" ? (
                    <GoogleBadgeIcon size={22} />
                  ) : guideProvider.icon === "gmb" ? (
                    <GmbPinIcon size={22} />
                  ) : guideProvider.icon === "whatsapp" ? (
                    <IconCheckCircle size={20} />
                  ) : (
                    <IntegrationMiniIcon kind={guideProvider.icon} />
                  )}
                </span>
                <div>
                  <h3>{guideProvider.name} — Setup Guide</h3>
                  <p>
                    <strong>Scopes / Security:</strong> {guideProvider.scopesOrSetup}
                  </p>
                </div>
              </div>
              <button
                type="button"
                className="bz-modal-close"
                aria-label="Close setup guide"
                onClick={() => setGuideProvider(null)}
              >
                ×
              </button>
            </div>

            <div className="bz-guide-section">
              <h4>Step-by-Step Instructions</h4>
              <ol className="bz-step-list">
                {guideProvider.steps.map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ol>
            </div>

            <div className="bz-guide-section">
              <div className="bz-detail-box-head" style={{ marginBottom: 6 }}>
                <h4>Environment / Config Snippet</h4>
                <button
                  type="button"
                  className="bz-chip-btn"
                  onClick={() => copySnippet(guideProvider.envSnippet)}
                >
                  {copiedEnv ? "Copied ✓" : "Copy Snippet"}
                </button>
              </div>
              <pre className="bz-code-block">{guideProvider.envSnippet}</pre>
            </div>

            {guideProvider.importantNote && (
              <div className="bz-guide-note">
                <strong>Important:</strong> {guideProvider.importantNote}
              </div>
            )}

            <div className="bz-modal-actions bz-space-between">
              <a
                href={guideProvider.officialUrl}
                target="_blank"
                rel="noreferrer"
                className="bz-btn-google"
              >
                {guideProvider.officialLabel} <IconExternal size={13} />
              </a>

              <div style={{ display: "flex", gap: 8 }}>
                <button
                  type="button"
                  className="bz-btn-ghost"
                  onClick={() => setGuideProvider(null)}
                >
                  Close
                </button>
                {guideProvider.directAppHref.startsWith("http") ? (
                  <a
                    href={guideProvider.directAppHref}
                    target="_blank"
                    rel="noreferrer"
                    className="bz-btn-primary"
                  >
                    {guideProvider.directAppLabel} <IconExternal size={13} />
                  </a>
                ) : (
                  <Link
                    href={guideProvider.directAppHref}
                    className="bz-btn-primary"
                    onClick={() => setGuideProvider(null)}
                  >
                    {guideProvider.directAppLabel} →
                  </Link>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
      {/* Per-Provider Add Credentials Modal */}
      {credProvider && (
        <CredentialsModal
          open={Boolean(credProvider)}
          title={`${credProvider.name} — Add Credentials`}
          subtitle={`Fill required keys for ${credProvider.shortLabel} and download or copy into your backend .env`}
          fields={credProvider.fields}
          officialUrl={credProvider.officialUrl}
          officialLabel={credProvider.officialLabel}
          gatewayOnline={gatewayStatus === "online"}
          isGoogle={["google_oauth", "gsc", "ga4", "gbp"].includes(credProvider.id)}
          onClose={() => setCredProvider(null)}
          onSaved={(msg) => {
            setAutoNotice(msg);
            void loadCredStatus();
          }}
          onExported={(msg) => setAutoNotice(msg)}
        />
      )}

      {/* Unified All-in-One Agency Credentials Builder */}
      <CredentialsModal
        open={allCredsOpen}
        title="Agency Credentials Builder (.env.local)"
        subtitle="Fill Google OAuth, GitHub OAuth, SMTP Email (10 AM & 6 PM reports), and Msggo WhatsApp keys in one place."
        fields={buildUnifiedAgencyFields(PROVIDER_DOCS)}
        gatewayOnline={gatewayStatus === "online"}
        isGoogle={true}
        onClose={() => setAllCredsOpen(false)}
        onSaved={(msg) => {
          setAutoNotice(msg);
          void loadCredStatus();
        }}
        onExported={(msg) => setAutoNotice(msg)}
      />
    </div>
  );
}
