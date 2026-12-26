# Bizyro AI SEO Automation

Multi-client autonomous SEO, AEO, and GEO SaaS platform that manages daily search-growth operations across multiple client websites with strict tenant isolation, encrypted credentials, and approval-gated publishing.

## Architecture Overview

- **`frontend/`**: Next.js 15 + React 19 + TypeScript dashboard (Control Panel, Clients, Websites, Google Business Profile, Integrations, Agents, Content/AEO/GEO Studios).
- **`backend/`**: Node.js 20 + Express + TypeScript API gateway (JWT validation with `HS256`/`issuer`/`audience`, RBAC, untrusted header stripping, rate limiting, and `/api/*` upstream proxying).
- **`seo-engine/`**: Python 3 + FastAPI + SQLAlchemy + Alembic + Celery (Worker & Beat) engine containing the 16-agent DAG, crawler, Google/GitHub/Microsoft/CMS connectors, and reporting/notifications. **Internal only** — never expose port `8000` publicly.
- **`shared/`**: Shared TypeScript types, constants, and API contracts across services.
- **`infrastructure/`**: Dockerfiles, Nginx reverse-proxy config (blocks `/api/v1/`, `/docs`, `/redoc`, `/openapi.json` with `403`), and Redis AOF/RDB persistence config.
- **`documentation/`**: Architecture docs (`documentation/architecture.md`) and integration/security reference (`documentation/integrations.md`).
- **`Bizyro_AI_SEO_Automation.ipynb`**: Google Colab runtime notebook with startup recovery, external MySQL/Redis setup, FastAPI, Node.js gateway, Celery Worker & Beat, and health dashboard. *(Note: Colab does not guarantee 24×7 uptime when disconnected.)*

## Autonomous Daily Schedule (`Asia/Kolkata`)

Configured via Celery Beat in `seo-engine/app/scheduler/beat_schedule.py`:

| Time (IST) | Task | Behavior |
| :--- | :--- | :--- |
| **10:00 AM** | `run_daily_seo_for_all_clients` | Dispatches the 16-agent DAG per active client website and emails the Morning Work Plan to agency owners. |
| **5:55 PM** | `reconcile_incomplete_tasks` | Reconciles incomplete tasks as `pending` or `failed` (never falsely marks incomplete work `completed`). |
| **6:00 PM** | `send_daily_reports` | Generates and emails the consolidated Owner Daily Report plus isolated per-client Daily Reports. |

On process boot (when `STARTUP_RECOVERY_ENABLED=true`), `run_startup_recovery` checks `STARTUP_CATCHUP_POLICY` (`skip`, `recover_pending_only`, or `recover_and_catchup`) to re-dispatch pending/queued runs and catch up missed active websites within the `10:00 AM – 6:00 PM IST` window without duplicating runs.

## 16-Agent Parallel Wave DAG

Defined in `seo-engine/app/agents/orchestrator.py`:

| Wave | Agent | Depends On |
| :--- | :--- | :--- |
| **Wave 1** | `website_audit_agent`, `keyword_research_agent`, `sitemap_agent`, `performance_agent`, `local_seo_agent`, `backlinks_agent`, `drift_monitor_agent` | *(none — run concurrently)* |
| **Wave 2** | `technical_seo_agent`, `schema_agent` | `website_audit_agent` |
| **Wave 2** | `content_research_agent`, `internal_linking_agent`, `aeo_agent`, `geo_agent` | `keyword_research_agent` |
| **Wave 3** | `agentic_readiness_agent` | `geo_agent` |
| **Wave 4** | `verification_agent` | `technical_seo_agent`, `schema_agent`, `content_research_agent`, `aeo_agent`, `geo_agent`, `agentic_readiness_agent` |
| **Wave 5** | `reporting_agent` | `verification_agent` |

Failed or blocked tasks can be retried selectively without re-running completed agents.

## Local Setup & Run Commands

### 1. Environment & Infrastructure

Ensure **MySQL 8** (`bizyro_seo` database) and **Redis 7** (`127.0.0.1:6379`) are running, then copy `.env.example` to `.env`:

```bash
cp .env.example .env
# Fill in JWT_SECRET, SEO_ENGINE_API_KEY, CREDENTIAL_ENCRYPTION_KEY, DATABASE_URL, and REDIS/CELERY URLs.
# Never commit .env.
```

### 2. Python SEO Engine (`seo-engine/`)

```bash
cd seo-engine
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Apply database migrations (0001–0004)
alembic upgrade head
alembic current

# Terminal A — Internal FastAPI server (bind to loopback only)
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal B — Celery Worker
celery -A app.scheduler.celery_app worker --loglevel=info

# Terminal C — Celery Beat (Asia/Kolkata schedule)
celery -A app.scheduler.celery_app beat --loglevel=info --schedule=/tmp/celerybeat-schedule
```

### 3. Node.js API Gateway (`backend/`)

```bash
cd backend
npm install
npm run dev       # http://localhost:4000
```

### 4. Next.js Frontend (`frontend/`)

```bash
cd frontend
npm install
npm run dev       # http://localhost:3000
```

### 5. Docker Compose (Nginx on `:80`)

```bash
docker compose up --build
```

In Docker Compose, FastAPI (`seo-engine`) uses `expose: ["8000"]` (not published on the host), `mysql`, `redis`, `backend`, and `frontend` bind to `127.0.0.1`, and `nginx` is the public entrypoint on port `80` blocking `/api/v1/`, `/docs`, `/redoc`, and `/openapi.json` with `403`.

> **Note:** If you connect to external managed MySQL/Redis instead of the bundled containers, update `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, and `CELERY_RESULT_BACKEND` in `.env` accordingly.

## Running Tests & Checks

```bash
# Python SEO Engine tests
cd seo-engine && .venv/bin/pytest -v

# Backend gateway tests & TypeScript build
cd backend && npm test && npm run build

# Frontend typecheck & production build
cd frontend && npm run typecheck && npm run build
```

## Google Colab Runtime

Open [`Bizyro_AI_SEO_Automation.ipynb`](Bizyro_AI_SEO_Automation.ipynb) to run the stack in Colab against external persistent MySQL 8 and Redis 7 instances. **Important:** Colab sessions disconnect when idle or recycled and do **not** guarantee 24×7 scheduled execution; use an always-on server/VM for continuous daily automation.

## Honest External Prerequisites

Live third-party integrations and outbound alerts require real credentials and approvals configured in `.env`:
- **Email SMTP**: Valid `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL` (and optional Msggo WhatsApp vars for WhatsApp alerts).
- **OAuth Apps**: Registered Google, GitHub, and Microsoft OAuth client IDs/secrets and matching redirect URIs in `ALLOWED_OAUTH_REDIRECT_URIS`.
- **Google Business Profile API**: Google API approval for `business.manage`.
