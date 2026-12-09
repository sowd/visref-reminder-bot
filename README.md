# visref-reminder-bot

Slack のチャンネルで「動画を見て振り返る」ことが続くように、勤務日の朝に声をかける Bot です。
VisRef（Apple Watch／MESH で切り出した動画を Slack に投稿するアプリ）と組み合わせて使います。
「乳幼児教育現場の動画省察習慣化に関する長期実証研究（VisRef長期実証）」の研究用 Bot を兼ねます。

## 特徴

- **誰でもインストールできます**（ワークスペースの許可リストはありません）。
- **インストール時に、施設として研究に参加するかを選びます**（同意ページ）。参加すると、招待されたチャンネルは**実験モード**で始まり、声かけが時期とともに減っていきます。参加しない場合は**通常モード**（声かけを減らさない）です。
- **メンバー一人ひとりの同意は、Bot が個別メッセージ（DM）でお願いします**。研究用に記録するのは、同意したメンバーの返信・リアクションだけです（案A）。Bot の声かけは同意に関係なくチャンネル全体に送ります。
- **投稿の文章や動画の中身は保存・解析しません**。返信を数えるために本文を含むイベントを受信しますが、使うのは「スレッドへの返信か」「誰の返信か（同意の確認用）」「時刻」だけで、本文は読みません・保存しません・ログに出しません。
- 研究データは**1つの Google スプレッドシート**（GAS）に送ります。ワークスペース・チャンネル・動画は、**秘密の鍵でハッシュ化した ID** で記録し、同じ施設・同じチャンネルなら同じ値になります。ユーザーを識別する値はシートに出しません。

## 使い方

1. 案内されたインストールページ（`<SERVICE_URL>/slack/install`。URL は研究担当者から個別に届きます）を開く
2. 研究に参加するか（施設の責任者として同意するか）を選んで「Slack に追加する」
   - 研究参加の場合、完了ページに**施設ID**（`team_hash` と同じ値）が表示されます。`/visref-reminder status` でも確認できます
3. 使いたいチャンネルで `/invite @visref-reminder-bot`
   - 研究参加のワークスペースでは、その日が**実験開始日**（0日目）になり、チャンネルのメンバーに同意のお願いの DM が届きます。後からチャンネルに入った人にも届きます

### コマンド `/visref-reminder`

| コマンド | 動作 | 実行できる人 |
| --- | --- | --- |
| `status` | このチャンネルのモード・開始日・時期と、ワークスペースの研究参加の状態 | 誰でも |
| `consent` | 同意のお願いの DM をもう一度受け取る | 誰でも |
| `withdraw` | 自分の同意を撤回する（DM のボタンで、これまでの記録の利用可／破棄希望を選ぶ） | 誰でも |
| `bye keep` / `bye delete` | ワークスペースの研究参加を終了し、全チャンネルを通常モードに戻す。keep＝それまでのデータの研究利用を認める、delete＝破棄を希望。**再参加はできません**（アンインストール・再インストールしても実験モードにはなりません） | ワークスペースの管理者 |
| `help` | 使い方 | 誰でも |

## 2つのモード

### 通常モード（研究に参加しない場合、bye の後、12か月経過後）

| 機能 | いつ |
| --- | --- |
| 受け取りの反応（:eyes:） | 動画が共有されるたび |
| 今日の1本（前の勤務日からの動画件数） | 毎勤務日の朝 |
| お休みのリマインド | 勤務日で2日続けて動画がないとき（今日の1本の代わり） |
| 週のまとめ | 週の最初の勤務日（今日の1本に添える） |

### 実験モード（研究に参加したワークスペース）

チャンネルに招待された日を開始日（0日目）として、機能を段階的に減らします（[app/phases.py](app/phases.py)）。

