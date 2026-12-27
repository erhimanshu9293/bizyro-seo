# Google Cloud Remote Agents Deployment (10:00 AM → 6:30 PM IST)

Runs all **16 Bizyro AI specialist agents** as serverless **Google Cloud Run Jobs** triggered automatically by **Google Cloud Scheduler (`Asia/Kolkata`)** — zero Colab disconnects, zero laptop required, ₹0 idle cost.

## Daily Automatic Shift (`Asia/Kolkata`)

| Time (IST) | Cloud Scheduler Job | `--job` Arg | What Runs |
|---|---|---|---|
| **10:00 AM** | `bizyro-1000-kickoff` | `kickoff` | Morning Work Plan email + Wave 1 (`website_audit`, `sitemap`, `performance`, `drift_monitor`) |
| **11:30 AM** | `bizyro-1130-wave2` | `wave_2` | Technical SEO, Schema, Keyword Research |
| **01:30 PM** | `bizyro-1330-wave3` | `wave_3` | Content Research, Internal Linking, Local SEO / GBP |
| **03:30 PM** | `bizyro-1530-wave4` | `wave_4` | AEO, GEO, Agentic Readiness, Backlinks |
| **05:00 PM** | `bizyro-1700-wave5` | `wave_5` | Verification Gate + retry failed tasks |
| **06:00 PM** | `bizyro-1800-reconcile` | `reconcile` | Incomplete tasks honestly marked `pending`/`failed` |
| **06:30 PM** | `bizyro-1830-report` | `report` | Owner Consolidated + isolated Client email/WhatsApp reports |

## One-Time Setup & Deploy

1. **Install & authenticate `gcloud` CLI** (in Cloud Shell or local terminal):
   ```bash
   gcloud auth login
   gcloud config set project YOUR_GCP_PROJECT_ID
   ```
2. **Create secrets in Google Secret Manager** (never hardcode in Git!):
   - `DATABASE_URL` (Cloud SQL MySQL 8 or external persistent MySQL)
   - `CREDENTIAL_ENCRYPTION_KEY`
   - `SEO_ENGINE_API_KEY`
   - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
   - `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`
   - *(Optional)* `MSGGO_API_URL`, `MSGGO_API_KEY`, `OWNER_WHATSAPP_TO`
3. **Run the one-command deploy script** (from repo root):
   ```bash
   export GCP_PROJECT_ID="your-gcp-project-id"
   export GCP_REGION="asia-south1"   # Mumbai
   bash infrastructure/gcp/deploy_cloud_run_agents.sh
   ```
4. **Test one run manually on Google Cloud:**
   ```bash
   gcloud run jobs execute bizyro-seo-agents --region=asia-south1 --args="--job=kickoff"
   ```

> **Note:** Your Next.js Frontend and Node.js API Gateway stay on your server (or separate Cloud Run service) connected to the same MySQL 8 database.
