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
 *  - 相互期待感の質問紙は、項目を入れる場所だけ作ってあります（項目は未定）。
 *  - 心理的安全性（Edmondson 1999）の日本語は本スクリプトでの仮訳です。
 *  - 習慣の自動性（SRHI-J）は倫理変更分 No.8 の承認後に使う項目です。
 *
 * 流れ（セクションと分岐）
 *   1 回答者（「今回のアンケート」で分岐）
 *     ├ はじめて → 5 基本プロファイル → 6 保育者特性 → 7 節目の質問 → 8 習慣 → 送信
 *     └ 毎月     → 2 この1か月の振り返り → 3 負担と役立ち感 → 4 ひとこと
 *                   （「追加の質問がある月か」で分岐）
 *                   ├ はい   → 7 節目の質問 → 8 習慣 → 送信
 *                   └ いいえ → 8 習慣 → 送信
 */

const FORM_ID = '1T7XtIuRVf1oCx_SMv4_oX-QIHuV-n1KoxMdwDFjFf-k';

// 事前入力する目印。ログの URL ではこれが {code}（被験者コード）と {facility}（施設ID）に置き換わる
const CODE_MARK = 'CODEMARK0';
const FACILITY_MARK = 'FACILITYMARK0';

const KIND_FIRST = 'はじめて（研究に参加したとき）';
const KIND_MONTHLY = '毎月のアンケート';
const EXTRA_NO = 'いいえ（いつもの質問だけ）';
const EXTRA_YES = 'はい（追加の質問がある月）';

// 保育士ストレス評定尺度（短縮版。給料・待遇の因子 V は除く）
const STRESS = [
  '気になる子どもに上手く対応できない',
  '子どもに必要な援助が分からない',
  '自分の知識が不足していること',
  '子どもの気持ちが分からない',
  '子どもの特徴がつかめない',
  '他の先生同士の人間関係',
  '自分と他の先生の関係',
  'まわりの先生の態度と行動',
  '先生同士が気持ちを一つにして向き合うことができない',
  '他の先生と意見が一致しないこと',
  '保育士と保護者の価値観が違うこと',
  '保護者の子どもに対する理解が異なる',
  '保護者に保育士の思いが伝わらないこと',
  '保護者が保育所に対して非協力的なこと',
  '自分のプライベートな時間の欠如',
  '休みが取りにくいこと',
  '保育所の方針と自分の考えの食い違い',
  '自分にとって受け入れられない保育所のルールがある',
];
const STRESS_SCALE = ['1 全く感じない', '2 あまり感じない', '3 少し感じる', '4 かなり感じる', '5 非常に感じる'];

// 心理的安全性（Edmondson 1999、7項目。* は逆転項目：1・3・5）。日本語は仮訳
const PSY_SAFETY = [
  'この職場では、失敗をすると、それを責められることが多い',          // *
  'この職場の人たちは、問題や言いにくいことを話題にできる',
  'この職場の人たちは、自分たちと違うことを理由に人を受け入れないことがある', // *
  'この職場では、思い切ったことをしても大丈夫だ',
  'この職場では、ほかの人に助けを求めにくい',                        // *
  'この職場には、わざと私の努力を台なしにするような行動をとる人はいない',
  'この職場の人たちと働くと、私ならではの力や持ち味が大切にされ、生かされる',
];

