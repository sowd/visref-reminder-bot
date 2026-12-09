/**
 * VisRef長期実証研究　月例アンケート — Google フォームを組み立てる GAS
 *
 * 使い方
 *  1. https://script.google.com で「新しいプロジェクト」を作り、このファイルの中身を貼る
 *  2. 関数 buildMonthlySurvey を選んで実行（初回は権限の許可を求められる）
 *  3. 実行ログに出る「事前入力リンク（SURVEY_URL_TEMPLATE）」を控える
 *     → Bot の scripts/env.local.sh の SURVEY_URL_TEMPLATE に設定する
 *
 * 注意
 *  - FORM_ID のフォームの質問を、いったん全部消してから作り直します。
 *    回答が1件でもあるフォームでは止まります（回答を守るため）。
 *  - 強介入群のみのセクション（相互期待感・心理的安全性・保育士ストレス評定尺度）は、
 *    尺度の項目を入れる場所だけ作ってあります。承認済みの質問紙の項目を手で入れてください。
 *  - 習慣の自動性（SRHI-J）は倫理変更分 No.8 の承認後に使う項目です。
 */

const FORM_ID = '1T7XtIuRVf1oCx_SMv4_oX-QIHuV-n1KoxMdwDFjFf-k';

// 事前入力する目印。ログの URL ではこれが {code}（被験者コード）と {facility}（施設ID）に置き換わる
const CODE_MARK = 'CODEMARK0';
const FACILITY_MARK = 'FACILITYMARK0';

const KIND_NORMAL = 'いつもの質問だけ';
const KIND_EXTRA = '3か月ごとの追加の質問がある月';
const GROUP_STRONG = '研究スタッフが訪問している施設';
const GROUP_WEAK = '研究スタッフの訪問がない施設';

const BEHAVIOR = '動画での振り返り';
const SRHI_J = [
  `${BEHAVIOR}は現在，頻繁に行っている`,
  `${BEHAVIOR}は自動的（無意識的）にやっている`,
  `${BEHAVIOR}は思い出さなくても，やれる`,
  `${BEHAVIOR}はやらないと，気持ちが悪い`,
  `${BEHAVIOR}は意識して考えることなくやっている`,
  `${BEHAVIOR}はやらないようにするには，我慢する必要がある`,
  `${BEHAVIOR}は毎日・毎週・毎月の決まり事のようになっている`,
  `${BEHAVIOR}は気がついたら始めていることがある`,
  `${BEHAVIOR}をやらないことは考えられない`,
  `${BEHAVIOR}はやり方をいちいち考える必要がない`,
  `${BEHAVIOR}をやることは，とても自分らしいことだ`,
  `${BEHAVIOR}はすでに長い間，やってきている`,
];
const SEVEN = ['1 全くあてはまらない', '2 あてはまらない', '3 ややあてはまらない', '4 どちらでもない',
  '5 ややあてはまる', '6 あてはまる', '7 とてもあてはまる'];
const COUNTS = ['0回', '1〜2回', '3〜5回', '6〜10回', '11回以上'];

