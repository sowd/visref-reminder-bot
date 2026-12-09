# Shared configuration sourced by setup.sh / deploy.sh.
# このデプロイ固有の値（プロジェクトID・説明書のURLなど）は scripts/env.local.sh に書く（Git に入らない）。
# 雛形: scripts/env.local.example.sh。コマンドの前に PROJECT_ID=... のように付けた値がいちばん優先される。
if [ -f "$(dirname "${BASH_SOURCE[0]}")/env.local.sh" ]; then
  source "$(dirname "${BASH_SOURCE[0]}")/env.local.sh"
fi

export PROJECT_ID="${PROJECT_ID:-your-gcp-project-id}"
# 同意ページ・同意DMに表示する説明書の版とURL、月次アンケートのURL（{code}が被験者コードに置き換わる）
export CONSENT_VERSION="${CONSENT_VERSION:-v1}"
export CONSENT_DOC_URL="${CONSENT_DOC_URL:-}"
export SURVEY_URL_TEMPLATE="${SURVEY_URL_TEMPLATE:-}"
export REGION="${REGION:-asia-northeast1}"
export SERVICE="visref-reminder-bot"
export QUEUE="reminder-tasks"
export SCHEDULER_JOB="visref-reminder-daily"
# 毎朝の判定時刻（JST）。勤務日かどうかはアプリ側で判定する
export DAILY_CRON="${DAILY_CRON:-30 8 * * *}"
export SA_NAME="vrrbot-run"
export SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

if [ "$PROJECT_ID" = "your-gcp-project-id" ]; then
  echo "ERROR: PROJECT_ID が未設定です。scripts/env.local.example.sh を scripts/env.local.sh にコピーして設定してください" >&2
  exit 1
fi
