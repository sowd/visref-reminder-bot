"""visref-reminder-bot — Flask entrypoint (Cloud Run).

GET  /                  Redirects to /slack/install.
GET/POST /slack/install   Consent page (research participation for the
                          workspace) → Slack OAuth. Open to any workspace.
GET  /slack/oauth_redirect
POST /slack/events        message (video shares / thread replies — text is
                          never stored or read beyond structural fields),
                          reaction_added, member_joined_channel, channel_left,
                          group_left, member_left_channel, app_uninstalled,
                          tokens_revoked.
POST /slack/commands      /visref-reminder help|status|consent|withdraw|bye
POST /slack/interactions  Consent / withdrawal buttons in DMs.
POST /tasks/process       Cloud Tasks push target (OIDC).
POST /cron/daily          Cloud Scheduler (OIDC), 08:30 JST every day.
"""

import base64
import hashlib
import hmac
import html
import json
import logging
import time
from urllib.parse import urlencode

import requests
from flask import Flask, jsonify, redirect, request
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from app import calendar_jp as cal
from app import consent, daily, gas, ids, messages, phases, settings, slack_io, store, tasks

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

_CHANNEL_GONE = ("not_in_channel", "channel_not_found", "is_archived", "account_inactive")


@app.get("/")
def index():
    """The bare service URL opens the install (consent) page."""
    return redirect("/slack/install")


@app.get("/health")
def health():
    return "ok", 200


# --- Events ----------------------------------------------------------------

def _is_video_share(event):
    if event.get("subtype") != "file_share":
        return False
    return any((f.get("mimetype") or "").startswith("video/") for f in (event.get("files") or []))


@app.post("/slack/events")
def slack_events():
    if not slack_io.verify_signature(request):
        return "invalid signature", 401
    body = request.get_json(silent=True) or {}
    if body.get("type") == "url_verification":
        return jsonify({"challenge": body.get("challenge")})
    if request.headers.get("X-Slack-Retry-Num"):
        return "", 200, {"X-Slack-No-Retry": "1"}

    event = body.get("event") or {}
    etype = event.get("type")
    team_id = body.get("team_id")
    event_id = body.get("event_id") or ""

    if etype == "app_uninstalled" or (etype == "tokens_revoked" and (event.get("tokens") or {}).get("bot")):
        store.delete_installation(team_id)
        return "", 200
    if not store.get_installation(team_id):
        return "", 200

    try:
        bot_uid = slack_io.bot_user_id(team_id)
        if etype == "message":
            _on_message_event(team_id, event, event_id, bot_uid)
        elif etype == "reaction_added":
            _on_reaction(team_id, event, bot_uid)
        elif etype == "member_joined_channel":
            if event.get("user") == bot_uid:
                tasks.enqueue({"kind": "bot_joined", "team": team_id, "channel": event.get("channel")}, f"evt-{event_id}")
            else:
                ch = store.get_channel(team_id, event.get("channel"))
                if ch and ch.get("active") and ch.get("mode") == phases.EXPERIMENT:
                    tasks.enqueue({"kind": "consent_request", "team": team_id, "user": event.get("user")}, f"evt-{event_id}")
        elif etype in ("channel_left", "group_left"):
            store.deactivate_channel(team_id, event.get("channel"))
        elif etype == "member_left_channel" and event.get("user") == bot_uid:
            store.deactivate_channel(team_id, event.get("channel"))
    except slack_io.NotInstalledError:
        pass
    return "", 200


def _on_message_event(team_id, event, event_id, bot_uid):
    """Uses only structural fields (subtype, files[].mimetype, ts, thread_ts,
    user). event["text"] is never read, stored or logged."""
    channel_id = event.get("channel")
    ch = store.get_channel(team_id, channel_id)
    if not ch or not ch.get("active"):
        return
    if _is_video_share(event) and not event.get("thread_ts"):
        tasks.enqueue({"kind": "video", "team": team_id, "channel": channel_id, "ts": event.get("ts")}, f"evt-{event_id}")
        return
    thread_ts, ts, user = event.get("thread_ts"), event.get("ts"), event.get("user")
    if event.get("subtype") not in (None, "file_share", "thread_broadcast") or not thread_ts or thread_ts == ts:
        return
    if not user or user == bot_uid or event.get("bot_id"):
        return
    if ch.get("mode") != phases.EXPERIMENT or not consent.is_consented(team_id, user):
        return
    if store.get_video(team_id, channel_id, thread_ts):
        store.video_reply(team_id, channel_id, thread_ts, cal.today_jst(), ids.user(team_id, user),
                          cal.now_jst().isoformat(timespec="seconds"))


