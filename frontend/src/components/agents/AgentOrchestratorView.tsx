"use client";

import React, { useState } from "react";
import Link from "next/link";
import { agentsApi, type AgentRunDetails } from "../../lib/agentsApi";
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
import { FootballPitchWorkbench } from "./FootballPitchWorkbench";

const WORKFORCE_BLUEPRINT = [
  { wave: "Wave 1", name: "website_audit_agent", role: "Full crawl & stored audit state" },
  { wave: "Wave 1", name: "keyword_research_agent", role: "Seed expansion & clustering" },
  { wave: "Wave 1", name: "sitemap_agent", role: "XML sitemap health & URL coverage" },
  { wave: "Wave 1", name: "performance_agent", role: "Core Web Vitals & speed readiness" },
  { wave: "Wave 1", name: "local_seo_agent", role: "GBP & NAP Local SEO checks" },
  { wave: "Wave 1", name: "backlinks_agent", role: "External links & citation status" },
  { wave: "Wave 1", name: "drift_monitor_agent", role: "Snapshot drift comparison" },
  { wave: "Wave 2", name: "technical_seo_agent", role: "Priority technical SEO fixes" },
  { wave: "Wave 2", name: "schema_agent", role: "JSON-LD Schema.org validation" },
  { wave: "Wave 2", name: "content_research_agent", role: "E-E-A-T & content briefs" },
  { wave: "Wave 2", name: "internal_linking_agent", role: "Anchor text & link mapping" },
  { wave: "Wave 2", name: "aeo_agent", role: "Answer Engine Optimization Q&A" },
  { wave: "Wave 2", name: "geo_agent", role: "AI search visibility & crawler access" },
  { wave: "Wave 3", name: "agentic_readiness_agent", role: "llms.txt & AI agent readiness" },
  { wave: "Wave 4", name: "verification_agent", role: "Quality & approval safety gate" },
  { wave: "Wave 5", name: "reporting_agent", role: "6:00 PM IST Owner & Client report" },
];