function buildMonthlySurvey() {
  const form = FormApp.openById(FORM_ID);
  if (form.getResponses().length > 0) {
    throw new Error('このフォームにはすでに回答があります。作り直すと回答と質問の対応が崩れるので止めました。');
  }
  form.getItems().forEach(it => form.deleteItem(it));

  form.setTitle('VisRef長期実証研究　月例アンケート')
    .setDescription(
      'このアンケートは「乳幼児教育現場の動画省察習慣化に関する長期実証研究」の月例アンケートです。所要時間は5分ほど' +
      '（3か月ごとの追加の質問がある月は10分ほど）です。\n' +
      'お名前やメールアドレスは聞きません。回答は被験者コードでつなぎ、研究以外には使いません。' +
      '答えたくない質問は飛ばしてかまいません。この1か月のことを思い出して答えてください。')
    .setCollectEmail(false)
    .setAllowResponseEdits(false)
    .setLimitOneResponsePerUser(false)
    .setProgressBar(true)
    .setConfirmationMessage('ご回答ありがとうございました。来月もよろしくお願いします。');

  // ---- 1. 回答者 ------------------------------------------------------------
  const code = form.addTextItem()
    .setTitle('被験者コード（または研究ID）')
    .setHelpText('研究への参加に同意したときに Bot から届いたメッセージに書かれている5桁の番号です。' +
      'そのメッセージのリンクから開くと、すでに入っています。研究スタッフが訪問している施設の方は、研究IDを入れてください。')
    .setRequired(true);
  code.setValidation(FormApp.createTextValidation()
    .setHelpText('半角の英数字で入れてください（例：01234）')
    .requireTextMatchesPattern('^[A-Za-z0-9-]{4,12}$').build());

  const facility = form.addTextItem()
    .setTitle('施設ID（わからなければ空欄で構いません）')
    .setHelpText('動画を共有している Slack のチャンネルで /visref-reminder status と入力すると表示される、英数字12文字の ID です。')
    .setValidation(FormApp.createTextValidation()
      .setHelpText('半角の英数字で入れてください')
      .requireTextMatchesPattern('^[A-Za-z0-9]{6,32}$').build());

  form.addCheckboxItem()
    .setTitle('この1か月のあなたの立場（あてはまるものすべて）')
    .setChoiceValues(['クラス担任', 'フリー・補助', '返信役', '主任・園長などの管理職'])
    .showOtherOption(true);

  // ---- 2. この1か月の振り返り ------------------------------------------------
  form.addPageBreakItem().setTitle('この1か月の振り返り')
    .setHelpText('この1か月のことを思い出して、だいたいで答えてください。');

  form.addMultipleChoiceItem()
    .setTitle('VisRef の動画を見て、自分の保育を振り返った回数は、だいたい何回ですか')
    .setChoiceValues(COUNTS);
  form.addMultipleChoiceItem()
    .setTitle('ボタン（Apple Watch や MESH）を押して、場面を残した回数は、だいたい何回ですか')
    .setChoiceValues(COUNTS);
  form.addCheckboxItem()
    .setTitle('動画を見たのは、主にどんなときでしたか（あてはまるものすべて）')
    .setChoiceValues(['午睡中', '休憩中', '保育のあと・退勤前', '会議や打ち合わせ', '自宅など勤務時間外', '見なかった'])
    .showOtherOption(true);
  form.addCheckboxItem()
    .setTitle('動画を見るきっかけになったものは何でしたか（あてはまるものすべて）')
    .setChoiceValues(['Bot の声かけ', '同僚の投稿や返信', '返信役からの声かけ',
      '決めていた日課（例：午睡に入ったら見る）', '自分で気になって', '見なかった'])
    .showOtherOption(true);
  form.addMultipleChoiceItem()
    .setTitle('動画について、同僚と話したり、Slack で返信し合ったりしたことはありましたか')
    .setChoiceValues(['なかった', '1〜2回', '3回以上']);

  // ---- 3. 習慣（SRHI-J） ------------------------------------------------------
  form.addPageBreakItem().setTitle('動画での振り返りの習慣')
    .setHelpText('ここでの「動画での振り返り」は、VisRef の動画を見て自分の保育を振り返ることを指します。\n' +
      '「あなたにとって、動画での振り返りは…」として、それぞれどのくらいあてはまるかを選んでください。' +
      '正解や望ましい答えはありません。いまの感覚のまま答えてください。');
  form.addGridItem()
    .setTitle('あなたにとって、動画での振り返りは…')
    .setRows(SRHI_J)
    .setColumns(SEVEN);

  // ---- 4. 負担と役立ち感 ------------------------------------------------------
  form.addPageBreakItem().setTitle('負担と役立ち感');
  form.addScaleItem()
    .setTitle('この1か月、動画での振り返りは負担でしたか')
    .setBounds(1, 5).setLabels('まったく負担でなかった', 'とても負担だった');
  form.addScaleItem()
    .setTitle('この1か月、動画での振り返りは、保育に役立ちましたか')
    .setBounds(1, 5).setLabels('まったく役立たなかった', 'とても役立った');
  form.addMultipleChoiceItem()
    .setTitle('Bot の声かけの回数は、どうでしたか')
    .setChoiceValues(['多すぎる', 'ちょうどよい', '少なすぎる', '気づかなかった', 'Bot の声かけはなかった（お休み期間など）']);
  form.addMultipleChoiceItem()
    .setTitle('返信役や同僚からの返信は、振り返りを続ける助けになりましたか')
    .setChoiceValues(['とてもなった', 'ややなった', 'どちらともいえない', 'あまりならなかった', 'まったくならなかった', '返信はなかった']);

  // ---- 5. 自由記述 ＋ 分岐 ----------------------------------------------------
  form.addPageBreakItem().setTitle('ひとこと（任意）');
  form.addParagraphTextItem()
    .setTitle('この1か月で、動画を見て気づいたことや、よかった場面があれば教えてください')
    .setHelpText('子どもや同僚の名前は書かないでください。');
  form.addParagraphTextItem()
    .setTitle('困ったこと、やめたくなったこと、研究チームへの要望があれば教えてください');
  const kind = form.addMultipleChoiceItem()
    .setTitle('今月のアンケートの種類')
    .setHelpText('Bot のお知らせに「3か月ごとの追加の質問がある月です」と書かれていたら、下を選んでください。わからなければ上を選んでください。')
    .setRequired(true);

  // ---- 6. 3か月ごとの追加（両群） ---------------------------------------------
  const sec6 = form.addPageBreakItem().setTitle('3か月ごとの追加の質問')
    .setHelpText('3か月に1回だけお聞きする質問です。');
  form.addParagraphTextItem()
    .setTitle('この3か月で、動画での振り返りの続け方や、振り返りへの気持ちに変化はありましたか');
  const group = form.addMultipleChoiceItem()
    .setTitle('あなたの施設は、次のどちらですか')
    .setRequired(true);

  // ---- 7. 強介入群のみ ----------------------------------------------------------
  const sec7 = form.addPageBreakItem().setTitle('訪問している施設の方への追加の質問')
    .setHelpText('研究スタッフが訪問している施設の方にだけお聞きしています。');
  form.addSectionHeaderItem().setTitle('【項目を入れる】相互期待感の質問紙（3か月ごとの追加項目）')
    .setHelpText('承認済みの質問紙の項目を、この下にグリッドなどで追加してください。この説明は入力後に消してください。');
  form.addSectionHeaderItem().setTitle('【項目を入れる】心理的安全性の質問紙')
    .setHelpText('承認済みの質問紙の項目を、この下に追加してください。この説明は入力後に消してください。');
  form.addSectionHeaderItem().setTitle('【項目を入れる】保育士ストレス評定尺度')
    .setHelpText('承認済みの尺度の項目を、この下に追加してください。この説明は入力後に消してください。');

  // ---- 分岐の設定 -------------------------------------------------------------
  kind.setChoices([
    kind.createChoice(KIND_NORMAL, FormApp.PageNavigationType.SUBMIT),
    kind.createChoice(KIND_EXTRA, sec6),
  ]);
  group.setChoices([
    group.createChoice(GROUP_STRONG, sec7),
    group.createChoice(GROUP_WEAK, FormApp.PageNavigationType.SUBMIT),
  ]);
  sec7.setGoToPage(FormApp.PageNavigationType.SUBMIT);

  // ---- 事前入力リンク ---------------------------------------------------------
  const url = form.createResponse()
    .withItemResponse(code.createResponse(CODE_MARK))
    .withItemResponse(facility.createResponse(FACILITY_MARK))
    .toPrefilledUrl()
    .replace(CODE_MARK, '{code}')
    .replace(FACILITY_MARK, '{facility}');
  Logger.log('回答用リンク: ' + form.getPublishedUrl());
  Logger.log('事前入力リンク（SURVEY_URL_TEMPLATE に設定）: ' + url);
  Logger.log('編集用リンク: ' + form.getEditUrl());
}