def _on_reaction(team_id, event, bot_uid):
    item = event.get("item") or {}
    user = event.get("user")
    if item.get("type") != "message" or user == bot_uid:
        return
    ch = store.get_channel(team_id, item.get("channel"))
    if not ch or not ch.get("active") or ch.get("mode") != phases.EXPERIMENT:
        return
    if not consent.is_consented(team_id, user):
        return
    if store.get_video(team_id, item["channel"], item.get("ts")):
        store.video_reaction(team_id, item["channel"], item["ts"], cal.today_jst())


# --- Slash command ---------------------------------------------------------

@app.post("/slack/commands")
def slack_commands():
    if not slack_io.verify_signature(request):
        return "invalid signature", 401
    f = request.form
    parts = (f.get("text") or "").split()
    sub = parts[0].lower() if parts else "help"
    base = {"team": f.get("team_id"), "channel": f.get("channel_id"), "user": f.get("user_id"),
            "response_url": f.get("response_url")}
    if sub == "status":
        return _ephemeral(_status_text(base["team"], base["channel"]))
    if sub == "consent":
        tasks.enqueue({**base, "kind": "consent_request", "force": True}, f"cmd-consent-{base['team']}-{base['user']}-{int(time.time())}")
        return _ephemeral("研究参加のお願いを、個別のメッセージでお送りします。")
    if sub == "withdraw":
        tasks.enqueue({**base, "kind": "withdraw_prompt"}, f"cmd-withdraw-{base['team']}-{base['user']}-{int(time.time())}")
        return _ephemeral("撤回の手続きを、個別のメッセージでお送りします。")
    if sub == "bye":
        choice = parts[1].lower() if len(parts) > 1 else ""
        if choice not in ("keep", "delete"):
            return _ephemeral(
                "使い方: `/visref-reminder bye keep` または `/visref-reminder bye delete`（管理者のみ）\n"
                "keep＝それまでのデータの研究利用を認める／delete＝破棄を希望する。終了後、研究への再参加はできません。"
            )
        tasks.enqueue({**base, "kind": "bye", "choice": choice}, f"cmd-bye-{base['team']}-{int(time.time())}")
        return _ephemeral(":hourglass_flowing_sand: 研究参加の終了を受け付けました…")
    return _ephemeral(messages.HELP)


def _ephemeral(text):
    return jsonify({"response_type": "ephemeral", "text": text})


def _status_text(team_id, channel_id):
    ch = store.get_channel(team_id, channel_id)
    research = "参加中" if store.research_active(team_id) else ("終了（再参加不可）" if store.is_withdrawn(team_id) else "参加していない")
    if research != "参加していない":
        research += f"（施設ID: `{ids.team(team_id)}`）"
    if not ch or not ch.get("active"):
        return f"このチャンネルには Bot が参加していません（`/invite {messages.BOT}`）。\nワークスペースの研究参加: {research}"
    if ch.get("mode") != phases.EXPERIMENT:
        return f"モード: *{phases.PHASE_LABELS['default']}*\nワークスペースの研究参加: {research}"
    start = phases.to_date(ch.get("exp_start"))
    today = cal.today_jst()
    return (f"モード: *実験モード*\n開始日: {start.isoformat()}（{(today - start).days}日目）\n"
            f"時期: *{phases.PHASE_LABELS[phases.experiment_phase(start, today)]}*\nチャンネルID: `{ids.channel(team_id, channel_id)}`\n"
            f"ワークスペースの研究参加: {research}")


def _respond(url, text):
    if url:
        try:
            requests.post(url, json={"response_type": "ephemeral", "text": text}, timeout=10)
        except Exception:
            logger.warning("response_url post failed", exc_info=True)


