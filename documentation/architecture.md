# Bizyro AI Autonomous Search Growth Platform – Architecture

## 1. Service Topology

- **Nginx Reverse Proxy (`infrastructure/nginx/default.conf`)**: Public entrypoint (`:80`). Routes `/api/` to the Node.js gateway (`backend:4000`) and `/` to Next.js (`frontend:3000`). Blocks direct external access to `/api/v1/`, `/docs`, `/redoc`, and `/openapi.json` with `403`, and strips untrusted identity/internal headers.
- **Frontend (`frontend/`)**: Next.js 15 + React 19 + TypeScript SaaS dashboard (`/`, `/integrations`, `/agents`, `/content`, `/aeo`, `/geo`). Communicates exclusively with the Node.js gateway (`NEXT_PUBLIC_API_URL`).
- **API Gateway (`backend/`)**: Node.js 20 + Express + TypeScript (`:4000`). Validates JWTs (`HS256`, `issuer`, `audience`, expiry), enforces RBAC, strips untrusted inbound headers (`X-Agency-Id`, `X-User-Id`, `X-User-Role`, `X-Client-Id`, `X-Permissions`, `X-Internal-API-Key`), rate-limits auth endpoints, and forwards verified context with `X-Internal-API-Key` to FastAPI.
- **SEO Engine & Scheduler (`seo-engine/`)**: Python 3 + FastAPI + SQLAlchemy + Alembic (`0001`–`0004`) + Celery (Worker & Beat). Exposed **internally only** on port `8000` (`expose: ["8000"]` in Docker Compose; `127.0.0.1:8000` locally).
- **Database & Broker**: MySQL 8 (persistent relational store) + Redis 7 (AOF/RDB persistence for Celery broker/results).

## 2. Autonomous Daily Schedule (`Asia/Kolkata`)

Defined in `seo-engine/app/scheduler/beat_schedule.py`:

1. **10:00 AM IST (`daily-client-seo-10am-ist`)** — Dispatches the 16-agent DAG for every active client website and emails the Morning Work Plan.
2. **5:55 PM IST (`daily-reconcile-555pm-ist`)** — Reconciles any incomplete tasks as `pending` or `failed` (never falsely marks incomplete work `completed`).
3. **6:00 PM IST (`daily-reports-6pm-ist`)** — Generates and emails the consolidated Owner Daily Report and isolated per-client Daily Reports.

### Startup Recovery

On FastAPI boot (`STARTUP_RECOVERY_ENABLED=true`, skipped when `APP_ENV=test`), `run_startup_recovery` honors `STARTUP_CATCHUP_POLICY`:
- `skip`: No recovery or catch-up on boot.
- `recover_pending_only`: Re-dispatches today's existing `pending` / `queued` `WorkflowRun` rows.
- `recover_and_catchup`: Re-dispatches `pending` / `queued` runs **and**, when current IST time is in `[10:00, 18:00)`, dispatches missing active client websites without duplicating existing runs.

## 3. 16-Agent Parallel Wave DAG

Defined in `seo-engine/app/agents/orchestrator.py`:

```mermaid
flowchart LR
  subgraph W1["Wave 1 (Concurrent)"]
    WA["website_audit_agent"]
    KR["keyword_research_agent"]
    SM["sitemap_agent"]
    PF["performance_agent"]
    LS["local_seo_agent"]
    BL["backlinks_agent"]
    DM["drift_monitor_agent"]
  end

  subgraph W2["Wave 2 (Specialists)"]
    TS["technical_seo_agent"]
    SC["schema_agent"]
    CR["content_research_agent"]
    IL["internal_linking_agent"]
    AE["aeo_agent"]
    GE["geo_agent"]
  end

  subgraph W3["Wave 3"]
    AR["agentic_readiness_agent"]
  end

  subgraph W4["Wave 4 (Gate)"]
    VA["verification_agent"]
  end

  subgraph W5["Wave 5 (Report)"]
    RA["reporting_agent"]
  end

  WA --> TS
  WA --> SC
  KR --> CR
  KR --> IL
  KR --> AE
  KR --> GE
  GE --> AR
  TS --> VA
  SC --> VA
  CR --> VA
  AE --> VA
  GE --> VA
  AR --> VA
  VA --> RA
```

- Independent agents inside each wave execute concurrently via `ThreadPoolExecutor`.
- If an upstream dependency fails, downstream dependents are marked `blocked` (never skipped as completed).
- `retry_failed_tasks_in_run` retries only `failed` / `blocked` tasks while preserving completed task outputs.

## 4. Security Boundaries

- FastAPI port `8000` is never exposed directly to browsers or the public internet.
- All `/api/v1/*` routes except `/api/v1/health` require `X-Internal-API-Key`.
- Dev-only endpoints (`/api/live/*` on Node.js; `/api/v1/automation/live-*`, `/credentials*`, `/google-oauth/*`) are gated off in production.
- OAuth tokens and CMS credentials are encrypted at rest via Fernet (`CREDENTIAL_ENCRYPTION_KEY`); OAuth flows use single-use PKCE `OAuthState` rows (`0004_oauth_states`).
- Outbound CMS/crawl URLs are validated against SSRF rules.

## 5. Related Documentation

- [integrations.md](integrations.md) — OAuth scopes, CMS connector workflow, and external prerequisites.
- [README.md](../README.md) — Local setup, run commands, tests, and Google Colab notes.