| 時期 | 期間 | 今日の1本 | 反応 | リマインド | まとめ |
| --- | --- | --- | --- | --- | --- |
| 導入日 | 0日目 | ― | ○ | ○ | ― |
| 立ち上げ週 | 1〜7日目 | 毎勤務日 | ○ | ○ | ― |
| 定着期① | 8〜21日目 | 週2回 | ○ | ○ | ― |
| 定着期② | 22日目〜2ヶ月目末 | 週1回 | ○ | ○ | 週 |
| 移行期 | 3〜6ヶ月目 | ― | ― | ○ | 月 |
| 自走期 | 7〜11ヶ月目 | ― | ― | ○ | ― |
| お休み期間 | 12ヶ月目 | ― | ― | ― | ― |
| 終了 | 12ヶ月以降 | 「実験期間が終わりました」と1回知らせ、通常モードに戻る | | | |

共通のきまり: 勤務日＝土日・国民の祝日（振替休日を含む）以外。1日に送るのは1通まで（リマインドが今日の1本に優先、まとめは同じ投稿に添える）。リマインドは、次の動画が共有されるか勤務日で3日たつまで再送しない。判定は毎朝 08:30（JST）。

### 月例アンケートのお知らせ（実験モード、同意したメンバーへの DM）

- **いつ**: k回目（k=1〜12）は、開始日の**ちょうど k か月後**の朝。その日が勤務日でなければ**直前の勤務日**（例: 開始 12/9 → 1/8、2/9、…、12回目は翌年 12/9）。12か月目のお休み期間も送ります（チャンネルへの声かけとは別扱い）
- **だれに**: 実験モードのチャンネルにいて、研究参加に同意したメンバー。複数のチャンネルにいても月1回だけ
- **内容**: 「同意したときに届いたメッセージのリンクから回答してください」という案内。3・6・9・12回目は「今月は、追加の質問がある月です」と書く（フォームの「今月は、追加の質問がある月ですか」の分岐に対応）。同意したときの DM では、まず一度「はじめて」で回答するよう案内する
- **被験者コードと施設ID**: 同意したときの DM で、コードと、コード・施設ID入りのアンケート URL（`SURVEY_URL_TEMPLATE`）を1回だけ伝えます。コードはどこにも保存しないので、毎月の DM にはコードを入れられません。代わりに、施設IDだけ入った URL を「メッセージが見つからないとき」用に添えます
- フォームは [scripts/月例アンケート_作成.gs](scripts/月例アンケート_作成.gs) で作り、実行ログの「事前入力リンク」を `SURVEY_URL_TEMPLATE` に設定します（被験者コード欄の値が `{code}`、施設ID欄の値が `{facility}` になっている URL）

## 研究データ（スプレッドシート）

送るのは、研究に参加しているワークスペースの実験モードのチャンネルだけです。シートは type ごとに分かれ、見出しは自動で作られます（[gas/Code.gs](gas/Code.gs)）。

| type | いつ | 主な列 |
| --- | --- | --- |
| `workspace_consent` | 研究参加を選んでインストールしたとき | team_hash, label, version |
| `workspace_withdrawn` | bye のとき | team_hash, data_choice |
| `consent` | メンバーの同意・不同意・撤回 | team_hash, status, data_choice（人を特定する列はない） |
| `experiment_start` | チャンネルで実験が始まったとき | team_hash, channel_hash, exp_start |
| `video_shared` | 動画が共有されるたび | video_hash, date, time, phase, prompted（その日の声かけの後か） |
| `bot_message` | 声かけを送るたび。月例アンケートの DM を送った日も1行（`message=survey_dm`） | date, sent_at, phase, message（survey_dm の行は survey_number, survey_extra, recipients＝そのチャンネルから DM した人数） |
| `daily_summary` | 毎朝、前日分 | videos, prompted_videos, unprompted_videos, video_reactions, replies（同意者のみ） |
| `video_followup` | 共有の7日後 | reactions, replies, distinct_repliers, first_reply_minutes（同意者のみ） |