# --- Interactions (consent buttons) -----------------------------------------

@app.post("/slack/interactions")
def slack_interactions():
    if not slack_io.verify_signature(request):
        return "invalid signature", 401
    payload = json.loads(request.form.get("payload") or "{}")
    if payload.get("type") != "block_actions":
        return "", 200
    action = (payload.get("actions") or [{}])[0].get("action_id")
    team = (payload.get("team") or {}).get("id")
    user = (payload.get("user") or {}).get("id")
    if action in ("consent_yes", "consent_no", "withdraw_keep", "withdraw_delete") and team and user:
        tasks.enqueue({"kind": "consent_action", "team": team, "user": user, "action": action,
                       "response_url": payload.get("response_url")},
                      f"act-{team}-{user}-{action}-{payload.get('trigger_id', time.time())}")
    return "", 200


# --- Tasks -----------------------------------------------------------------

@app.post("/tasks/process")
def process_task():
    if not tasks.verify_oidc(request):
        return "unauthorized", 401
    p = request.get_json(force=True)
    kind = p.get("kind")
    try:
        if kind == "video":
            _on_video(p)
        elif kind == "bot_joined":
            _on_bot_joined(p)
        elif kind == "consent_request":
            consent.request(p["team"], p["user"], force=bool(p.get("force")))
        elif kind == "consent_action":
            label = ((store.get_installation(p["team"]) or {}).get("research") or {}).get("label")
            consent.on_action(p["team"], p["user"], p["action"], label)
            if p.get("response_url"):
                requests.post(p["response_url"], json={"replace_original": True, "text": "回答を受け付けました。"}, timeout=10)
        elif kind == "withdraw_prompt":
            if store.consent_status(p["team"], p["user"]) == "consented":
                slack_io.dm(p["team"], p["user"], "同意の撤回", blocks=messages.withdraw_blocks())
            else:
                slack_io.dm(p["team"], p["user"], "現在、研究への参加に同意している記録はありません。")
        elif kind == "bye":
            _bye(p)
        elif kind == "daily":
            logger.info("daily: %s", daily.run_channel(p["team"], p["channel"], phases.to_date(p.get("date"))))
        else:
            logger.warning("unknown task kind %s", kind)
    except slack_io.NotInstalledError:
        logger.info("workspace not installed — dropping task")
    except SlackApiError as exc:
        err = exc.response.get("error")
        if err in _CHANNEL_GONE and p.get("channel"):
            store.deactivate_channel(p["team"], p["channel"])
        else:
            raise
    return "", 200


def _on_bot_joined(p):
    team, channel = p["team"], p["channel"]
    research = (store.get_installation(team) or {}).get("research") or {}
    experiment = store.research_active(team)
    ch, created = store.register_channel(team, channel, experiment, research.get("label") if experiment else None)
    if not created:
        return
    if experiment:
        slack_io.post_message(team, channel, messages.EXPERIMENT_STARTED)
        gas.send([gas.channel_row("experiment_start", ch, date=ch["exp_start"])])
        consent.request_channel_members(team, channel)
    else:
        slack_io.post_message(team, channel, messages.WELCOME_DEFAULT)


def _on_video(p):
    team, channel, ts = p["team"], p["channel"], p["ts"]
    ch = store.get_channel(team, channel)
    if not ch or not ch.get("active") or store.get_video(team, channel, ts):
        return
    now = cal.now_jst()
    today = now.date()
    stamp = now.isoformat(timespec="seconds")
    sent_at = store.get_day(team, channel, today).get("bot_sent_at")
    prompted = bool(sent_at and sent_at <= stamp)
    store.add_video(team, channel, ts, today, stamp, prompted)
    plan = phases.plan_for(ch.get("mode"), phases.to_date(ch.get("exp_start")), today)
    if plan.reaction:
        slack_io.add_reaction(team, channel, ts, "eyes")
    if ch.get("mode") == phases.EXPERIMENT and store.research_active(team):
        gas.send([gas.channel_row("video_shared", ch, video_hash=ids.message(team, channel, ts), date=today.isoformat(),
                                  time=now.strftime("%H:%M:%S"), phase=plan.phase, prompted=prompted)])


