# Bizyro AI – Integration & Crawler Architecture

## 1. Integration Architecture

- **Node.js Gateway (`backend/`)**: Verifies JWT (`HS256`, `issuer`, `audience`), enforces RBAC permissions, strips untrusted identity headers, and forwards verified tenant context (`X-Agency-Id`, `X-User-Id`, `X-User-Role`, `X-Permissions`, `X-Client-Id`) with `X-Internal-API-Key` to FastAPI.
- **FastAPI Engine (`seo-engine/`)**: Enforces `X-Internal-API-Key` on all `/api/v1/*` endpoints (except `/api/v1/health`), stores OAuth & CMS credentials encrypted at rest via Fernet (`oauth_credentials` using `CREDENTIAL_ENCRYPTION_KEY`), tracks single-use PKCE `OAuthState` records (`0004_oauth_states`), and records `AuditHistory` and `AuditSnapshot` for all changes.
- **Nginx (`infrastructure/nginx/default.conf`)**: Blocks direct external `/api/v1/`, `/docs`, `/redoc`, and `/openapi.json` access (`403`), and strips untrusted identity/internal headers before forwarding `/api/` to `backend:4000`.
- **Docker Compose (`docker-compose.yml`)**: Keeps `seo-engine` internal-only via `expose: ["8000"]`.

## 2. Supported Provider Permissions (Least Privilege)

| Provider | Scopes / Auth | Purpose |
| :--- | :--- | :--- |
| **Gmail / Google Workspace** | `gmail.readonly` | Read-only email metadata/snippets for client discovery (manual confirmation required). |
| **Microsoft Outlook** | `Mail.Read`, `offline_access` | Read-only email metadata/snippets for client discovery. |
| **GitHub** | `read:user`, `repo` | List orgs/repos, detect framework, analyze code, open optimization PRs (no direct `main` overwrite). |
| **Google Search Console** | `webmasters.readonly` | Read-only search performance & indexing metrics. |
| **Google Analytics 4** | `analytics.readonly` | Read-only traffic & conversion metrics. |
| **Google Business Profile** | `business.manage` | Local SEO profile & review management. |
| **WordPress / Laravel / Next.js / React / Generic REST** | Encrypted Bearer token | Connection test, content retrieval, and approval-gated publishing. |

## 3. Website Connection & Publishing Setup

1. Register the website under the client (`POST /api/clients/{client_id}/websites`).
2. Connect the CMS/API (`POST /api/connectors/cms`) — URL is validated against SSRF rules.
3. Verify connectivity (`POST /api/connectors/{integration_id}/test`).
4. Create an approval request (`POST /api/connectors/approvals`), approve it (`POST /api/connectors/approvals/{id}/decision`), and publish (`POST /api/connectors/{id}/publish`).

## 4. Deployment Requirements & Environment Keys

- **MySQL 8** (persistent external DB), **Redis 7** (AOF + RDB persistence), **Python 3.12+**, **Node.js 20+**.
- See `.env.example` for every key name used by `seo-engine/app/core/config.py` and `backend/src/config/index.ts`, including:
  - Core & Auth: `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE`, `JWT_ACCESS_EXPIRES_IN`, `JWT_REFRESH_EXPIRES_DAYS`, `SEO_ENGINE_API_KEY`, `CREDENTIAL_ENCRYPTION_KEY`, `ALLOWED_OAUTH_REDIRECT_URIS`.
  - OAuth & APIs: `GOOGLE_CLIENT_ID`/`SECRET`, `GITHUB_CLIENT_ID`/`SECRET`, `MICROSOFT_CLIENT_ID`/`SECRET`, `PAGESPEED_INSIGHTS_API_KEY`.
  - Alerts: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `MSGGO_API_URL`, `MSGGO_API_KEY`, `OWNER_WHATSAPP_TO`.
  - Recovery & Schedule: `SCHEDULER_TIMEZONE` (`Asia/Kolkata`), `CELERY_MAX_RETRIES`, `STARTUP_RECOVERY_ENABLED`, `STARTUP_CATCHUP_POLICY`.

## 5. Known Limitations & Honest External Prerequisites

- Live OAuth, SMTP, WhatsApp (Msggo), and CMS publishing are verified locally with mocks/local tests; live provider verification requires real credentials, registered localhost/production redirect URIs, and authorized test sites.
- Google Business Profile live API access requires Google approval for the `business.manage` scope.
- The HTML crawler enforces SSRF guards and size limits; JavaScript-heavy SPAs may require Playwright rendering.
- Google Colab (`Bizyro_AI_SEO_Automation.ipynb`) is useful for interactive runs and recovery testing, but does **not** guarantee 24×7 scheduled execution when disconnected.