- **どの園かの突き合わせ**: シートには施設名が入りません。研究参加でインストールすると、完了ページに施設ID（＝`team_hash`）が表示され、`/visref-reminder status` では施設IDと、実験中のチャンネルのチャンネルID（＝`channel_hash`）も表示されます。園からこの ID を知らせてもらい、研究担当の手元で「施設ID ↔ 園名」の対応表を管理してください（対応表はリポジトリやシートに入れない）
- `label` 列は以前の「施設コード」入力欄の名残で、いまは空です
- `team_hash` / `channel_hash` / `video_hash` は HMAC-SHA256（秘密の鍵 `HASH_SALT`）の先頭12文字。鍵は研究期間中に変えないでください（変えると同一性が追えなくなります）
- 動画は VisRef（施設の端末）が投稿するため、動画の件数は施設単位の記録です。メンバー個人の同意で絞るのは、返信とリアクションです
- 同意者の返信者を数えるため、ユーザーのハッシュ値を動画ごとに一時的に Firestore に持ち、`video_followup` を送った時点で消します

### GAS の準備（研究全体で1回）

1. 記録用の Google スプレッドシートを作り、［拡張機能］→［Apps Script］に [gas/Code.gs](gas/Code.gs) を貼って保存
2. ［デプロイ］→［新しいデプロイ］→「ウェブアプリ」、実行ユーザー: 自分、アクセス: 全員
3. 表示された `https://script.google.com/macros/s/…/exec` を、`scripts/setup.sh` 実行時に `vrr-gas-url` として登録（施設には知らせない）

行は type ごとのタブ（`workspace_consent` など）に入ります。最初からある「シート1」には何も書かれません。

---

以下は開発者向けの情報です。

## アーキテクチャ

```
/slack/install (同意ページ) → Slack OAuth → /slack/oauth_redirect → installations/{team}.research
Slack Events → Cloud Run POST /slack/events（署名検証、即200。本文は参照しない）
  ├ 動画の共有（message/file_share, video/*）→ Cloud Tasks → :eyes: ・件数 ・GAS
  ├ 動画スレッドへの返信／動画へのリアクション（同意者のみ）→ Firestore の件数
  └ Bot の参加 → チャンネル登録（研究参加なら実験モード）→ メンバーへ同意 DM
/slack/interactions（同意ボタン）・/slack/commands（/visref-reminder）→ Cloud Tasks
Cloud Scheduler 08:30 JST → /cron/daily → チャンネルごとの daily タスク
  └ 前日の daily_summary と 7日後の video_followup を GAS へ → 今日の声かけ
```

## リポジトリに入れないもの

このリポジトリは公開を前提にしています。秘密の値とデプロイ先ごとの値は、次の場所に置きます。

| 値 | 置き場所 |
| --- | --- |
| Slack の Signing Secret・Client ID・Client Secret、GAS の URL、ハッシュ用の鍵 | GCP の Secret Manager（`setup.sh` が登録） |
| プロジェクト ID、説明書（全文）の URL、アンケートの URL | `scripts/env.local.sh`（`.gitignore` 済み） |
| デプロイ先の URL を書き込んだ manifest | `slack/manifest.local.yaml`（`.gitignore` 済み） |

インストールページの URL は README にもコードにも書かず、参加施設にだけ個別に案内します（誰でも研究参加を選べてしまうため）。

## セットアップ（イチから）

新しい環境に入れるときも、作り直すときも、この手順で進めます。必要なもの: `gcloud`（ログイン済み）、課金を有効にできる Google Cloud の課金アカウント、Slack アプリを作れる Slack アカウント、Google アカウント（GAS 用）。

### 1. GAS（研究データのシート）を用意する

上の「GAS の準備」のとおり。研究を続けているなら、既存のシートと URL をそのまま使います（作り直すと記録が別のシートに分かれます）。

### 2. Slack アプリを用意する

- **新しく作る**: https://api.slack.com/apps → Create New App → From a manifest → [slack/manifest.yaml](slack/manifest.yaml) を貼る（URL は手順 7 で入れるので、`REPLACE-WITH-SERVICE-URL` のままでよい。保存時の URL 確認エラーは無視してよい）
- **既存のアプリを使う**: そのままでよい（手順 7 で URL を差し替える）