def _bye(p):
    team = p["team"]
    try:
        admin = slack_io.is_workspace_admin(team, p.get("user"))
    except SlackApiError:
        admin = False
    if not admin:
        _respond(p.get("response_url"), ":no_entry: この操作はワークスペースの管理者のみ実行できます。")
        return
    if store.is_withdrawn(team):
        _respond(p.get("response_url"), "このワークスペースは、すでに研究参加を終了しています。")
        return
    label = ((store.get_installation(team) or {}).get("research") or {}).get("label")
    gas.send([gas.row("workspace_withdrawn", team, label=label, date=cal.today_jst().isoformat(), data_choice=p["choice"])])
    store.mark_withdrawn(team, p["choice"])
    for ch in store.active_channels(team):
        if ch.get("mode") == phases.EXPERIMENT:
            store.update_channel(team, ch["channel_id"], mode=phases.DEFAULT, last_reminder_date=None)
            try:
                slack_io.post_message(team, ch["channel_id"], messages.BYE_DONE)
            except SlackApiError:
                logger.info("could not post bye notice")
    _respond(p.get("response_url"), messages.BYE_DONE)


# --- Cron ------------------------------------------------------------------

@app.post("/cron/daily")
def cron_daily():
    if not tasks.verify_oidc(request):
        return "unauthorized", 401
    today = cal.today_jst().isoformat()
    n = 0
    for ch in store.active_channels():
        if tasks.enqueue({"kind": "daily", "team": ch["team_id"], "channel": ch["channel_id"], "date": today},
                         f"daily-{ch['team_id']}-{ch['channel_id']}-{today}"):
            n += 1
    return jsonify({"enqueued": n})


# --- Install: consent page → OAuth -------------------------------------------

_STATE_MAX_AGE = 1800


def _sign(data):
    return hmac.new(settings.SLACK_CLIENT_SECRET.encode(), data.encode(), hashlib.sha256).hexdigest()


def _make_state(research):
    data = base64.urlsafe_b64encode(json.dumps({"t": int(time.time()), "r": research}).encode()).decode()
    return f"{data}.{_sign(data)}"


def _read_state(state):
    data, _, sig = (state or "").partition(".")
    if not data or not hmac.compare_digest(sig, _sign(data)):
        return None
    try:
        obj = json.loads(base64.urlsafe_b64decode(data.encode()))
    except Exception:
        return None
    return obj if 0 <= time.time() - obj.get("t", 0) <= _STATE_MAX_AGE else None


_CSS = ("body{font-family:sans-serif;max-width:640px;margin:40px auto;padding:0 16px;line-height:1.8;color:#222}"
        "h1{font-size:1.3em}.box{border:1px solid #ccc;border-radius:8px;padding:12px 16px;margin:16px 0}"
        "button{font-size:1em;padding:8px 20px;margin-top:12px}code{background:#f2f2f2;padding:2px 6px;border-radius:4px}")


def _page(title, inner, status=200):
    body = (f"<!doctype html><html lang='ja'><head><meta charset='utf-8'><meta name='viewport' "
            f"content='width=device-width,initial-scale=1'><title>{html.escape(title)}</title><style>{_CSS}</style>"
            f"</head><body><h1>{html.escape(title)}</h1>{inner}</body></html>")
    return body, status, {"Content-Type": "text/html; charset=utf-8"}


