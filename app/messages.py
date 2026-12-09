"""Texts and Block Kit payloads the bot posts. Kept short and non-evaluative."""

from app import settings

BOT = "@visref-reminder-bot"

HELP = (
    "*visref-reminder-bot の使い方*\n"
    f"• 使いたいチャンネルに招待すると動きます（`/invite {BOT}`）。\n"
    "• 動画が共有されると :eyes: を付けます。投稿の文章や動画の中身は保存・解析しません（件数と時刻だけを数えます）。\n"
    "• 勤務日（土日・国民の祝日以外）の朝に「今日の1本」、勤務日で2日続けて動画がないときはお休みのリマインドを送ります。\n\n"
    "*コマンド*\n"
    "• `/visref-reminder status` … このチャンネルのモードと時期を表示\n"
    "• `/visref-reminder consent` … 研究参加への同意のお願いをもう一度受け取る\n"
    "• `/visref-reminder withdraw` … 自分の同意を撤回する\n"
    "• `/visref-reminder bye keep|delete` … （管理者のみ）このワークスペースの研究参加を終了し、通常モードに戻す。"
    "keep＝それまでのデータの研究利用を認める、delete＝破棄を希望。終了後、研究への再参加はできません。"
)

WELCOME_DEFAULT = (
    ":wave: visref-reminder-bot がこのチャンネルに参加しました。\n"
    "動画が共有されたら :eyes: でお知らせし、勤務日の朝に振り返りのきっかけをお届けします。"
    "投稿の文章や動画の中身は保存・解析しません。使い方は `/visref-reminder help`。"
)

EXPERIMENT_STARTED = (
    ":wave: visref-reminder-bot がこのチャンネルに参加しました。\n"
    f":triangular_flag_on_post: このワークスペースは「{settings.STUDY_NAME}」に参加しているため、"
    "このチャンネルは研究用の設定（実験モード）で始まります。Bot からの声かけは、時期とともに少しずつ減っていきます。"
    "最後の4週間（12か月目）は、チャンネルへの声かけがすべて止まります"
    "（同意した方への月例アンケートのお知らせだけは、個別のメッセージで届きます）。\n"
    "このあと、メンバーの皆さんに個別のメッセージで研究参加への同意のお願いをお送りします。"
    "同意しなくても、Bot はこれまでどおり使えます。"
)


def today1(prev_videos):
    if prev_videos > 0:
        return (
            f":sunrise: おはようございます。前の勤務日から今朝までに共有された動画は *{prev_videos}本* でした。\n"
            "まだ見ていない動画があれば、午睡の時間などに1本見てみましょう。"
        )
    return (
        ":sunrise: おはようございます。今日も「あっ」と思ったらボタンを押してみましょう。\n"
        "午睡の時間などに、動画を1本見てみましょう。"
    )


def weekly(last_week_videos, streak):
    s = f":calendar: 先週は *{last_week_videos}本* の動画が共有されました。"
    if streak > 0:
        s += f"振り返れた週が *{streak}週* 続いています。"
    return s


def monthly(last_month_videos, weeks_with_videos):
    return f":calendar: 先月は *{last_month_videos}本* の動画が共有され、振り返れた週は *{weeks_with_videos}週* でした。"


REMINDER = ":seedling: ここ数日、動画の共有がお休みです。今日1本だけ見てみませんか？"

COMPLETED = (
    ":tada: 研究の実験期間（12か月）が終わりました。ご協力ありがとうございました。\n"
    "これからは通常モード（声かけを減らさない）で Bot を使えます。"
)

BYE_DONE = (
    ":white_check_mark: このワークスペースの研究参加を終了しました。"
    "これからは通常モード（声かけを減らさない）で動きます。研究への再参加はできません。"
)


def _doc_link():
    return f" <{settings.CONSENT_DOC_URL}|説明書（全文）> " if settings.CONSENT_DOC_URL else "説明書（全文）"


