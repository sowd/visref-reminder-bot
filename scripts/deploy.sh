#!/usr/bin/env bash
# Deploys the Cloud Run service from source and (re)creates the daily
# Cloud Scheduler job.
set -euo pipefail

cd "$(dirname "$0")/.."
source scripts/env.sh

SERVICE_URL="$(gcloud run services describe "$SERVICE" --region="$REGION" \
  --project="$PROJECT_ID" --format='value(status.url)' 2>/dev/null || true)"

ENV_VARS="GOOGLE_CLOUD_PROJECT=${PROJECT_ID},REGION=${REGION},QUEUE=${QUEUE},SA_EMAIL=${SA_EMAIL},CONSENT_VERSION=${CONSENT_VERSION},CONSENT_DOC_URL=${CONSENT_DOC_URL},SURVEY_URL_TEMPLATE=${SURVEY_URL_TEMPLATE}"
if [ -n "$SERVICE_URL" ]; then
  ENV_VARS="${ENV_VARS},SERVICE_URL=${SERVICE_URL}"
fi

gcloud run deploy "$SERVICE" --source . --project="$PROJECT_ID" --region="$REGION" \
  --service-account="$SA_EMAIL" --allow-unauthenticated \
  --memory=512Mi --timeout=300 --concurrency=20 --min-instances=0 --max-instances=3 \
  --set-env-vars="$ENV_VARS" \
  --set-secrets=SLACK_SIGNING_SECRET=vrr-slack-signing-secret:latest,SLACK_CLIENT_ID=vrr-slack-client-id:latest,SLACK_CLIENT_SECRET=vrr-slack-client-secret:latest,GAS_URL=vrr-gas-url:latest,HASH_SALT=vrr-hash-salt:latest

if [ -z "$SERVICE_URL" ]; then
  SERVICE_URL="$(gcloud run services describe "$SERVICE" --region="$REGION" \
    --project="$PROJECT_ID" --format='value(status.url)')"
  gcloud run services update "$SERVICE" --region="$REGION" --project="$PROJECT_ID" \
    --update-env-vars="SERVICE_URL=${SERVICE_URL}"
fi

echo "==> Cloud Scheduler job ${SCHEDULER_JOB} (${DAILY_CRON} Asia/Tokyo)"
SCHED_ARGS=(--location="$REGION" --project="$PROJECT_ID" --schedule="$DAILY_CRON"
  --time-zone="Asia/Tokyo" --uri="${SERVICE_URL}/cron/daily" --http-method=POST
  --oidc-service-account-email="$SA_EMAIL" --oidc-token-audience="$SERVICE_URL")
if gcloud scheduler jobs describe "$SCHEDULER_JOB" --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud scheduler jobs update http "$SCHEDULER_JOB" "${SCHED_ARGS[@]}"
else
  gcloud scheduler jobs create http "$SCHEDULER_JOB" "${SCHED_ARGS[@]}"
fi

echo
echo "Deployed: ${SERVICE_URL}"
echo "Slack Event Subscriptions request URL: ${SERVICE_URL}/slack/events"
echo "Slack Slash Command URL:              ${SERVICE_URL}/slack/commands"
echo "Slack Interactivity URL:              ${SERVICE_URL}/slack/interactions"
echo "Slack OAuth Redirect URL:             ${SERVICE_URL}/slack/oauth_redirect"
echo "インストール（同意ページ）URL:        ${SERVICE_URL}/slack/install"
