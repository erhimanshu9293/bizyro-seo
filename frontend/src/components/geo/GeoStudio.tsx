"use client";

import React, { useState } from "react";
import Link from "next/link";
import { geoApi, type GeoAnalysisResponse } from "../../lib/geoApi";
import {
  BizyroLogoMark,
  IconBolt,
  IconBot,
  IconChart,
  IconDashboard,
  IconGlobe,
  IconLayers,
  IconPen,
} from "../control-panel/ControlPanelIcons";

export function GeoStudio() {
  const [websiteId, setWebsiteId] = useState<number>(1);
  const [token, setToken] = useState<string>("");
  const [result, setResult] = useState<GeoAnalysisResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleRunGeo() {
    setError(null);
    try {
      const data = await geoApi.analyze(websiteId, token);
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div className="bz-shell">
      <aside className="bz-sidebar" aria-label="GEO Engine navigation">
        <div className="bz-brand">
          <BizyroLogoMark size={36} />
          <div>
            <div className="bz-brand-name">BIZYRO AI</div>
            <div className="bz-brand-tag">GEO Engine</div>
          </div>
        </div>

        <nav className="bz-nav">
          <Link href="/" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconDashboard size={17} /> <span>Back to Control Panel</span>
          </Link>
          <Link href="/content" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconPen size={17} /> <span>Content Studio</span>
          </Link>
          <Link href="/aeo" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconChart size={17} /> <span>AEO Engine</span>
          </Link>
          <span className="bz-nav-btn active">
            <IconGlobe size={17} /> <span>GEO Engine</span>
          </span>
          <Link href="/agents" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconBot size={17} /> <span>AI Agents (16)</span>
          </Link>
          <Link href="/integrations" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconLayers size={17} /> <span>Integrations</span>
          </Link>
        </nav>

        <div className="bz-sidebar-promo">
          <div className="bz-promo-icon">
            <IconBolt size={20} />
          </div>
          <div>
            <strong>AI Search Visibility</strong>
            <span>Observation-backed only</span>
          </div>
        </div>
      </aside>

      <main className="bz-main">
        <header className="bz-topbar">
          <div>
            <h1 className="bz-title">GEO Management (Generative Engine Optimization)</h1>
            <p className="bz-subtitle">
              AI search visibility across ChatGPT, Google Gemini, Perplexity, and Microsoft Copilot, plus AI crawler accessibility.
            </p>
          </div>
          <div className="bz-topbar-right">
            <Link href="/" className="bz-btn-ghost">
              ← Control Panel
            </Link>
          </div>
        </header>

        <section className="bz-section-stack">
          <div className="bz-card bz-secondary-card">
            <form
              className="bz-agent-controls"
              onSubmit={(e) => {
                e.preventDefault();
                void handleRunGeo();
              }}
            >
              <label className="bz-field" htmlFor="geo-website-id">
                <span>Website ID</span>
                <input
                  id="geo-website-id"
                  name="websiteId"
                  aria-label="Website ID"
                  type="number"
                  value={websiteId}
                  onChange={(e) => setWebsiteId(Number(e.target.value))}
                  style={{ width: 120 }}
                />
              </label>
              <label className="bz-field" htmlFor="geo-jwt-token" style={{ flex: 1, minWidth: 240 }}>
                <span>JWT Token</span>
                <input
                  id="geo-jwt-token"
                  name="jwtToken"
                  aria-label="JWT Token"
                  type="password"
                  autoComplete="off"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="Paste gateway Bearer JWT (required when backend runs)"
                />
              </label>
              <button type="submit" className="bz-btn-primary">
                Run GEO Analysis
              </button>
            </form>

            {error && (
              <div role="alert" className="bz-error-banner">
                {error}
              </div>
            )}
          </div>

          {result && (
            <div data-testid="geo-results" className="bz-section-stack">
              <div className="bz-card bz-secondary-card">
                <h2 className="bz-section-title" style={{ marginBottom: 12 }}>
                  Platform Visibility ({result.measurement_date})
                </h2>
                <div className="bz-detail-list">
                  {result.platform_visibility.map((p) => (
                    <div key={p.platform} className="bz-detail-item">
                      <div>
                        <strong style={{ textTransform: "capitalize" }}>{p.platform}</strong>
                        <div className="bz-sub-text">{p.observation_status}</div>
                      </div>
                      <span className={`bz-status-pill ${p.visibility_score !== null ? "ok" : "neutral"}`}>
                        {p.visibility_score !== null ? `${p.visibility_score}%` : "No observations recorded"}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="bz-card bz-secondary-card">
                <h2 className="bz-section-title" style={{ marginBottom: 12 }}>
                  AI Crawler Accessibility
                </h2>
                <div className="bz-detail-list">
                  {Object.entries(result.crawler_accessibility.crawlers).map(([bot, status]) => (
                    <div key={bot} className="bz-detail-item">
                      <strong>{bot}</strong>
                      <span className={`bz-status-pill ${status === "disallowed" ? "danger" : "ok"}`}>
                        {status}
                      </span>
                    </div>
                  ))}
                </div>
                <p className="bz-sub-text" style={{ marginTop: 10 }}>
                  {result.crawler_accessibility.disclaimer}
                </p>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