def consent_request_blocks():
    text = (
        f"*研究参加へのお願い*\n"
        f"このチャンネルで使っている visref-reminder-bot は、「{settings.STUDY_NAME}」の一部として動いています。\n"
        "同意していただいた方については、動画への返信やリアクションの *件数と時刻だけ* を研究に使います。"
        "文章や動画の中身、お名前は使いません。月に1回、短いアンケート（15分以内）へのご協力もお願いします。\n"
        f"くわしくは{_doc_link()}をご覧ください。すぐに答える必要はありません。よく考えてから、下のボタンを押してください。\n"
        "• 参加は任意です。同意しなくても、Bot やチャンネルはこれまでどおり使えます。\n"
        "• 同意したかどうかは、施設や同僚には伝わりません。\n"
        "• いつでも `/visref-reminder withdraw` で撤回できます。\n"
        f"問い合わせ先: {settings.STUDY_CONTACT}（説明書 {settings.CONSENT_VERSION}）"
    )
    doc_button = ([{"type": "button", "action_id": "open_consent_doc", "url": settings.CONSENT_DOC_URL,
                    "text": {"type": "plain_text", "text": "説明書（全文）を開く"}}]
                  if settings.CONSENT_DOC_URL else [])
    return [
        {"type": "section", "text": {"type": "mrkdwn", "text": text}},
        {
            "type": "actions",
            "elements": doc_button + [
                {"type": "button", "action_id": "consent_yes", "style": "primary",
                 "text": {"type": "plain_text", "text": "説明を読み、研究への参加に同意します"}},
                {"type": "button", "action_id": "consent_no",
                 "text": {"type": "plain_text", "text": "同意しません"}},
            ],
        },
    ]


def _url(u):
    # Slack mrkdwn: & must be escaped inside <url|label>
    return u.replace("&", "&amp;")


def survey_url(code="", facility=""):
    """SURVEY_URL_TEMPLATE の {code}（被験者コード）と {facility}（施設ID）を埋める。"""
    if not settings.SURVEY_URL_TEMPLATE:
        return ""
    return settings.SURVEY_URL_TEMPLATE.replace("{code}", code).replace("{facility}", facility)


def survey_reminder(n, total, extra, facility=""):
    s = (
        f":memo: *月例アンケートのお願い（{n}回目／全{total}回）*\n"
        "今月もアンケートへのご協力をお願いします（5分ほど）。\n"
        "研究への参加に同意したときに、この Bot からお送りしたメッセージ（被験者コードが書かれたもの）の"
        "リンクから回答してください。被験者コードが入った状態で開きます。"
        "フォームの「今回のアンケート」では「毎月のアンケート」を選んでください。"
    )
    if extra:
        s += ("\n:bulb: *今月は、追加の質問がある月です*（10〜15分ほど）。"
              "フォームの「今月は、追加の質問がある月ですか」では「はい（追加の質問がある月）」を選んでください。")
    if settings.SURVEY_URL_TEMPLATE:
        s += (f"\nそのメッセージが見つからないときは、<{_url(survey_url(facility=facility))}|こちら> から開いて、"
              "控えておいた被験者コードを入力してください。")
    s += "\n同意を撤回したいときは `/visref-reminder withdraw` を実行してください。"
    return s


def consent_thanks(code, facility=""):
    s = (
        ":white_check_mark: 研究への参加に同意いただき、ありがとうございます。\n"
        f"あなたの被験者コードは *{code}* です。アンケートの回答や、同意の撤回のときに使うので、控えて保管してください"
        "（研究側はこのコードとあなたを結びつける記録を持ちません）。"
    )
    if settings.SURVEY_URL_TEMPLATE:
        s += (f"\n:memo: *月例アンケートの回答用リンク*: <{_url(survey_url(code, facility))}|アンケートを開く>"
              "（被験者コードと施設IDが入った状態で開きます）\n"
              "まず一度、このリンクから回答してください。フォームの「今回のアンケート」では"
              "「はじめて（研究に参加したとき）」を選びます（10〜15分ほど）。\n"
              "そのあとは毎月1回（研究開始からちょうど1か月ごと）、Bot からお知らせが届きます。そのときも、このメッセージのリンクから回答してください。"
              "このメッセージを「後で」に保存しておくと、見つけやすくなります。")
    s += "\n撤回したいときは `/visref-reminder withdraw` を実行してください。"
    return s


CONSENT_DECLINED = (
    "承知しました。研究には参加しない形で記録しました。Bot やチャンネルはこれまでどおり使えます。"
    "気が変わったときは `/visref-reminder consent` でもう一度お知らせを受け取れます。"
)


def withdraw_blocks():
    return [
        {"type": "section", "text": {"type": "mrkdwn", "text": (
            "*同意の撤回*\nこれまでに研究のために記録された、あなたの返信・リアクションの件数の扱いを選んでください。\n"
            "※ 件数は施設単位で集計されているため、すでに集計・公表したものからは取り除けない場合があります。"
        )}},
        {"type": "actions", "elements": [
            {"type": "button", "action_id": "withdraw_keep", "text": {"type": "plain_text", "text": "撤回する（これまでの記録の利用は認める）"}},
            {"type": "button", "action_id": "withdraw_delete", "style": "danger", "text": {"type": "plain_text", "text": "撤回する（これまでの記録の破棄を希望する）"}},
        ]},
    ]


WITHDRAWN = ":white_check_mark: 同意を撤回しました。これ以降、あなたの行動は研究に記録されません。Bot はこれまでどおり使えます。"
