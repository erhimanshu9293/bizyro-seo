#!/usr/bin/env bash
set -euo pipefail

# Deploys Bizyro AI's 16 autonomous agents to Google Cloud Run Jobs + Cloud Scheduler
# (Timezone: Asia/Kolkata, 10:00 AM -> 6:30 PM IST daily shift).
#
# Prerequisites:
#   1. gcloud CLI installed & authenticated (`gcloud auth login`)
#   2. Billing enabled on your GCP project
#   3. Secrets created in Google Secret Manager:
#        DATABASE_URL, CREDENTIAL_ENCRYPTION_KEY, SEO_ENGINE_API_KEY,
#        GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, SMTP_HOST, SMTP_USER,
#        SMTP_PASSWORD, SMTP_FROM_EMAIL (optional: MSGGO_API_URL, MSGGO_API_KEY, OWNER_WHATSAPP_TO)
#
# Usage:
#   export GCP_PROJECT_ID="your-gcp-project-id"
#   export GCP_REGION="asia-south1"   # Mumbai (recommended for India)
#   bash infrastructure/gcp/deploy_cloud_run_agents.sh

PROJECT_ID="${GCP_PROJECT_ID:?Set GCP_PROJECT_ID before running}"
REGION="${GCP_REGION:-asia-south1}"
REPO_NAME="bizyro-seo"
IMAGE_URI="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}/agent-worker:latest"
JOB_NAME="bizyro-seo-agents"
SA_NAME="bizyro-scheduler"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

echo "1/5 Enabling required Google Cloud APIs..."
gcloud services enable \
  run.googleapis.com \
  cloudscheduler.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com \
  --project="${PROJECT_ID}"

echo "2/5 Ensuring Artifact Registry repository exists..."
gcloud artifacts repositories describe "${REPO_NAME}" \
  --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
gcloud artifacts repositories create "${REPO_NAME}" \
  --repository-format=docker \
  --location="${REGION}" \
  --description="Bizyro AI remote agent worker images" \
  --project="${PROJECT_ID}"

echo "3/5 Building & pushing agent worker image via Cloud Build..."
gcloud builds submit . \
  --project="${PROJECT_ID}" \
  --config=infrastructure/gcp/cloudbuild.yaml \
  --substitutions="_IMAGE_URI=${IMAGE_URI}"

echo "4/5 Creating / updating Cloud Run Job '${JOB_NAME}'..."
SECRETS_MAP="DATABASE_URL=DATABASE_URL:latest,CREDENTIAL_ENCRYPTION_KEY=CREDENTIAL_ENCRYPTION_KEY:latest,SEO_ENGINE_API_KEY=SEO_ENGINE_API_KEY:latest,GOOGLE_CLIENT_ID=GOOGLE_CLIENT_ID:latest,GOOGLE_CLIENT_SECRET=GOOGLE_CLIENT_SECRET:latest,SMTP_HOST=SMTP_HOST:latest,SMTP_USER=SMTP_USER:latest,SMTP_PASSWORD=SMTP_PASSWORD:latest,SMTP_FROM_EMAIL=SMTP_FROM_EMAIL:latest"

gcloud run jobs deploy "${JOB_NAME}" \
  --image="${IMAGE_URI}" \
  --region="${REGION}" \
  --project="${PROJECT_ID}" \
  --cpu=2 \
  --memory=2Gi \
  --task-timeout=900 \
  --max-retries=1 \
  --set-env-vars="APP_ENV=production,SCHEDULER_TIMEZONE=Asia/Kolkata,SMTP_PORT=587" \
  --set-secrets="${SECRETS_MAP}"

echo "5/5 Creating scheduler service account & 7 daily Cloud Scheduler jobs (Asia/Kolkata)..."
gcloud iam service-accounts describe "${SA_EMAIL}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
gcloud iam service-accounts create "${SA_NAME}" \
  --display-name="Bizyro AI Cloud Scheduler Runner" \
  --project="${PROJECT_ID}"

gcloud run jobs add-iam-policy-binding "${JOB_NAME}" \
  --region="${REGION}" \
  --project="${PROJECT_ID}" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/run.invoker" >/dev/null

RUN_URI="https://${REGION}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${PROJECT_ID}/jobs/${JOB_NAME}:run"

schedule_slot() {
  local name="$1"
  local cron="$2"
  local job="$3"
  local body="{\"overrides\":{\"containerOverrides\":[{\"args\":[\"--job=${job}\"]}]}}"

  if gcloud scheduler jobs describe "${name}" --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud scheduler jobs update http "${name}" \
      --location="${REGION}" \
      --project="${PROJECT_ID}" \
      --schedule="${cron}" \
      --time-zone="Asia/Kolkata" \
      --uri="${RUN_URI}" \
      --http-method=POST \
      --message-body="${body}" \
      --headers="Content-Type=application/json" \
      --oauth-service-account-email="${SA_EMAIL}"
  else
    gcloud scheduler jobs create http "${name}" \
      --location="${REGION}" \
      --project="${PROJECT_ID}" \
      --schedule="${cron}" \
      --time-zone="Asia/Kolkata" \
      --uri="${RUN_URI}" \
      --http-method=POST \
      --message-body="${body}" \
      --headers="Content-Type=application/json" \
      --oauth-service-account-email="${SA_EMAIL}"
  fi
}

schedule_slot "bizyro-1000-kickoff"   "0 10 * * *"  "kickoff"
schedule_slot "bizyro-1130-wave2"     "30 11 * * *" "wave_2"
schedule_slot "bizyro-1330-wave3"     "30 13 * * *" "wave_3"
schedule_slot "bizyro-1530-wave4"     "30 15 * * *" "wave_4"
schedule_slot "bizyro-1700-wave5"     "0 17 * * *"  "wave_5"
schedule_slot "bizyro-1800-reconcile" "0 18 * * *"  "reconcile"
schedule_slot "bizyro-1830-report"    "30 18 * * *" "report"

echo "Done! All 7 daily Asia/Kolkata agent jobs are deployed on Google Cloud."