Basic Information → App Credentials の **Signing Secret / Client ID / Client Secret** を控えておく。

### 3. GCP プロジェクトを作る

```bash
gcloud projects create <PROJECT_ID> --name="VisRef Reminder Bot"
gcloud billing accounts list                       # 課金アカウント ID を確認
gcloud billing projects link <PROJECT_ID> --billing-account=<BILLING_ACCOUNT_ID>
```

プロジェクト ID は世界で一意です。すでに使われている場合や、削除して30日以内の ID は使えないので、別の ID にします。

### 4. このデプロイの設定を書く

```bash
cp scripts/env.local.example.sh scripts/env.local.sh
```

`scripts/env.local.sh` の `PROJECT_ID`、`CONSENT_DOC_URL`（説明書の全文。Google ドライブなら「リンクを知っている全員が閲覧可」に）、月例アンケートを使うなら `SURVEY_URL_TEMPLATE`（Google フォームの事前入力リンク。被験者コード欄の値を `{code}`、施設ID欄の値を `{facility}` にしたもの）を書く。

### 5. GCP の準備（API、Firestore、サービスアカウント、キュー、秘密の値）

```bash
bash scripts/setup.sh
```

最後に5つの値を聞かれます（入力は画面に出ません）: Slack の Signing Secret・Client ID・Client Secret、GAS の URL、ハッシュ用の鍵。

- **ハッシュ用の鍵**は `openssl rand -hex 32` で作った値を入れる。**研究を続けているなら、前と同じ鍵を入れる**（変えると同じ施設・チャンネルでも別の ID になり、記録がつながらない）。どこかに安全に控えておく
- `Cloud Tasks queue` のところで `PERMISSION_DENIED`（`cloudtasks.queues.create`）が出ることがある。プロジェクトを作った直後は権限の反映に数分〜十数分かかるためなので、少し待ってから `bash scripts/setup.sh` をもう一度実行する（済んだ手順は飛ばされる）

### 6. デプロイする

```bash
bash scripts/deploy.sh
```

最後に Slack 用の URL と、インストール（同意ページ）の URL が表示されます。

### 7. Slack アプリに URL を入れる

```bash
sed 's#https://REPLACE-WITH-SERVICE-URL#<表示された URL>#g' slack/manifest.yaml > slack/manifest.local.yaml
```

Slack アプリの App Manifest を `slack/manifest.local.yaml` の内容に置き換えて保存する（Event Subscriptions の URL 確認が出たら Verify）。

### 8. 配布を有効にする

Manage Distribution → Activate Public Distribution。「Remove Hard Coded Information」は、このコードにはトークン等が書かれていないのでチェックしてよい。施設には Shareable URL ではなく、手順 6 の `/slack/install` を案内する。

### 9. 動作を確かめる

1. `/slack/install` を開き、テスト用ワークスペースに「研究に参加する」で追加（完了ページに施設IDが出る）
2. テスト用チャンネルで `/invite @visref-reminder-bot` → 開始のメッセージと同意 DM が届く
3. シートに `workspace_consent`・`experiment_start` のタブができている
4. `/visref-reminder status` でモードと時期を確認

### 実験開始前にテストのデータを全部消す（リセット）

テストで溜まったログイン情報（Slack のトークン）や記録を、クラウドからすべて消して、研究を始められる状態に戻します。**研究が始まってからは実行しないでください**（参加施設の Bot が外れ、記録が消えます）。

**残るもの**: Cloud Run のサービス、Secret Manager の値（Slack の鍵、GAS の URL、ハッシュ用の鍵）、Slack アプリの設定、毎朝の Cloud Scheduler、シートのタブと見出し、フォームの質問。リセットのあと、デプロイし直さずにそのまま使えます。

#### 手順

1. **何が消えるかを確認する**

   ```bash
   bash scripts/reset_data.sh --dry-run
   ```

   初回は `.venv`（このスクリプト用の Python 環境。Git には入らない）を作り、`requirements.txt` のパッケージを入れます。gcloud にログインしていれば、ほかの準備は要りません。

