#!/usr/bin/env bash
set -euo pipefail

# Safely syncs non-empty keys from local .env into Google Secret Manager
# without printing any secret values.
#
# Usage:
#   export GCP_PROJECT_ID="bizyro"
#   export ENV_FILE=".env"            # optional override
#   bash infrastructure/gcp/sync_secrets_from_env.sh

PROJECT_ID="${GCP_PROJECT_ID:?Set GCP_PROJECT_ID before running}"
ENV_FILE="${ENV_FILE:-.env}"

if [ ! -f "${ENV_FILE}" ]; then
  echo "ERROR: ${ENV_FILE} not found." >&2
  exit 1
fi

KEYS=(
  DATABASE_URL
  CREDENTIAL_ENCRYPTION_KEY
  SEO_ENGINE_API_KEY
  GOOGLE_CLIENT_ID
  GOOGLE_CLIENT_SECRET
  SMTP_HOST
  SMTP_USER
  SMTP_PASSWORD
  SMTP_FROM_EMAIL
  MSGGO_API_URL
  MSGGO_API_KEY
  OWNER_WHATSAPP_TO
  OPENAI_API_KEY
  GEMINI_API_KEY
)

gcloud services enable secretmanager.googleapis.com --project="${PROJECT_ID}"

get_env_val() {
  python3 -c '
import sys
path, target = sys.argv[1], sys.argv[2]
with open(path, encoding="utf-8") as f:
    for line in f:
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        if k.strip() == target:
            val = v.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ("\"", "'"'"'"):
                val = val[1:-1]
            sys.stdout.write(val)
            break
' "${ENV_FILE}" "$1"
}

for key in "${KEYS[@]}"; do
  val="$(get_env_val "${key}")"
  if [ -z "${val}" ]; then
    echo "SKIP (empty): ${key}"
    continue
  fi
  if [ "${key}" = "DATABASE_URL" ] && [[ "${val}" == *"127.0.0.1"* || "${val}" == *"localhost"* ]]; then
    echo "WARN (skipped localhost DATABASE_URL — Cloud Run cannot reach localhost): ${key}"
    continue
  fi

  if gcloud secrets describe "${key}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    printf "%s" "${val}" | gcloud secrets versions add "${key}" --project="${PROJECT_ID}" --data-file=- >/dev/null
    echo "UPDATED secret: ${key}"
  else
    printf "%s" "${val}" | gcloud secrets create "${key}" --project="${PROJECT_ID}" --replication-policy="automatic" --data-file=- >/dev/null
    echo "CREATED secret: ${key}"
  fi
done

echo "Secret sync finished."
