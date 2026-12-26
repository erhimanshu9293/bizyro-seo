"use client";

import React, { useState } from "react";
import Link from "next/link";
import { aeoApi, type AeoAnalysisResponse } from "../../lib/aeoApi";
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

export function AeoStudio() {
  const [websiteId, setWebsiteId] = useState<number>(1);
  const [token, setToken] = useState<string>("");
  const [result, setResult] = useState<AeoAnalysisResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleRunAeo() {
    setError(null);
    try {
      const data = await aeoApi.analyze(websiteId, token);
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div className="bz-shell">
      <aside className="bz-sidebar" aria-label="AEO Engine navigation">
        <div className="bz-brand">
          <BizyroLogoMark size={36} />
          <div>
            <div className="bz-brand-name">BIZYRO AI</div>
            <div className="bz-brand-tag">AEO Engine</div>
          </div>
        </div>

        <nav className="bz-nav">
          <Link href="/" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconDashboard size={17} /> <span>Back to Control Panel</span>
          </Link>
          <Link href="/content" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconPen size={17} /> <span>Content Studio</span>
          </Link>
          <span className="bz-nav-btn active">
            <IconChart size={17} /> <span>AEO Engine</span>
          </span>
          <Link href="/geo" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconGlobe size={17} /> <span>GEO Engine</span>
          </Link>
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
            <strong>Evidence-Traceable Q&amp;A</strong>
            <span>Zero fabricated rankings</span>
          </div>
        </div>
      </aside>

      <main className="bz-main">
        <header className="bz-topbar">
          <div>
            <h1 className="bz-title">AEO Management (Answer Engine Optimization)</h1>
            <p className="bz-subtitle">
              Question discovery, evidence-traceable answers, entity clarity, schema intelligence, and answer-readiness scoring.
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
                void handleRunAeo();
              }}
            >
              <label className="bz-field" htmlFor="aeo-website-id">
                <span>Website ID</span>
                <input
                  id="aeo-website-id"
                  name="websiteId"
                  aria-label="Website ID"
                  type="number"
                  value={websiteId}
                  onChange={(e) => setWebsiteId(Number(e.target.value))}
                  style={{ width: 120 }}
                />
              </label>
              <label className="bz-field" htmlFor="aeo-jwt-token" style={{ flex: 1, minWidth: 240 }}>
                <span>JWT Token</span>
                <input
                  id="aeo-jwt-token"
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
                Run AEO Analysis
              </button>
            </form>

            {error && (
              <div role="alert" className="bz-error-banner">
                {error}
              </div>
            )}
          </div>

          {result && (
            <div data-testid="aeo-results" className="bz-section-stack">
              <div className="bz-card bz-secondary-card">
                <h2 className="bz-section-title">
                  Answer Readiness Score: {result.answer_readiness.answer_readiness_score} / 100
                </h2>
                <p className="bz-sub-text" style={{ marginTop: 6 }}>
                  {result.answer_readiness.disclaimer}
                </p>
              </div>

              <div className="bz-card bz-secondary-card">
                <h2 className="bz-section-title" style={{ marginBottom: 12 }}>
                  Evidence-Traceable Answers ({result.answers.length})
                </h2>
                <div className="bz-detail-list">
                  {result.answers.map((ans, idx) => (
                    <div key={idx} className="bz-detail-item" style={{ flexDirection: "column", alignItems: "flex-start", gap: 4 }}>
                      <strong style={{ fontSize: 13.5 }}>{ans.question}</strong>
                      <p style={{ margin: 0, fontSize: 13, color: "#334155" }}>
                        {ans.answer ?? "Insufficient evidence in website content."}
                      </p>
                      {ans.traceability && (
                        <p className="bz-sub-text" style={{ margin: 0 }}>
                          Source: {ans.traceability.source_url} — &ldquo;{ans.traceability.source_excerpt}&rdquo;
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              <div className="bz-card bz-secondary-card">
                <h2 className="bz-section-title" style={{ marginBottom: 6 }}>
                  Schema &amp; Entity Intelligence
                </h2>
                <p style={{ margin: "0 0 6px", fontSize: 13.5 }}>
                  Entity Clarity Score: <strong>{result.entity_clarity.entity_clarity_score}</strong>
                </p>
                <p className="bz-sub-text" style={{ margin: 0 }}>
                  {result.schema_recommendations.disclaimer}
                </p>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