export function AgentOrchestratorView() {
  const [websiteId, setWebsiteId] = useState<number>(1);
  const [token, setToken] = useState<string>("");
  const [runDetails, setRunDetails] = useState<AgentRunDetails | null>(null);
  const [liveEvents, setLiveEvents] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  async function handleStartWorkflow() {
    setError(null);
    setLiveEvents([]);
    setRunning(true);
    try {
      const started = await agentsApi.runOrchestration(websiteId, token);
      const details = await agentsApi.getRunDetails(websiteId, started.workflow_run_id, token);
      setRunDetails(details);
      await agentsApi.streamRunEvents(websiteId, started.workflow_run_id, token, (ev) => {
        setLiveEvents((prev) => [...prev, ev]);
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(
        msg.includes("Failed to fetch")
          ? `Cannot reach Node.js API gateway (${process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000/api"}). Start backend + FastAPI + Redis/MySQL services first to execute live agent runs.`
          : msg
      );
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="bz-shell">
      <aside className="bz-sidebar" aria-label="AI Agents navigation">
        <div className="bz-brand">
          <BizyroLogoMark size={36} />
          <div>
            <div className="bz-brand-name">BIZYRO AI</div>
            <div className="bz-brand-tag">16-Agent SEO Workforce</div>
          </div>
        </div>

        <nav className="bz-nav">
          <Link href="/" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconDashboard size={17} /> <span>Back to Control Panel</span>
          </Link>
          <Link href="/agents" className="bz-nav-btn active" style={{ textDecoration: "none" }}>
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
          <Link href="/integrations" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconLayers size={17} /> <span>Integrations</span>
          </Link>
        </nav>

        <div className="bz-sidebar-promo">
          <div className="bz-promo-icon">
            <IconBolt size={20} />
          </div>
          <div>
            <strong>Autonomous Schedule</strong>
            <span>10 AM Start → 6 PM Report IST</span>
          </div>
        </div>
      </aside>

      <main className="bz-main">
        <header className="bz-topbar">
          <div>
            <h1 className="bz-title">AI Growth Manager &amp; Specialist Agents</h1>
            <p className="bz-subtitle">
              Start an autonomous SEO/AEO/GEO orchestration workflow and inspect all 16 specialist agents, dependencies, and live SSE logs.
            </p>
          </div>
          <div className="bz-topbar-right">
            <Link href="/" className="bz-btn-ghost">
              ← Control Panel
            </Link>
          </div>
        </header>

        <div className="bz-card" style={{ padding: 20, marginBottom: 18 }}>
          <form
            className="bz-agent-controls"
            onSubmit={(e) => {
              e.preventDefault();
              void handleStartWorkflow();
            }}
          >
            <label className="bz-field" htmlFor="agent-website-id">
              <span>Website ID</span>
              <input
                id="agent-website-id"
                name="websiteId"
                aria-label="Website ID"
                type="number"
                value={websiteId}
                onChange={(e) => setWebsiteId(Number(e.target.value))}
                style={{ width: 120 }}
              />
            </label>
            <label className="bz-field" htmlFor="agent-jwt-token" style={{ flex: 1, minWidth: 240 }}>
              <span>JWT Token</span>
              <input
                id="agent-jwt-token"
                name="jwtToken"
                aria-label="JWT Token"
                type="password"
                autoComplete="off"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder="Paste gateway Bearer JWT (required when backend runs)"
              />
            </label>
            <button
              type="submit"
              disabled={running}
              className="bz-btn-primary"
              style={{ alignSelf: "flex-end" }}
            >
              <IconBot size={16} /> {running ? "Running..." : "Start AI Workflow"}
            </button>
          </form>

          {error && (
            <div role="alert" className="bz-error-banner">
              {error}
            </div>
          )}
        </div>

        {/* Live Football-Team AI Agent Workbench */}
        <FootballPitchWorkbench runDetails={runDetails} />

        {/* Live Orchestration Results */}
        {runDetails && (
          <div data-testid="agent-orchestration-results" className="bz-section-stack" style={{ marginBottom: 18 }}>
            <div className="bz-card" style={{ padding: "14px 18px" }}>
              <h2 className="bz-section-title">
                Workflow Run #{runDetails.workflow_run_id} — Status: {runDetails.status} ({runDetails.run_date})
              </h2>
            </div>

            <div className="bz-card" style={{ padding: 18 }}>
              <h2 className="bz-section-title" style={{ marginBottom: 12 }}>
                Specialist Agents ({runDetails.tasks.length})
              </h2>
              <div className="bz-agent-grid">
                {runDetails.tasks.map((t) => (
                  <div key={t.id} className="bz-agent-card">
                    <div className="bz-agent-card-head">
                      <strong>{t.agent_name}</strong>
                      <span
                        className={`bz-status-pill ${
                          t.status === "completed" ? "ok" : t.status === "failed" ? "danger" : "warn"
                        }`}
                      >
                        Status: {t.status}
                      </span>
                    </div>
                    <p className="bz-sub-text">
                      Dependencies: {t.depends_on.length > 0 ? t.depends_on.join(", ") : "none"}
                    </p>
                    {t.error_message && <p className="bz-form-error">{t.error_message}</p>}
                  </div>
                ))}
              </div>
            </div>

            {liveEvents.length > 0 && (
              <div data-testid="live-sse-events" className="bz-card" style={{ padding: 18 }}>
                <h2 className="bz-section-title" style={{ marginBottom: 10 }}>
                  Live SSE Events ({liveEvents.length})
                </h2>
                <div className="bz-log-box">
                  {liveEvents.map((ev, idx) => (
                    <div key={idx} className="bz-log-line">
                      {ev}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {runDetails.logs && (
              <div className="bz-card" style={{ padding: 18 }}>
                <h2 className="bz-section-title" style={{ marginBottom: 10 }}>
                  Execution History ({runDetails.logs.length})
                </h2>
                <div className="bz-log-box">
                  {runDetails.logs.map((l) => (
                    <div key={l.id} className="bz-log-line">
                      [{l.level}] {l.stage}: {l.message}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Blueprint Grid of all 16 claude-seo inspired agents */}
        {!runDetails && (
          <div className="bz-card" style={{ padding: 18 }}>
            <div style={{ marginBottom: 14 }}>
              <h2 className="bz-section-title">Daily Autonomous Employee Team (16 Specialist Agents)</h2>
              <p className="bz-section-sub">
                Runs automatically in parallel waves at 10:00 AM IST via Celery Beat → verified → emailed to owner &amp; client at 6:00 PM IST.
              </p>
            </div>
            <div className="bz-agent-grid">
              {WORKFORCE_BLUEPRINT.map((a) => (
                <div key={a.name} className="bz-agent-card">
                  <div className="bz-agent-card-head">
                    <strong>{a.name}</strong>
                    <span className="bz-tech-pill">{a.wave}</span>
                  </div>
                  <p className="bz-sub-text">{a.role}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