/**
 * 月例アンケートの回答を全部消す（実験開始前に、テストの回答を消すため）。
 * 関数 deleteAllSurveyResponses を選んで実行する。元に戻せない。
 * フォームに回答の送信先スプレッドシートがつながっていれば、そのシートの回答行（見出し以外）も消す。
 * 質問は消さないので、buildMonthlySurvey で作り直す必要はない。
 */
function deleteAllSurveyResponses() {
  const form = FormApp.openById(FORM_ID);
  const n = form.getResponses().length;
  form.deleteAllResponses();
  Logger.log('フォームの回答を ' + n + ' 件削除しました。');

  let destId = null;
  try { destId = form.getDestinationId(); } catch (e) { /* 送信先なし */ }
  if (!destId) {
    Logger.log('回答の送信先スプレッドシートはありません。');
    return;
  }
  const ss = SpreadsheetApp.openById(destId);
  ss.getSheets().forEach(function (sheet) {
    const url = sheet.getFormUrl && sheet.getFormUrl();
    if (!url || url.indexOf(form.getId()) < 0 && url !== form.getPublishedUrl()) return;
    const rows = sheet.getLastRow() - 1;
    if (rows > 0) {
      sheet.insertRowAfter(sheet.getLastRow());  // 見出し以外の行をすべて消すとエラーになるため、空行を1つ残す
      sheet.deleteRows(2, rows);
    }
    Logger.log('送信先「' + ss.getName() + '」の「' + sheet.getName() + '」から ' + Math.max(rows, 0) + ' 行削除しました。');
  });
}