// 保育者特性インベントリー（14項目。2項目ずつ7特性。回答者には特性名を見せない）
const TRAIT = [
  'いつも相手のことを思って行動する',                         // 愛他性
  'いつも相手が喜ぶことを心がけている',                       // 愛他性
  '人のことで、喜んだり悲しんだりすることがよくある',         // 共感性
  '人の気持ちになって喜んだり悲しんだりすることがたびたびある', // 共感性
  '物事をより深く理解しようとする',                           // 論理的思考性
  'わからないことは、解るまで努力する',                       // 論理的思考性
  '人の気持ちがよくわかる',                                   // 気働き
  '人の何気ない言葉からも、その人の気持ちを察することができる', // 気働き
  '人と気軽に接することができる',                             // 社交性
  '誰にでも気軽に対応できる',                                 // 社交性
  '何事にも積極的に動くほうである',                           // 行動力
  'いざという時に、すぐ行動できる',                           // 行動力
  '子どものことに労力を惜しまない',                           // 養育性
  '子どものためなら、つらいことでも逃げないで努力する',       // 養育性
];
const FIVE = ['1 全く当てはまらない', '2 あまり当てはまらない', '3 どちらともいえない', '4 やや当てはまる', '5 非常に当てはまる'];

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
      'このアンケートは「乳幼児教育現場の動画省察習慣化に関する長期実証研究」のアンケートです。' +
      '所要時間は、毎月のアンケートが5分ほど、はじめてのときと追加の質問がある月は10〜15分ほどです。\n' +
      'お名前やメールアドレスは聞きません。回答は被験者コードでつなぎ、研究以外には使いません。' +
      '答えたくない質問は飛ばしてかまいません。')
    .setCollectEmail(false)
    .setAllowResponseEdits(false)
    .setLimitOneResponsePerUser(false)
    .setProgressBar(true)
    .setConfirmationMessage('ご回答ありがとうございました。');

  // ==== 1. 回答者 ==============================================================
  const code = form.addTextItem()
    .setTitle('被験者コード')
    .setHelpText('研究への参加に同意したときに Bot から届いたメッセージに書かれている5桁の番号です。' +
      'そのメッセージのリンクから開くと、すでに入っています。研究スタッフが訪問している施設の方は、研究IDを入れてください。')
    .setRequired(true);
  code.setValidation(FormApp.createTextValidation()
    .setHelpText('半角の英数字で入れてください（例：01234）')
    .requireTextMatchesPattern('^[A-Za-z0-9-]{4,12}$').build());

  const facility = form.addTextItem()
    .setTitle('施設ID')
    .setHelpText('動画を共有している Slack のチャンネルで /visref-reminder status と入力すると表示される、英数字12文字の ID です。')
    .setValidation(FormApp.createTextValidation()
      .setHelpText('半角の英数字で入れてください')
      .requireTextMatchesPattern('^[A-Za-z0-9]{6,32}$').build());

  form.addCheckboxItem()
    .setTitle('いまのあなたの立場（あてはまるものすべて）')
    .setChoiceValues(['クラス担任', 'フリー・補助', '返信役', '主任・園長などの管理職'])
    .showOtherOption(true);

  const kind = form.addMultipleChoiceItem()
    .setTitle('今回のアンケート')
    .setHelpText('研究に参加して最初に答えるときは「はじめて」を選んでください。2回目からは「毎月のアンケート」です。')
    .setRequired(true);

  // ==== 2. この1か月の振り返り（毎月） ==========================================
  const secBehavior = form.addPageBreakItem().setTitle('この1か月の振り返り')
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

  // ==== 3. 負担と役立ち感（毎月） ===============================================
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

  // ==== 4. ひとこと（毎月）＋ 追加の月かどうか ====================================
  form.addPageBreakItem().setTitle('ひとこと（任意）');
  form.addParagraphTextItem()
    .setTitle('この1か月で、動画を見て気づいたことや、よかった場面があれば教えてください')
    .setHelpText('子どもや同僚の名前は書かないでください。');
  form.addParagraphTextItem()
    .setTitle('困ったこと、やめたくなったこと、研究チームへの要望があれば教えてください');
  const extra = form.addMultipleChoiceItem()
    .setTitle('今月は、追加の質問がある月ですか')
    .setHelpText('Bot のお知らせに「追加の質問がある月です」と書かれていたら「はい」を選んでください。わからなければ「いいえ」で構いません。')
    .setRequired(true);

  // ==== 5. 基本プロファイル（はじめてのみ） ======================================
  const secProfile = form.addPageBreakItem().setTitle('あなたについて（はじめてのときだけ）')
    .setHelpText('研究の結果を、経験年数などで分けて見るためにお聞きします。答えたくない質問は飛ばしてかまいません。');
  const years = (title, help) => form.addTextItem().setTitle(title).setHelpText(help)
    .setValidation(FormApp.createTextValidation().setHelpText('0〜60 の数字で入れてください')
      .requireNumberBetween(0, 60).build());
  years('あなたの保育・育児の経験は、合わせて何年ですか', '数字で入れてください（1年未満は 0）。');
  form.addMultipleChoiceItem().setTitle('年齢')
    .setChoiceValues(['10代', '20代', '30代', '40代', '50代', '60代以上']);
  form.addMultipleChoiceItem().setTitle('性別')
    .setChoiceValues(['男性', '女性', 'その他']);
  form.addMultipleChoiceItem().setTitle('最後に卒業した学校')
    .setChoiceValues(['短期大学', '専門学校', '4年制大学以上'])
    .showOtherOption(true);
  years('幼児教育施設（保育所・幼稚園・こども園など）での保育の経験は、何年ですか', '数字で入れてください（1年未満は 0）。');
  years('いまの園に勤めはじめてから、何年ですか', '数字で入れてください（1年未満は 0）。');

  // ==== 6. 保育者特性（はじめてのみ） ============================================
  form.addPageBreakItem().setTitle('あなたの傾向（はじめてのときだけ）')
    .setHelpText('ふだんのあなたに、それぞれどのくらい当てはまるかを選んでください。正解や望ましい答えはありません。');
  form.addGridItem()
    .setTitle('ふだんのあなたは…')
    .setRows(TRAIT)
    .setColumns(FIVE);

  // ==== 7. 節目の質問（はじめて＋追加の月） ======================================
  const secStress = form.addPageBreakItem().setTitle('職場とストレスについて')
    .setHelpText('はじめてのときと、追加の質問がある月にお聞きしています。');
  form.addGridItem()
    .setTitle('この1か月に、次のことでどのくらいストレスを感じましたか')
    .setRows(STRESS)
    .setColumns(STRESS_SCALE);
  form.addGridItem()
    .setTitle('いまの職場（園）について、それぞれどのくらいあてはまりますか')
    .setRows(PSY_SAFETY)
    .setColumns(SEVEN);
  form.addSectionHeaderItem().setTitle('【項目を入れる】相互期待感の質問紙')
    .setHelpText('項目が決まったら、この下に追加してください。この説明は入力後に消してください。');
  form.addSectionHeaderItem().setTitle('つらさが続くときは')
    .setHelpText('このアンケートの回答は被験者コードでしか結びつかないため、研究チームから個別にご連絡することはできません。' +
      'ストレスやつらさが続くときは、園の相談窓口や、厚生労働省の「こころの耳」（https://kokoro.mhlw.go.jp/）などの相談先をご利用ください。');

  // ==== 8. 習慣（全員・最後） =====================================================
  const secHabit = form.addPageBreakItem().setTitle('動画での振り返りの習慣')
    .setHelpText('ここでの「動画での振り返り」は、VisRef の動画を見て自分の保育を振り返ることを指します。' +
      'まだ始めていない場合も、いまの感覚のまま答えてください。正解や望ましい答えはありません。');
  form.addGridItem()
    .setTitle('あなたにとって、動画での振り返りは…')
    .setRows(SRHI_J)
    .setColumns(SEVEN);

  // ==== 分岐 ======================================================================
  kind.setChoices([
    kind.createChoice(KIND_FIRST, secProfile),
    kind.createChoice(KIND_MONTHLY, secBehavior),
  ]);
  extra.setChoices([
    extra.createChoice(EXTRA_NO, secHabit),
    extra.createChoice(EXTRA_YES, secStress),   // 5・6 を飛ばして 7 へ
  ]);
  secHabit.setGoToPage(FormApp.PageNavigationType.SUBMIT);

  // ==== 事前入力リンク ==============================================================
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
 * 確認用：フォームに実際に保存されている質問の名前と種類を、実行ログに一覧で出す。
 * フォームの画面の表示がおかしいときに、保存の中身を確かめるのに使う（フォームは変更しない）。
 */
function checkSurvey() {
  const form = FormApp.openById(FORM_ID);
  form.getItems().forEach((it, i) => {
    Logger.log(`${i + 1}. [${it.getType()}] ${it.getTitle() || '（名前なし）'}`);
  });
  Logger.log(`全 ${form.getItems().length} 項目、回答 ${form.getResponses().length} 件`);
}

/**
 * 月例アンケートの回答を全部消す（実験開始前に、テストの回答を消すため）。
 * 関数 deleteAllSurveyResponses を選んで実行する。元に戻せない。
 * フォームに回答の送信先スプレッドシートがつながっていれば、そのシートの回答行（見出し以外）も消す。
 * 質問は消さないので、buildMonthlySurvey で作り直す必要はない（作り直すと事前入力リンクの番号が変わる）。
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
