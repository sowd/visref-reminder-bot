# このデプロイ固有の設定。`cp scripts/env.local.example.sh scripts/env.local.sh` して値を埋める。
# scripts/env.local.sh は Git に入りません（.gitignore 済み）。
export PROJECT_ID="${PROJECT_ID:-your-gcp-project-id}"
# 同意ページ・同意DMに表示する説明書（全文）の URL
export CONSENT_DOC_URL="${CONSENT_DOC_URL:-}"
# 月例アンケートの事前入力リンク（{code} が被験者コード、{facility} が施設IDに置き換わる）。使わなければ空のまま
export SURVEY_URL_TEMPLATE="${SURVEY_URL_TEMPLATE:-}"
