"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import type { AgentRunDetails } from "../../lib/agentsApi";

type PlayerStatus = "completed" | "running" | "queued" | "pending" | "failed";

interface PlayerStage {
  number: "01" | "02" | "03" | "04";
  agentKey: string;
  label: string;
  roleTitle: string;
  statusLabel: string;
  artifactOut: string;
  artifactMeta: string;
  artifactPayload: Record<string, unknown>;
  status: PlayerStatus;
  progress: number;
}

interface PassEvent {
  time: string;
  title: string;
  detail: string;
  kind: "pass" | "done" | "start" | "fail";
}

interface FootballPitchWorkbenchProps {
  runDetails: AgentRunDetails | null;
  targetDomain?: string;
}

const PREVIEW_STAGES: Array<{
  number: "01" | "02" | "03" | "04";
  agentKey: string;
  label: string;
  roleTitle: string;
  artifactOut: string;
  artifactMeta: string;
  artifactPayload: Record<string, unknown>;
}> = [
  {
    number: "01",
    agentKey: "website_audit_agent",
    label: "Crawl Agent",
    roleTitle: "Crawl & Collect Data",
    artifactOut: "crawl_snapshot.json",
    artifactMeta: "Sample preview artifact",
    artifactPayload: {
      mode: "simulation_preview",
      source: "website_audit_agent",
      collects: ["sitemap.xml", "robots.txt", "titles", "headings", "canonical_tags", "links"],
      note: "Connect live backend gateway + JWT to stream real crawl output.",
    },
  },
  {
    number: "02",
    agentKey: "technical_seo_agent",
    label: "SEO Agent",
    roleTitle: "SEO Analysis",
    artifactOut: "seo_audit.json",
    artifactMeta: "Sample preview artifact",
    artifactPayload: {
      mode: "simulation_preview",
      receives: "crawl_snapshot.json",
      analyzes: ["technical_seo", "schema_org", "keywords", "internal_linking"],
      note: "Real findings appear here during an active backend workflow run.",
    },
  },
  {
    number: "03",
    agentKey: "reporting_agent",
    label: "Report Agent",
    roleTitle: "Prepare Reports",
    artifactOut: "daily_report.html",
    artifactMeta: "Sample preview artifact",
    artifactPayload: {
      mode: "simulation_preview",
      receives: "seo_audit.json",
      outputs: ["owner_daily_report", "isolated_client_report"],
      scheduled_delivery: "6:00 PM IST (Asia/Kolkata)",
    },
  },
  {
    number: "04",
    agentKey: "local_seo_agent",
    label: "Next Agent",
    roleTitle: "GMB & Next Work",
    artifactOut: "action_queue.json",
    artifactMeta: "Sample preview artifact",
    artifactPayload: {
      mode: "simulation_preview",
      receives: "daily_report.html",
      next_tasks: ["gmb_local_seo_check", "approval_gated_pr", "content_brief_queue"],
      safety_policy: "Approval required before live website edits.",
    },
  },
];

