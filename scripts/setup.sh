#!/usr/bin/env bash
# One-time GCP setup: APIs, Firestore (+TTL), service account + IAM,
# Cloud Tasks queue and Slack secrets. Safe to re-run.
set -euo pipefail

cd "$(dirname "$0")/.."
source scripts/env.sh

echo "==> Enabling APIs on ${PROJECT_ID}"
gcloud services enable \
  run.googleapis.com cloudtasks.googleapis.com cloudscheduler.googleapis.com \
  firestore.googleapis.com secretmanager.googleapis.com \
  cloudbuild.googleapis.com artifactregistry.googleapis.com \
  --project="$PROJECT_ID"

echo "==> Firestore (Native mode)"
if ! gcloud firestore databases describe --database="(default)" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud firestore databases create --database="(default)" --location="$REGION" \
    --type=firestore-native --project="$PROJECT_ID"
fi
# Daily counters expire automatically (days.expire_at).
gcloud firestore fields ttls update expire_at --collection-group=days \
  --enable-ttl --project="$PROJECT_ID" --quiet || true

echo "==> Service account + IAM"
if ! gcloud iam service-accounts describe "$SA_EMAIL" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud iam service-accounts create "$SA_NAME" --project="$PROJECT_ID" \
    --display-name="visref-reminder-bot Cloud Run"
fi
for role in roles/datastore.user roles/cloudtasks.enqueuer; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="serviceAccount:${SA_EMAIL}" --role="$role" --condition=None >/dev/null
done
# The SA mints OIDC tokens as itself (Cloud Tasks push / Cloud Scheduler).
gcloud iam service-accounts add-iam-policy-binding "$SA_EMAIL" --project="$PROJECT_ID" \
  --member="serviceAccount:${SA_EMAIL}" --role=roles/iam.serviceAccountUser >/dev/null

echo "==> Cloud Tasks queue ${QUEUE}"
if ! gcloud tasks queues describe "$QUEUE" --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud tasks queues create "$QUEUE" --location="$REGION" --project="$PROJECT_ID" \
    --max-attempts=3 --max-concurrent-dispatches=10
fi

echo "==> Slack secrets"
create_secret() {
  local name="$1" prompt="$2" value
  if gcloud secrets describe "$name" --project="$PROJECT_ID" >/dev/null 2>&1; then
    echo "    secret ${name} already exists — skipping"
  else
    read -r -s -p "    ${prompt}: " value
    echo
    printf '%s' "$value" | gcloud secrets create "$name" --project="$PROJECT_ID" --data-file=-
  fi
  gcloud secrets add-iam-policy-binding "$name" --project="$PROJECT_ID" \
    --member="serviceAccount:${SA_EMAIL}" --role=roles/secretmanager.secretAccessor >/dev/null
}
create_secret vrr-slack-signing-secret "Slack Signing Secret"
create_secret vrr-slack-client-id "Slack Client ID (Basic Information)"
create_secret vrr-slack-client-secret "Slack Client Secret (Basic Information)"
create_secret vrr-gas-url "研究データ用 GAS のURL (https://script.google.com/macros/s/.../exec)"
create_secret vrr-hash-salt "ID ハッシュ用の秘密の鍵（長いランダム文字列。研究期間中は変更しない。例: openssl rand -hex 32 の出力）"

echo
echo "Setup complete. Next: scripts/deploy.sh"
