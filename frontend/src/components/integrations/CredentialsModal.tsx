"use client";

import React, { useEffect, useMemo, useState } from "react";
import type { CredentialField, ProviderDoc } from "./providerDocs";
import { IconCheckCircle, IconExternal } from "../control-panel/ControlPanelIcons";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000/api";

interface CredentialsModalProps {
  open: boolean;
  title: string;
  subtitle: string;
  fields: CredentialField[];
  officialUrl?: string;
  officialLabel?: string;
  gatewayOnline: boolean;
  isGoogle?: boolean;
  onClose: () => void;
  onSaved?: (msg: string) => void;
  onExported?: (msg: string) => void;
}

export function CredentialsModal({
  open,
  title,
  subtitle,
  fields,
  officialUrl,
  officialLabel,
  gatewayOnline,
  isGoogle = false,
  onClose,
  onSaved,
  onExported,
}: CredentialsModalProps) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [copied, setCopied] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    if (!open) return;
    const init: Record<string, string> = {};
    fields.forEach((f) => {
      init[f.key] = f.defaultValue || "";
    });
    setValues(init);
    setCopied(false);
    setFeedback(null);
  }, [open, fields]);

  const envContent = useMemo(() => {
    return fields
      .map((f) => `${f.key}=${(values[f.key] ?? "").trim()}`)
      .join("\n");
  }, [fields, values]);

  if (!open) return null;

  async function handleSaveToBackend() {
    setSaving(true);
    setFeedback(null);
    try {
      const cleaned: Record<string, string> = {};
      Object.entries(values).forEach(([k, v]) => {
        const trimmed = v.trim();
        if (trimmed) cleaned[k] = trimmed;
      });
      if (Object.keys(cleaned).length === 0) {
        setFeedback({ kind: "err", text: "Please enter at least one credential value." });
        return;
      }
      const res = await fetch(`${API_BASE}/live/credentials`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ values: cleaned }),
      });
      const json = await res.json();
      if (!res.ok) {
        throw new Error(json?.detail || json?.error || `Save failed (${res.status})`);
      }
      const msg = `Saved ${json.saved_keys.join(", ")} securely to backend .env (chmod 600)!`;
      setFeedback({ kind: "ok", text: msg });
      onSaved?.(msg);
    } catch (err) {
      setFeedback({
        kind: "err",
        text: err instanceof Error ? err.message : String(err),
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleTestGoogle() {
    setTesting(true);
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/live/credentials/test-google`, {
        method: "POST",
      });
      const json = await res.json();
      if (json.valid) {
        setFeedback({
          kind: "ok",
          text: `LIVE VERIFIED: ${json.message} (redirect_uri: ${json.redirect_uri})`,
        });
      } else {
        setFeedback({
          kind: "err",
          text: json.message || "Google rejected credentials.",
        });
      }
    } catch (err) {
      setFeedback({
        kind: "err",
        text: err instanceof Error ? err.message : String(err),
      });
    } finally {
      setTesting(false);
    }
  }

  async function handleCopy() {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(envContent);
      } else {
        const ta = document.createElement("textarea");
        ta.value = envContent;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        const ok = document.execCommand("copy");
        ta.remove();
        if (!ok) throw new Error("Copy command rejected by browser.");
      }
      setCopied(true);
      setFeedback({ kind: "ok", text: "Copied .env lines to clipboard (never saved in browser storage)." });
      onExported?.("Copied .env lines to clipboard (never saved in browser storage).");
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
      setFeedback({
        kind: "err",
        text: "Clipboard access blocked by browser. Use Download .env.local instead.",
      });
    }
  }

  function handleDownload() {
    const blob = new Blob([`${envContent}\n`], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = ".env.local";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    onExported?.("Downloaded .env.local — place it in your project root and restart backend services.");
  }

  return (
    <div
      className="bz-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="bz-modal bz-modal-wide">
        <div className="bz-modal-header">
          <div>
            <h3>{title}</h3>
            <p>{subtitle}</p>
          </div>
          <button type="button" className="bz-modal-close" aria-label="Close" onClick={onClose}>
            ×
          </button>
        </div>

        <div className="bz-guide-note" style={{ marginTop: 0, marginBottom: 14 }}>
          <strong>Security Policy:</strong> Secrets are <strong>never</strong> saved in browser{" "}
          <code>localStorage</code>.{" "}
          {gatewayOnline
            ? "Click Save to Backend to write directly to your local gitignored .env (chmod 600) and apply immediately."
            : "Backend gateway is currently offline — fill your credentials and click Download .env.local."}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (gatewayOnline) void handleSaveToBackend();
          }}
        >
          <div className="bz-form-grid">
            {fields.map((field) => (
              <label key={field.key} className="bz-field bz-span-2" htmlFor={`cred-${field.key}`}>
                <span>
                  {field.label}{" "}
                  <code style={{ fontSize: 10.5, color: "#6d28d9" }}>{field.key}</code>
                </span>
                <input
                  id={`cred-${field.key}`}
                  name={field.key}
                  type={field.secret ? "password" : "text"}
                  autoComplete={field.secret ? "new-password" : "off"}
                  value={values[field.key] ?? ""}
                  placeholder={field.placeholder}
                  onChange={(e) => {
                    setCopied(false);
                    setValues((prev) => ({ ...prev, [field.key]: e.target.value }));
                  }}
                />
              </label>
            ))}
          </div>

          {feedback && (
            <div
              role="status"
              className={feedback.kind === "ok" ? "bz-pilot-result" : "bz-error-banner"}
              style={{ margin: "12px 0 0" }}
            >
              {feedback.text}
            </div>
          )}

          <div className="bz-modal-actions bz-space-between" style={{ flexWrap: "wrap" }}>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {officialUrl && (
                <a
                  href={officialUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="bz-btn-google"
                >
                  {officialLabel || "Get Keys"} <IconExternal size={13} />
                </a>
              )}
              {gatewayOnline && isGoogle && (
                <button
                  type="button"
                  className="bz-btn-ghost"
                  disabled={testing}
                  onClick={handleTestGoogle}
                >
                  {testing ? "Testing..." : "Test Google Live"}
                </button>
              )}
            </div>

            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button type="button" className="bz-btn-ghost" onClick={handleCopy}>
                {copied ? "Copied ✓" : "Copy .env Lines"}
              </button>
              <button type="button" className="bz-btn-ghost" onClick={handleDownload}>
                Download .env.local
              </button>
              {gatewayOnline && (
                <button
                  type="submit"
                  className="bz-btn-primary"
                  disabled={saving}
                >
                  <IconCheckCircle size={15} /> {saving ? "Saving..." : "Save to Backend"}
                </button>
              )}
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}

export function buildUnifiedAgencyFields(docs: ProviderDoc[]): CredentialField[] {
  const seen = new Set<string>();
  const out: CredentialField[] = [];
  docs
    .filter((d) => ["google_oauth", "github", "smtp", "msggo"].includes(d.id))
    .forEach((doc) => {
      doc.fields.forEach((f) => {
        if (!seen.has(f.key)) {
          seen.add(f.key);
          out.push(f);
        }
      });
    });
  return out;
}
