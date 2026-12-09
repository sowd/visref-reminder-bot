/**
 * visref-reminder-bot 研究データ受信用 Google Apps Script
 *
 * 使い方:
 *  1. 記録用の Google スプレッドシートを作り、［拡張機能］→［Apps Script］を開く
 *  2. このファイルの内容を Code.gs に貼り付けて保存
 *  3. ［デプロイ］→［新しいデプロイ］→ 種類「ウェブアプリ」
 *       実行ユーザー: 自分 / アクセスできるユーザー: 全員
 *  4. 表示された URL（https://script.google.com/macros/s/…/exec）を、Bot のサーバー設定
 *     （Secret Manager の vrr-gas-url）に登録する。研究全体でこのシート1つだけを使う
 *
 * Bot から届く行は、type ごとに別のシートへ追記されます:
 *   workspace_consent   … 施設が研究参加に同意してインストールした
 *   workspace_withdrawn … 施設が研究参加を終了した（data_choice: keep/delete）
 *   consent             … メンバーの同意・不同意・撤回（人を特定する列はない）
 *   experiment_start    … チャンネルで実験モードが始まった（開始日）
 *   video_shared        … 動画が共有された（日時、時期、声かけの後かどうか）
 *   bot_message         … Bot が送った声かけ（種類、時期）
 *   daily_summary       … 前日の件数（動画、声かけの後／なしの動画、同意者のリアクション・返信）
 *   video_followup      … 動画ごとの共有7日後の集計（同意者の返信数・返信者数・最初の返信までの分数）
 * 1行目の見出しは自動で作られ、新しい項目が増えたら右端に列が追加されます。
 * ワークスペース・チャンネル・動画は、Bot 側の秘密の鍵でハッシュ化した ID（team_hash など）で届きます。
 * 投稿の文章・動画・ファイル名・ユーザー ID は送られてきません。
 *
 * 実験開始前にテストの行を消すときは、関数 resetResearchData をエディタから実行する（見出し行は残る）。
 */

const ALLOWED_TYPES = ['workspace_consent', 'workspace_withdrawn', 'consent', 'experiment_start',
  'video_shared', 'bot_message', 'daily_summary', 'video_followup'];

function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const body = JSON.parse(e.postData.contents || '{}');
    if (body.source !== 'visref-reminder-bot' || !Array.isArray(body.rows)) {
      return json_({ ok: false, error: 'bad request' });
    }
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    let written = 0;
    body.rows.forEach(function (row) {
      if (!row || ALLOWED_TYPES.indexOf(row.type) < 0) return;
      appendRow_(ss, row.type, row);
      written++;
    });
    return json_({ ok: true, written: written });
  } catch (err) {
    return json_({ ok: false, error: String(err) });
  } finally {
    lock.releaseLock();
  }
}

function doGet() {
  return json_({ ok: true, app: 'visref-reminder-bot data sink' });
}

function appendRow_(ss, sheetName, row) {
  let sheet = ss.getSheetByName(sheetName);
  if (!sheet) {
    sheet = ss.insertSheet(sheetName);
  }
  let headers = sheet.getLastColumn() > 0
    ? sheet.getRange(1, 1, 1, sheet.getLastColumn()).getValues()[0]
    : [];
  const missing = Object.keys(row).filter(function (k) { return headers.indexOf(k) < 0; });
  if (missing.length > 0) {
    headers = headers.concat(missing);
    sheet.getRange(1, 1, 1, headers.length).setValues([headers]).setFontWeight('bold');
    sheet.setFrozenRows(1);
  }
  const values = headers.map(function (h) { return row[h] === undefined || row[h] === null ? '' : row[h]; });
  sheet.appendRow(values);
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

/**
 * 研究データを全部消す（実験開始前に、テストの行を消すため）。
 * Apps Script のエディタで関数 resetResearchData を選んで実行する。
 * Bot から届いた type ごとのタブ（ALLOWED_TYPES の名前のもの）の、2行目以降を削除する。
 * 1行目の見出しとタブそのものは残す。それ以外のタブには触らない。
 * ウェブアプリ（doPost）からは呼べない。元に戻すには［ファイル］→［変更履歴］を使う。
 */
function resetResearchData() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    ss.getSheets().forEach(function (sheet) {
      if (ALLOWED_TYPES.indexOf(sheet.getName()) < 0) return;
      const rows = sheet.getLastRow() - 1;
      if (rows > 0) {
        // 見出し（固定行）以外の行をすべて消すとエラーになるため、空行を1つ足してから消す
        sheet.insertRowAfter(sheet.getLastRow());
        sheet.deleteRows(2, rows);
      }
      Logger.log(sheet.getName() + ': ' + Math.max(rows, 0) + ' 行を削除（見出しは残す）');
    });
    Logger.log('完了しました。');
  } finally {
    lock.releaseLock();
  }
}