function formatClock(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}m ${s.toString().padStart(2, "0")}s`;
}

function PlayerRobotSvg({ number, status }: { number: string; status: PlayerStatus }) {
  const visorColor =
    status === "completed"
      ? "#34d399"
      : status === "running"
      ? "#a78bfa"
      : status === "failed"
      ? "#f87171"
      : "#60a5fa";

  return (
    <svg width="78" height="92" viewBox="0 0 80 96" fill="none" aria-hidden="true" className="bz-robot-svg">
      {/* Head */}
      <rect x="20" y="6" width="40" height="30" rx="14" fill="#f8fafc" stroke="#cbd5e1" strokeWidth="1.5" />
      <rect x="26" y="13" width="28" height="16" rx="7" fill="#0f172a" />
      <circle cx="34" cy="21" r="3" fill={visorColor} />
      <circle cx="46" cy="21" r="3" fill={visorColor} />
      <path d="M36 25c2.2 1.8 5.8 1.8 8 0" stroke={visorColor} strokeWidth="1.6" strokeLinecap="round" />
      {/* Side ear pods */}
      <rect x="15" y="16" width="5" height="10" rx="2.5" fill="#7c3aed" />
      <rect x="60" y="16" width="5" height="10" rx="2.5" fill="#7c3aed" />
      {/* Body Jersey */}
      <path d="M23 39h34l4 24H19l4-24z" fill="url(#jerseyGrad)" stroke="#c4b5fd" strokeWidth="1.2" />
      <text
        x="40"
        y="56"
        textAnchor="middle"
        fill="#ffffff"
        fontSize="13"
        fontWeight="800"
        fontFamily="system-ui, sans-serif"
      >
        {number}
      </text>
      {/* Arms */}
      <path d="M23 42l-9 10" stroke="#e2e8f0" strokeWidth="6" strokeLinecap="round" />
      <path d="M57 42l9 10" stroke="#e2e8f0" strokeWidth="6" strokeLinecap="round" />
      {/* Shorts & Legs */}
      <rect x="24" y="63" width="32" height="11" rx="3" fill="#1e1b4b" />
      <path d="M31 74l-4 14" stroke="#f8fafc" strokeWidth="6" strokeLinecap="round" />
      <path d="M49 74l4 14" stroke="#f8fafc" strokeWidth="6" strokeLinecap="round" />
      {/* Boots */}
      <ellipse cx="26" cy="89" rx="7" ry="3.5" fill="#7c3aed" />
      <ellipse cx="54" cy="89" rx="7" ry="3.5" fill="#7c3aed" />
      <defs>
        <linearGradient id="jerseyGrad" x1="20" y1="39" x2="60" y2="63" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#6d28d9" />
          <stop offset="100%" stopColor="#312e81" />
        </linearGradient>
      </defs>
    </svg>
  );
}

export function FootballPitchWorkbench({
  runDetails,
  targetDomain = "bizyrotech.com",
}: FootballPitchWorkbenchProps) {
  // Simulation preview state (ONLY used when no live runDetails exist)
  const [simActiveIndex, setSimActiveIndex] = useState(1); // 0..3
  const [simRunning, setSimRunning] = useState(true);
  const [simElapsed, setSimElapsed] = useState(0);
  const [selectedStageIdx, setSelectedStageIdx] = useState<number>(1);
  const [showLogs, setShowLogs] = useState(true);
  const timerRef = useRef<number | null>(null);

  const isLive = Boolean(runDetails);

  // Advance simulation preview every 2.8s when running and not in live mode
  useEffect(() => {
    if (isLive || !simRunning) {
      if (timerRef.current) window.clearInterval(timerRef.current);
      return;
    }
    timerRef.current = window.setInterval(() => {
      setSimActiveIndex((prev) => (prev + 1) % 4);
      setSimElapsed((prev) => prev + 3);
    }, 2800);
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current);
    };
  }, [isLive, simRunning]);

  // Build 4 player stages either from REAL backend tasks or clearly marked preview
  const stages: PlayerStage[] = useMemo(() => {
    if (runDetails) {
      const byName = new Map(runDetails.tasks.map((t) => [t.agent_name, t]));
      return PREVIEW_STAGES.map((tpl) => {
        const task = byName.get(tpl.agentKey);
        const rawStatus = task?.status ?? "pending";
        const mapped: PlayerStatus =
          rawStatus === "completed"
            ? "completed"
            : rawStatus === "running"
            ? "running"
            : rawStatus === "failed" || rawStatus === "blocked"
            ? "failed"
            : rawStatus === "queued"
            ? "queued"
            : "pending";
        return {
          ...tpl,
          status: mapped,
          statusLabel:
            mapped === "completed"
              ? "Completed"
              : mapped === "running"
              ? "Working"
              : mapped === "failed"
              ? rawStatus === "blocked"
                ? "Blocked"
                : "Failed"
              : mapped === "queued"
              ? "Queued"
              : "Pending",
          progress: mapped === "completed" ? 100 : mapped === "running" ? 60 : 0,
          artifactMeta: task ? `Live task #${task.id} (${rawStatus})` : "Awaiting task",
          artifactPayload: task
            ? {
                source: task.agent_name,
                status: task.status,
                depends_on: task.depends_on,
                result: task.result ?? null,
                error: task.error_message ?? null,
              }
            : tpl.artifactPayload,
        };
      });
    }

    return PREVIEW_STAGES.map((tpl, idx) => {
      let status: PlayerStatus = "pending";
      let statusLabel = "Pending";
      let progress = 0;
      if (idx < simActiveIndex) {
        status = "completed";
        statusLabel = "Completed";
        progress = 100;
      } else if (idx === simActiveIndex) {
        status = "running";
        statusLabel = "Working";
        progress = 62;
      } else if (idx === simActiveIndex + 1) {
        status = "queued";
        statusLabel = "Queued";
        progress = 0;
      }
      return {
        ...tpl,
        status,
        statusLabel,
        progress,
      };
    });
  }, [runDetails, simActiveIndex]);

  // Determine where the football artifact currently is (0, 1, 2, or 3)
  const ballIndex = useMemo(() => {
    if (runDetails) {
      const runningIdx = stages.findIndex((s) => s.status === "running");
      if (runningIdx >= 0) return runningIdx;
      const lastDone = stages.reduce((acc, s, i) => (s.status === "completed" ? i : acc), 0);
      return Math.min(3, lastDone);
    }
    return simActiveIndex;
  }, [runDetails, stages, simActiveIndex]);

  // Ball sits BETWEEN previous player and active player during handoff!
  const ballTranslatePercent =
    ballIndex === 0 ? 12.5 : ballIndex === 1 ? 25 : ballIndex === 2 ? 50 : 75;

  const activeArtifact = stages[Math.max(0, ballIndex - 1)] || stages[0];
  const fromPlayer = stages[Math.max(0, ballIndex - 1)];
  const toPlayer = stages[ballIndex];

  const overallPercent = Math.round(
    stages.reduce((sum, s) => sum + s.progress, 0) / stages.length
  );

  const feedEvents: PassEvent[] = useMemo(() => {
    if (runDetails?.logs && runDetails.logs.length > 0) {
      return runDetails.logs.slice(-6).reverse().map((l) => ({
        time: "Live",
        title: l.stage,
        detail: l.message,
        kind: l.level === "error" ? "fail" : l.message.includes("completed") ? "done" : "pass",
      }));
    }
    return [
      {
        time: "Step 0" + (ballIndex + 1),
        title: `Passing ${activeArtifact.artifactOut}`,
        detail: `${fromPlayer.label} → ${toPlayer.label}`,
        kind: "pass",
      },
      {
        time: "10:00 AM",
        title: "Daily kickoff (simulation preview)",
        detail: targetDomain,
        kind: "start",
      },
      {
        time: "5:55 PM",
        title: "Reconciliation gate",
        detail: "Incomplete tasks stay Pending",
        kind: "done",
      },
      {
        time: "6:00 PM",
        title: "Owner & Client email report",
        detail: "Scheduled via Celery Beat (IST)",
        kind: "pass",
      },
    ];
  }, [runDetails, ballIndex, activeArtifact, fromPlayer, toPlayer, targetDomain]);

  const inspected = stages[selectedStageIdx] || stages[0];

  return (
    <section className="bz-stadium-wrap" aria-label="AI Agent Workbench Stadium Pitch">
      <div className="bz-stadium-layout">
        {/* Left: Stadium Pitch Card */}
        <div className="bz-stadium-card">
          <div className="bz-stadium-top">
            <div>
              <div className="bz-stadium-title-row">
                <h2>AI Agent Workbench</h2>
                <span className={`bz-live-pill ${isLive ? "live" : "preview"}`}>
                  <span className="bz-pulse-dot" />
                  {isLive ? "Live Run" : "Simulation Preview"}
                </span>
              </div>
              <p className="bz-stadium-sub">
                Each player is a specialist agent. The <strong>football</strong> is the real output artifact passed between them.
              </p>
            </div>

            <div className="bz-stadium-progress-pill">
              <div className="bz-stadium-progress-meta">
                <strong>{targetDomain}</strong>
                <span>{overallPercent}%</span>
              </div>
              <div className="bz-stadium-progress-track">
                <div
                  className="bz-stadium-progress-fill"
                  style={{ width: `${overallPercent}%` }}
                />
              </div>
              <small>Step {ballIndex + 1} of 4 · {fromPlayer.label} → {toPlayer.label}</small>
            </div>
          </div>

          {/* Football Pitch Arena */}
          <div className="bz-pitch">
            {/* Stadium crowd/floodlight backdrop */}
            <div className="bz-pitch-lights" aria-hidden="true" />

            {/* Pitch SVG lines */}
            <svg
              className="bz-pitch-lines"
              viewBox="0 0 1000 320"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <rect x="24" y="16" width="952" height="288" rx="10" stroke="rgba(255,255,255,0.34)" strokeWidth="2.5" fill="none" />
              <line x1="500" y1="16" x2="500" y2="304" stroke="rgba(255,255,255,0.28)" strokeWidth="2" />
              <circle cx="500" cy="160" r="56" stroke="rgba(255,255,255,0.28)" strokeWidth="2" fill="none" />
              <circle cx="500" cy="160" r="4" fill="rgba(255,255,255,0.5)" />
              {/* Penalty boxes */}
              <rect x="24" y="84" width="110" height="152" stroke="rgba(255,255,255,0.28)" strokeWidth="2" fill="none" />
              <rect x="866" y="84" width="110" height="152" stroke="rgba(255,255,255,0.28)" strokeWidth="2" fill="none" />
              {/* Left & Right Goal Nets */}
              <rect x="2" y="118" width="22" height="84" rx="2" stroke="rgba(226,232,240,0.65)" strokeWidth="2" fill="rgba(255,255,255,0.06)" />
              <rect x="976" y="118" width="22" height="84" rx="2" stroke="rgba(226,232,240,0.65)" strokeWidth="2" fill="rgba(255,255,255,0.06)" />
              {/* Glowing golden pass arcs */}
              <path d="M125 188 Q250 112 375 188" stroke="rgba(253,224,71,0.55)" strokeWidth="2.5" strokeDasharray="7 6" fill="none" />
              <path d="M375 188 Q500 112 625 188" stroke="rgba(56,189,248,0.45)" strokeWidth="2.2" strokeDasharray="7 6" fill="none" />
              <path d="M625 188 Q750 112 875 188" stroke="rgba(167,139,250,0.45)" strokeWidth="2.2" strokeDasharray="7 6" fill="none" />
            </svg>

            {/* Passing Football Artifact (GPU-composited translateX) */}
            <div
              className="bz-ball-layer"
              style={{
                transform: `translate3d(${ballTranslatePercent}%, 0, 0)`,
              }}
            >
              <button
                type="button"
                className="bz-artifact-bubble"
                onClick={() => setSelectedStageIdx(Math.max(0, ballIndex - 1))}
                title="Click to inspect passed artifact"
              >
                <span className="bz-artifact-kicker">
                  {isLive ? "Passing Artifact" : "Preview Artifact Pass"}
                </span>
                <strong>{activeArtifact.artifactOut}</strong>
                <small>{fromPlayer.number} → {toPlayer.number}</small>
              </button>

              <button
                type="button"
                className={`bz-football ${simRunning || isLive ? "kicking" : ""}`}
                onClick={() => setSelectedStageIdx(Math.max(0, ballIndex - 1))}
                aria-label={`Inspect artifact ${activeArtifact.artifactOut}`}
              >
                <svg width="34" height="34" viewBox="0 0 36 36" fill="none">
                  <circle cx="18" cy="18" r="16" fill="url(#goldBall)" stroke="#fef08a" strokeWidth="1.5" />
                  <rect x="11" y="10" width="14" height="16" rx="2.5" fill="#1e1b4b" />
                  <line x1="14" y1="15" x2="22" y2="15" stroke="#fde047" strokeWidth="1.6" strokeLinecap="round" />
                  <line x1="14" y1="19" x2="22" y2="19" stroke="#e2e8f0" strokeWidth="1.5" strokeLinecap="round" />
                  <line x1="14" y1="22.5" x2="19" y2="22.5" stroke="#e2e8f0" strokeWidth="1.5" strokeLinecap="round" />
                  <defs>
                    <radialGradient id="goldBall" cx="35%" cy="30%" r="70%">
                      <stop offset="0%" stopColor="#fef9c3" />
                      <stop offset="65%" stopColor="#f59e0b" />
                      <stop offset="100%" stopColor="#b45309" />
                    </radialGradient>
                  </defs>
                </svg>
              </button>
            </div>

            {/* 4 AI Agent Players */}
            <div className="bz-players-row">
              {stages.map((stage, idx) => (
                <button
                  key={stage.number}
                  type="button"
                  className={`bz-player-slot ${stage.status} ${selectedStageIdx === idx ? "selected" : ""}`}
                  onClick={() => setSelectedStageIdx(idx)}
                >
                  <div className={`bz-player-figure ${stage.status === "running" ? "active" : ""}`}>
                    <PlayerRobotSvg number={stage.number} status={stage.status} />
                    <span className={`bz-player-ring ${stage.status}`} aria-hidden="true" />
                  </div>

                  <div className={`bz-player-card ${stage.status}`}>
                    <strong>
                      {stage.status === "completed" ? "✓ " : stage.status === "running" ? "● " : ""}
                      {stage.label}
                    </strong>
                    <small>{stage.roleTitle}</small>
                    <span className={`bz-player-state ${stage.status}`}>{stage.statusLabel}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* Workflow Progress Stepper & Controls */}
          <div className="bz-stadium-controls">
            <div className="bz-stepper">
              {stages.map((s) => (
                <div key={s.number} className="bz-step-item">
                  <span className={`bz-step-dot ${s.status}`} />
                  <div>
                    <strong>{s.label}</strong>
                    <small>{s.progress}%</small>
                  </div>
                </div>
              ))}
            </div>

            <div className="bz-stadium-btns">
              {!isLive && (
                <>
                  <span className="bz-elapsed">Elapsed: {formatClock(simElapsed)}</span>
                  <button
                    type="button"
                    className={`bz-stad-btn ${simRunning ? "danger" : "primary"}`}
                    onClick={() => setSimRunning((v) => !v)}
                  >
                    {simRunning ? "■ Pause Preview" : "▶ Resume Preview"}
                  </button>
                  <button
                    type="button"
                    className="bz-stad-btn"
                    onClick={() => setSimActiveIndex((i) => (i + 1) % 4)}
                  >
                    Pass Next →
                  </button>
                </>
              )}
              <button
                type="button"
                className="bz-stad-btn"
                onClick={() => setShowLogs((v) => !v)}
              >
                {showLogs ? "Hide Artifact" : "Inspect Artifact"}
              </button>
            </div>
          </div>

          {/* Real Artifact Inspector */}
          {showLogs && (
            <div className="bz-artifact-inspector">
              <div className="bz-artifact-inspector-head">
                <div>
                  <strong>
                    Player {inspected.number} ({inspected.label}) → Output Artifact:{" "}
                    <code>{inspected.artifactOut}</code>
                  </strong>
                  <span>{inspected.artifactMeta}</span>
                </div>
                <span className={`bz-status-pill ${inspected.status === "completed" ? "ok" : inspected.status === "failed" ? "danger" : "warn"}`}>
                  {inspected.statusLabel}
                </span>
              </div>
              <pre className="bz-code-block" style={{ maxHeight: 150, fontSize: 11.5 }}>
                {JSON.stringify(inspected.artifactPayload, null, 2)}
              </pre>
            </div>
          )}
        </div>

        {/* Right: Live Activity Feed */}
        <aside className="bz-stadium-feed">
          <div className="bz-stadium-feed-head">
            <h3>Live Activity</h3>
            <span className={`bz-live-pill ${isLive ? "live" : "preview"}`}>
              <span className="bz-pulse-dot" /> {isLive ? "Live" : "Preview"}
            </span>
          </div>

          <div className="bz-feed-list">
            {feedEvents.map((ev, idx) => (
              <div key={idx} className="bz-feed-item">
                <span className={`bz-feed-icon ${ev.kind}`}>
                  {ev.kind === "done" ? "✓" : ev.kind === "fail" ? "!" : ev.kind === "pass" ? "⇄" : "▶"}
                </span>
                <div>
                  <strong>{ev.title}</strong>
                  <small>{ev.detail}</small>
                  <span className="bz-feed-time">{ev.time}</span>
                </div>
              </div>
            ))}
          </div>

          {!isLive && (
            <div className="bz-sim-disclaimer">
              Simulation preview only — start the backend gateway and trigger a live run (or launch from /agents with Website ID + JWT) to drive the pitch with real task artifacts.
            </div>
          )}
        </aside>
      </div>
    </section>
  );
}
