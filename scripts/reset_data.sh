#!/usr/bin/env bash
# reset_data.py を、必要なパッケージを入れた .venv で実行する（初回は .venv を作る）。
#   bash scripts/reset_data.sh --dry-run
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -x .venv/bin/python ]; then
  # google-cloud のパッケージは新しすぎる Python だと入らないことがあるので、3.13/3.12 を優先する
  PY=""
  for c in python3.13 python3.12 python3.11 python3; do
    if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
  done
  [ -n "$PY" ] || { echo "python3 が見つかりません" >&2; exit 1; }
  echo "==> .venv を作成（$PY）"
  "$PY" -m venv .venv
fi
if ! .venv/bin/python -c "import google.cloud.firestore, google.cloud.tasks_v2, slack_sdk" 2>/dev/null; then
  echo "==> パッケージを入れています（requirements.txt）"
  .venv/bin/pip install -q -r requirements.txt
fi
exec .venv/bin/python scripts/reset_data.py "$@"