2. **GCP と Slack のデータを消す**

   ```bash
   bash scripts/reset_data.sh --logs
   ```

   プロジェクト ID を入力すると実行します（入力が違えば中止）。`--logs` を外すと、ログは残します。

3. **研究データのシートを消す**: スプレッドシートの［拡張機能］→［Apps Script］で、[gas/Code.gs](gas/Code.gs) の最新版を貼って保存 → 関数 `resetResearchData` を選んで［実行］。Bot が作ったタブ（`workspace_consent` など）の2行目以降を消します。1行目の見出しとタブ、それ以外のタブは残ります。ウェブアプリのデプロイし直しは不要です

4. **月例アンケートの回答を消す**: フォームを作った Apps Script で、[scripts/月例アンケート_作成.gs](scripts/月例アンケート_作成.gs) の最新版を貼って保存 → 関数 `deleteAllSurveyResponses` を選んで［実行］。フォームの回答と、回答の送信先スプレッドシートの行（見出し以外）を消します

5. **テスト用ワークスペースからアプリを削除する（任意）**: Slack の「アプリを管理する」で visref-reminder-bot を削除すると、次のインストールで許可画面から試せます

#### 消えるもの

| 対象 | 手順 |
| --- | --- |
| Slack の Bot トークン（無効化され、各ワークスペースから Bot が外れる） | 2 |
| Firestore の全データ（インストール、チャンネル、日ごと・動画ごとの件数、同意、研究終了の記録） | 2 |
| Cloud Tasks のキューに残っている未処理の処理 | 2 |
| Cloud Run のログ（アクセス元の IP アドレスなど） | 2（`--logs` のとき） |
| 研究データのシートの行 | 3 |
| 月例アンケートの回答 | 4 |

被験者コードはどこにも保存していないので、消すものはありません。テストで伝えたコードは、本番では使われません（同意し直すと新しいコードが届きます）。

### 作り直すときの注意

- **参加中の施設がある場合**: インストール情報（Slack のトークン）は Firestore にあるので、プロジェクトを作り直すと全施設がインストールし直しになります。実験の開始日・同意の記録も消えるため、研究期間中の作り直しは避けてください
- **古いプロジェクトを消す**: `gcloud projects delete <古い PROJECT_ID>`（30日間は復元可能）
- **テストで `bye` したワークスペースを戻す**: Firestore の `withdrawn_workspaces/{team_hash}` を削除し、`/slack/install` から研究参加で入れ直してから、チャンネルで `/remove` → `/invite` する。本番の施設には使わないこと

## 運用

| 変更したいもの | 方法 |
| --- | --- |
| コード | `bash scripts/deploy.sh` |
| 説明書の URL、アンケートの URL | `scripts/env.local.sh` を変えて `bash scripts/deploy.sh` |
| 説明書の版（内容を大きく改訂したとき） | `CONSENT_VERSION=v2 bash scripts/deploy.sh`（または `scripts/env.local.sh` に書く） |
| 毎朝の時刻 | `DAILY_CRON="0 8 * * *" bash scripts/deploy.sh` |
| 実験開始前にテストのデータを全部消す | `bash scripts/reset_data.sh --dry-run` で確認 → 手順は「[実験開始前にテストのデータを全部消す（リセット）](#実験開始前にテストのデータを全部消すリセット)」 |
| 手動で毎朝の処理を動かす | `gcloud scheduler jobs run visref-reminder-daily --location=asia-northeast1 --project=<PROJECT_ID>` |

ログ: `gcloud run services logs tail visref-reminder-bot --region=asia-northeast1 --project=<PROJECT_ID>`

## テスト

```bash
pip install -r requirements.txt pytest
python -m pytest -q tests   # 時期・勤務日・毎朝の判定・同意・本文を使わないことの確認（GCP不要）
```

## ライセンス

[MIT](LICENSE)