@app.get("/slack/install")
def install_page():
    if not settings.SLACK_CLIENT_ID or not settings.SLACK_CLIENT_SECRET:
        return _page("設定エラー", "<p>OAuthが設定されていません。</p>", 500)
    doc = (f"<a href='{html.escape(settings.CONSENT_DOC_URL)}' target='_blank'>説明書（全文）</a>"
           if settings.CONSENT_DOC_URL else "説明書（全文）")
    inner = f"""
<p>visref-reminder-bot は、Slack のチャンネルで動画による振り返りを続けられるよう、勤務日の朝に声をかける Bot です。
投稿の文章や動画の中身は保存・解析しません（件数と時刻だけを数えます）。</p>
<form method='post'>
<div class='box'>
<p><b>研究への参加（施設として）</b><br>
この Bot は「{html.escape(settings.STUDY_NAME)}」の一部として使われています。
研究に参加すると、Bot の声かけが時期とともに少しずつ減っていき、動画の共有件数や、同意したメンバーの返信・リアクションの件数を、
施設を特定できない形（ID をハッシュ化）で研究に使います。メンバー一人ひとりには、別途 Bot から同意のお願いをお送りします。
参加は任意で、いつでも <code>/visref-reminder bye</code> で終了できます（終了後の再参加はできません）。{doc}をお読みください。
（説明書 {html.escape(settings.CONSENT_VERSION)}／問い合わせ先: {html.escape(settings.STUDY_CONTACT)}）</p>
<label><input type='radio' name='research' value='yes' required> 施設の責任者として、説明書の内容に同意し、研究に参加します</label><br>
<label><input type='radio' name='research' value='no'> 研究には参加せず、Bot だけを使います（botからの声かけを逓減させる実験を行いません）</label>
</div>
<button type='submit'>Slack に追加する</button>
</form>"""
    return _page("visref-reminder-bot をインストールする", inner)


@app.post("/slack/install")
def install_submit():
    research = request.form.get("research") == "yes"
    query = urlencode({"client_id": settings.SLACK_CLIENT_ID, "scope": ",".join(settings.SLACK_BOT_SCOPES),
                       "state": _make_state(research)})
    return redirect(f"https://slack.com/oauth/v2/authorize?{query}")


@app.get("/slack/oauth_redirect")
def slack_oauth_redirect():
    if request.args.get("error"):
        return _page("インストールを中止しました", "<p>インストールはキャンセルされました。</p>")
    st = _read_state(request.args.get("state"))
    if not st:
        return _page("インストールに失敗しました", "<p>リンクの有効期限が切れています。もう一度インストールページから開いてください。</p>", 400)
    try:
        resp = WebClient().oauth_v2_access(client_id=settings.SLACK_CLIENT_ID, client_secret=settings.SLACK_CLIENT_SECRET,
                                           code=request.args.get("code", ""))
    except SlackApiError as exc:
        logger.warning("oauth.v2.access failed: %s", exc.response.get("error"))
        return _page("インストールに失敗しました", "<p>時間をおいて、もう一度お試しください。</p>", 400)
    team = resp.get("team") or {}
    team_id = team.get("id")
    withdrawn = store.is_withdrawn(team_id)
    participating = bool(st.get("r")) and not withdrawn
    store.save_installation({
        "team_id": team_id, "team_name": team.get("name") or "", "bot_token": resp.get("access_token"),
        "bot_user_id": resp.get("bot_user_id"), "installed_at": int(time.time()),
        "research": {"participating": participating, "version": settings.CONSENT_VERSION,
                     "consented_at": cal.now_jst().isoformat(timespec="seconds") if participating else None,
                     "label": None},
    })
    if participating:
        gas.send([gas.row("workspace_consent", team_id, date=cal.today_jst().isoformat(),
                          version=settings.CONSENT_VERSION)])
    note = ("<p>このワークスペースは以前に研究参加を終了しているため、研究には参加せず通常モードで動きます。</p>" if withdrawn and st.get("r")
            else ("<p>研究に参加する設定でインストールしました。</p>"
                  f"<div class='box'><p>施設ID: <code>{ids.team(team_id)}</code><br>"
                  "研究のデータは、施設名ではなくこの ID で記録されます。研究担当から求められたら、この ID をお知らせください"
                  f"（あとから Slack で <code>/visref-reminder status</code> を実行しても確認できます）。</p></div>") if participating
            else "<p>研究には参加しない設定（通常モード）でインストールしました。</p>")
    return _page("インストールが完了しました",
                 f"<p>ワークスペース「{html.escape(team.get('name') or '')}」に visref-reminder-bot を追加しました。</p>{note}"
                 f"<p>使いたいチャンネルで <code>/invite {messages.BOT}</code> を実行してください。</p>")
