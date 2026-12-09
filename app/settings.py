"""Environment-driven settings. Values are injected by Cloud Run (scripts/deploy.sh)
or a local .env file."""

import os

PROJECT_ID = os.environ.get("GOOGLE_CLOUD_PROJECT", "")
REGION = os.environ.get("REGION", "asia-northeast1")
QUEUE = os.environ.get("QUEUE", "reminder-tasks")
SERVICE_URL = os.environ.get("SERVICE_URL", "")
SA_EMAIL = os.environ.get("SA_EMAIL", "")
FIRESTORE_DATABASE = os.environ.get("FIRESTORE_DATABASE", "(default)")

SLACK_SIGNING_SECRET = os.environ.get("SLACK_SIGNING_SECRET", "")
SLACK_CLIENT_ID = os.environ.get("SLACK_CLIENT_ID", "")
SLACK_CLIENT_SECRET = os.environ.get("SLACK_CLIENT_SECRET", "")

# Must match oauth_config.scopes.bot in slack/manifest.yaml.
# *:history is needed to learn which messages are thread replies to videos.
# Message text is never stored, logged or analysed (see app/main.py).
SLACK_BOT_SCOPES = [
    "channels:history",
    "groups:history",
    "channels:read",
    "groups:read",
    "reactions:read",
    "reactions:write",
    "chat:write",
    "im:write",
    "users:read",
    "commands",
]

# Research data sink: the single Apps Script web app (gas/Code.gs).
GAS_URL = os.environ.get("GAS_URL", "")
# Secret key for pseudonymous IDs (HMAC-SHA256). Never change it during a study.
HASH_SALT = os.environ.get("HASH_SALT", "")

# Consent texts.
CONSENT_VERSION = os.environ.get("CONSENT_VERSION", "v1")
CONSENT_DOC_URL = os.environ.get("CONSENT_DOC_URL", "")  # 説明書（施設用・保育者用）の全文
STUDY_NAME = os.environ.get("STUDY_NAME", "乳幼児教育現場の動画省察習慣化に関する長期実証研究（VisRef長期実証）")
STUDY_CONTACT = os.environ.get("STUDY_CONTACT", "研究実施責任者 大和田 茂（教育テック大学院大学）")
# Monthly questionnaire (Google Forms prefilled link). "{code}" is replaced with the
# participant code and "{facility}" with the facility ID (team_hash).
SURVEY_URL_TEMPLATE = os.environ.get("SURVEY_URL_TEMPLATE", "")

# Local development only: skip OIDC verification on /tasks/* and /cron/*.
DISABLE_TASK_AUTH = os.environ.get("DISABLE_TASK_AUTH") == "1"

DAY_RETENTION_DAYS = int(os.environ.get("DAY_RETENTION_DAYS", "450"))
# Per-video follow-up row (replies/reactions) is sent this many days after sharing.
FOLLOWUP_DAYS = int(os.environ.get("FOLLOWUP_DAYS", "7"))
