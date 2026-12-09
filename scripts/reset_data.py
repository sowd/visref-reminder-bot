"""実験開始前に、テストで溜まったデータをクラウドから全部消す。

このスクリプトが消すもの（GCP の PROJECT_ID のプロジェクト）:
  1. Slack: インストール済みワークスペースの Bot トークンを無効化（= 各ワークスペースから Bot が外れる）
  2. Firestore: 全コレクション（installations, channels と配下の days/videos, consents,
     withdrawn_workspaces など。名前を決め打ちせず、あるものを全部）
  3. Cloud Tasks: キューに残っている未処理のタスク
  4. （--logs を付けたときだけ）Cloud Run のログ（リクエスト元の IP アドレスなどを含む）

このスクリプトでは消せないもの（最後に手順を表示する）:
  - 研究データのスプレッドシート … gas/Code.gs の resetResearchData() を Apps Script で実行（見出し行は残す）
  - 月例アンケートの回答 … scripts/月例アンケート_作成.gs の deleteAllSurveyResponses() を実行

消さないもの: Cloud Run のサービス、Secret Manager の値（Slack の鍵・GAS の URL・ハッシュ用の鍵）、
Slack アプリの設定、Cloud Scheduler のジョブ。研究をそのまま始められる状態に戻る。

使い方（gcloud にログイン済みであること）:
    bash scripts/reset_data.sh            # 何が消えるかを表示し、プロジェクトIDの入力で実行
    bash scripts/reset_data.sh --dry-run  # 表示だけ
    bash scripts/reset_data.sh --logs     # Cloud Run のログも消す
reset_data.sh が .venv を用意して requirements.txt のパッケージを入れてから、このファイルを実行する。
"""

import argparse
import os
import subprocess
import sys

try:
    from google.cloud import firestore, tasks_v2
    from slack_sdk import WebClient
    from slack_sdk.errors import SlackApiError
except ImportError:
    sys.exit("必要なパッケージがありません。bash scripts/reset_data.sh から実行してください。")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_env():
    """scripts/env.sh（と env.local.sh）の値を読み込む。"""
    out = subprocess.run(["bash", "-c", "source scripts/env.sh >/dev/null && env -0"], cwd=ROOT,
                         capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit(out.stderr.strip() or "scripts/env.sh を読み込めませんでした。")
    env = dict(kv.split("=", 1) for kv in out.stdout.split("\0") if "=" in kv)
    return env["PROJECT_ID"], env["REGION"], env["QUEUE"], env["SERVICE"]


def credentials():
    """Application Default Credentials があればそれを、なければ gcloud のログインを使う。"""
    try:
        import google.auth
        creds, _ = google.auth.default()
        return creds
    except Exception:
        from google.oauth2.credentials import Credentials
        token = subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True)
        if token.returncode != 0:
            sys.exit("gcloud にログインしていません（gcloud auth login）。")
        return Credentials(token.stdout.strip())


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="消す対象を表示するだけ")
    ap.add_argument("--logs", action="store_true", help="Cloud Run のログも消す")
    args = ap.parse_args()

    project, region, queue, service = load_env()
    creds = credentials()
    db = firestore.Client(project=project, credentials=creds)
    tasks = tasks_v2.CloudTasksClient(credentials=creds)
    queue_name = tasks.queue_path(project, region, queue)

    collections = list(db.collections())
    counts = {c.id: sum(1 for _ in c.list_documents()) for c in collections}
    installs = [(d.id, d.to_dict() or {}) for d in db.collection("installations").stream()]
    pending = sum(1 for _ in tasks.list_tasks(parent=queue_name))

    print(f"プロジェクト {project} で消すもの:")
    print(f"  Slack の Bot トークン: {len(installs)} ワークスペース"
          + "".join(f"\n    - {i.get('team_name') or tid}" for tid, i in installs))
    print("  Firestore: " + (", ".join(f"{k} {v}件" for k, v in counts.items()) or "なし"))
    print(f"  Cloud Tasks（{queue}）: 未処理 {pending} 件")
    print(f"  Cloud Run のログ: {'消す' if args.logs else '消さない（--logs で消す）'}")
    if args.dry_run:
        print("\n--dry-run なので、何も消していません。")
        return
    if input(f"\nすべて削除します（元に戻せません）。続けるならプロジェクトID「{project}」を入力: ").strip() != project:
        sys.exit("中止しました。")

    # 1. Slack: トークンを無効化してから記録を消す（逆だとトークンが分からなくなる）
    for tid, inst in installs:
        token = inst.get("bot_token")
        if not token:
            continue
        try:
            WebClient(token=token).auth_revoke()
            print(f"  Slack: {inst.get('team_name') or tid} のトークンを無効化しました（Bot が外れます）")
        except SlackApiError as exc:
            print(f"  Slack: {inst.get('team_name') or tid} は無効化済みでした（{exc.response.get('error')}）")

    # 2. Firestore
    for c in collections:
        db.recursive_delete(c)
        print(f"  Firestore: {c.id} を削除しました")

    # 3. Cloud Tasks
    if pending:
        tasks.purge_queue(name=queue_name)
        print(f"  Cloud Tasks: {queue} を空にしました")

    # 4. Cloud Run のログ
    if args.logs:
        names = subprocess.run(["gcloud", "logging", "logs", "list", f"--project={project}", "--format=value(.)"],
                               capture_output=True, text=True).stdout.split()
        for name in (n for n in names if "/logs/run.googleapis.com" in n):
            log = name.rsplit("/logs/", 1)[1].replace("%2F", "/")
            r = subprocess.run(["gcloud", "logging", "logs", "delete", log, f"--project={project}", "--quiet"],
                               capture_output=True, text=True)
            print(f"  ログ: {log} を" + ("削除しました" if r.returncode == 0 else f"削除できませんでした（{r.stderr.strip()[:200]}）"))

    print(f"""
完了しました。残りは手作業です:
  1. 研究データのシート: スプレッドシートの［拡張機能］→［Apps Script］で、gas/Code.gs の最新版を貼って保存し、
     関数 resetResearchData を選んで実行（type ごとのタブの2行目以降を消す。1行目の見出しは残る）
  2. 月例アンケートの回答: フォームを作った Apps Script で scripts/月例アンケート_作成.gs の最新版を貼って保存し、
     関数 deleteAllSurveyResponses を選んで実行（回答の送信先スプレッドシートがあれば、その行も消す）
  3. Slack: テスト用ワークスペースから Bot が外れています。もう一度試すときは /slack/install から入れ直す""")


if __name__ == "__main__":
    main()
