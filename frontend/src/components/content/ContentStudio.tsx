"use client";

import React, { useState } from "react";
import Link from "next/link";
import { contentApi, type ContentBrief, type ContentOpportunity } from "../../lib/contentApi";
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

export function ContentStudio() {
  const [websiteId, setWebsiteId] = useState<number>(1);
  const [token, setToken] = useState<string>("");
  const [opportunities, setOpportunities] = useState<ContentOpportunity[]>([]);
  const [calendarCount, setCalendarCount] = useState<number>(0);
  const [brief, setBrief] = useState<ContentBrief | null>(null);
  const [draft, setDraft] = useState<{ content_id: number; title: string; status: string; body: string } | null>(null);
  const [reviewResult, setReviewResult] = useState<{ passed: boolean; word_count: number; status: string } | null>(null);
  const [approvalResult, setApprovalResult] = useState<{ approval_id: number; approval_status: string; content_status: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleDiscover() {
    setError(null);
    try {
      const res = await contentApi.getOpportunities(websiteId, token);
      setOpportunities(res.opportunities);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleCalendar() {
    setError(null);
    try {
      const res = await contentApi.createCalendar(websiteId, token);
      setCalendarCount(res.calendar.length);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleGenerateBrief(opp: ContentOpportunity) {
    setError(null);
    try {
      const res = await contentApi.createBrief(websiteId, token, {
        topic: opp.topic,
        primary_keyword: opp.target_keywords[0] ?? opp.topic,
        content_type: opp.content_type,
        intent: opp.intent,
      });
      setBrief(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleCreateDraft() {
    if (!brief) return;
    setError(null);
    try {
      const res = await contentApi.createDraft(websiteId, token, brief);
      setDraft(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleReview() {
    if (!draft) return;
    setError(null);
    try {
      const res = await contentApi.reviewDraft(draft.content_id, token);
      setReviewResult({
        passed: res.quality_check.passed,
        word_count: res.quality_check.word_count,
        status: res.status,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleSubmitApproval() {
    if (!draft) return;
    setError(null);
    try {
      const res = await contentApi.submitApproval(draft.content_id, token);
      setApprovalResult({
        approval_id: res.approval_id,
        approval_status: res.approval_status,
        content_status: res.content_status,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div className="bz-shell">
      <aside className="bz-sidebar" aria-label="Content Studio navigation">
        <div className="bz-brand">
          <BizyroLogoMark size={36} />
          <div>
            <div className="bz-brand-name">BIZYRO AI</div>
            <div className="bz-brand-tag">Content Studio</div>
          </div>
        </div>

        <nav className="bz-nav">
          <Link href="/" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconDashboard size={17} /> <span>Back to Control Panel</span>
          </Link>
          <span className="bz-nav-btn active">
            <IconPen size={17} /> <span>Content Studio</span>
          </span>
          <Link href="/aeo" className="bz-nav-btn" style={{ textDecoration: "none" }}>
            <IconChart size={17} /> <span>AEO Engine</span>
          </Link>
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
            <strong>Approval-Gated Publishing</strong>
            <span>Human review before live edits</span>
          </div>
        </div>
      </aside>

      <main className="bz-main">
        <header className="bz-topbar">
          <div>
            <h1 className="bz-title">Content Studio</h1>
            <p className="bz-subtitle">
              Research → Strategy → Brief → Draft → Review → Human Approval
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
                void handleDiscover();
              }}
            >
              <label className="bz-field" htmlFor="content-website-id">
                <span>Website ID</span>
                <input
                  id="content-website-id"
                  name="websiteId"
                  aria-label="Website ID"
                  type="number"
                  value={websiteId}
                  onChange={(e) => setWebsiteId(Number(e.target.value))}
                  style={{ width: 120 }}
                />
              </label>
              <label className="bz-field" htmlFor="content-jwt-token" style={{ flex: 1, minWidth: 240 }}>
                <span>JWT Token</span>
                <input
                  id="content-jwt-token"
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
                Discover Opportunities
              </button>
              <button type="button" onClick={handleCalendar} className="bz-btn-ghost">
                Generate Calendar
              </button>
            </form>

            {error && (
              <div role="alert" className="bz-error-banner">
                {error}
              </div>
            )}
          </div>

          {calendarCount > 0 && (
            <div className="bz-card bz-secondary-card">
              <p data-testid="calendar-count" className="bz-section-sub" style={{ margin: 0, fontWeight: 600, color: "#1e1b4b" }}>
                Editorial Calendar Slots: {calendarCount}
              </p>
            </div>
          )}

          {opportunities.length > 0 && (
            <div className="bz-card bz-secondary-card">
              <h2 className="bz-section-title" style={{ marginBottom: 12 }}>
                Opportunities ({opportunities.length})
              </h2>
              <div className="bz-detail-list">
                {opportunities.map((opp, idx) => (
                  <div key={`${opp.topic}-${idx}`} className="bz-detail-item">
                    <div>
                      <strong>{opp.topic}</strong>
                      <div className="bz-sub-text">
                        {opp.content_type} / {opp.intent} · Priority: {opp.priority}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleGenerateBrief(opp)}
                      className="bz-btn-ghost bz-btn-sm"
                    >
                      Generate Brief
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {brief && (
            <div data-testid="brief-panel" className="bz-card bz-secondary-card">
              <div className="bz-detail-box-head">
                <div>
                  <h2 className="bz-section-title">Brief: {brief.recommended_title}</h2>
                  <p className="bz-section-sub">AEO FAQs: {brief.aeo_faqs.length}</p>
                </div>
                <button type="button" onClick={handleCreateDraft} className="bz-btn-primary bz-btn-sm">
                  Create Draft
                </button>
              </div>
            </div>
          )}

          {draft && (
            <div data-testid="draft-panel" className="bz-card bz-secondary-card">
              <div className="bz-detail-box-head">
                <div>
                  <h2 className="bz-section-title">
                    Draft #{draft.content_id}: {draft.title} ({draft.status})
                  </h2>
                  <p className="bz-section-sub">Review draft quality before submitting for human approval.</p>
                </div>
                <span className="bz-status-pill warn">{draft.status}</span>
              </div>
              <div className="bz-action-strip" style={{ marginTop: 12 }}>
                <button type="button" onClick={handleReview} className="bz-btn-ghost bz-btn-sm">
                  Run Quality Review
                </button>
                <button type="button" onClick={handleSubmitApproval} className="bz-btn-primary bz-btn-sm">
                  Submit for Approval
                </button>
              </div>
            </div>
          )}

          {reviewResult && (
            <div className="bz-card bz-secondary-card">
              <p data-testid="review-result" style={{ margin: 0, fontSize: 13.5, color: "#1e1b4b" }}>
                Review Status: <strong>{reviewResult.status}</strong> (passed: {String(reviewResult.passed)}, words:{" "}
                {reviewResult.word_count})
              </p>
            </div>
          )}

          {approvalResult && (
            <div className="bz-pilot-result" style={{ margin: 0 }}>
              <p data-testid="approval-result" style={{ margin: 0, fontWeight: 600 }}>
                Approval #{approvalResult.approval_id}: {approvalResult.approval_status} (content:{" "}
                {approvalResult.content_status})
              </p>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
