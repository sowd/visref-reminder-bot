"""Per-channel daily job (run once per channel per day, ~08:30 JST).

1. In experiment mode (and while the workspace takes part in the study),
   sends yesterday's counts and 7-day video follow-ups to the study sheet.
2. Decides at most one post for today: お休みのリマインド wins over
   今日の1本; weekly/monthly summaries are appended to that post or sent alone.
"""

import datetime as dt
import logging

from app import calendar_jp as cal
from app import gas, ids, messages, phases, settings, slack_io, store

logger = logging.getLogger(__name__)


def _streak(team_id, channel_id, today, max_weeks=60):
    """Consecutive completed weeks (ending last week) with >= 1 video."""
    ws = cal.week_start(today)
    start = ws - dt.timedelta(weeks=max_weeks)
    counts = store.video_counts(team_id, channel_id, start, ws)
    streak = 0
    w = ws - dt.timedelta(weeks=1)
    while w >= start:
        total = sum(counts.get(w + dt.timedelta(days=i), 0) for i in range(7))
        if total == 0:
            break
        streak += 1
        w -= dt.timedelta(weeks=1)
    return streak


def _weekly_text(team_id, channel_id, today):
    ws = cal.week_start(today)
    last = store.video_counts(team_id, channel_id, ws - dt.timedelta(weeks=1), ws)
    return messages.weekly(sum(last.values()), _streak(team_id, channel_id, today))


def _monthly_text(team_id, channel_id, today):
    first = today.replace(day=1)
    prev_first = (first - dt.timedelta(days=1)).replace(day=1)
    counts = store.video_counts(team_id, channel_id, prev_first, first)
    weeks = {}
    for d, n in counts.items():
        weeks.setdefault(cal.week_start(d), 0)
        weeks[cal.week_start(d)] += n
    return messages.monthly(sum(counts.values()), sum(1 for n in weeks.values() if n > 0))


def _minutes_between(a_iso, b_iso):
    try:
        return round((dt.datetime.fromisoformat(b_iso) - dt.datetime.fromisoformat(a_iso)).total_seconds() / 60)
    except (TypeError, ValueError):
        return ""


def _report(ch, today):
    """Research rows for experiment channels: yesterday's daily summary and
    per-video follow-ups (FOLLOWUP_DAYS after sharing)."""
    if ch.get("mode") != phases.EXPERIMENT or not store.research_active(ch["team_id"]):
        return
    start = phases.to_date(ch.get("exp_start"))
    rows = []
    y = today - dt.timedelta(days=1)
    if start and y >= start:
        day = store.get_day(ch["team_id"], ch["channel_id"], y)
        videos, prompted = day.get("videos", 0), day.get("prompted_videos", 0)
        rows.append(gas.channel_row(
            "daily_summary", ch, date=y.isoformat(), workday=cal.is_workday(y),
            phase=phases.experiment_phase(start, y), videos=videos, prompted_videos=prompted,
            unprompted_videos=videos - prompted, video_reactions=day.get("r_video_reactions", 0),
            replies=day.get("r_replies", 0), bot_kind=day.get("bot_kind", ""),
        ))
    due = today - dt.timedelta(days=settings.FOLLOWUP_DAYS)
    for ts, v in store.videos_due_followup(ch["team_id"], ch["channel_id"], due):
        rows.append(gas.channel_row(
            "video_followup", ch, video_hash=ids.message(ch["team_id"], ch["channel_id"], ts),
            shared_date=v.get("shared_date"), shared_time=(v.get("shared_at") or "")[11:19],
            prompted=v.get("prompted"), reactions=v.get("r_reactions", 0), replies=v.get("r_replies", 0),
            distinct_repliers=len(v.get("r_repliers") or []),
            first_reply_minutes=_minutes_between(v.get("shared_at"), v.get("first_reply_at")) if v.get("first_reply_at") else "",
            window_days=settings.FOLLOWUP_DAYS,
        ))
    if rows and gas.send(rows):
        for ts, _ in store.videos_due_followup(ch["team_id"], ch["channel_id"], due):
            store.mark_followup_sent(ch["team_id"], ch["channel_id"], ts)


def _survey(ch, today):
    """月例アンケートのお知らせ: consented members of an experiment channel get
    one DM per month (deduplicated across channels). Runs in every phase,
    including the month-12 rest period."""
    if ch.get("mode") != phases.EXPERIMENT or not store.research_active(ch["team_id"]):
        return 0
    n = phases.survey_number(phases.to_date(ch.get("exp_start")), today)
    if not n:
        return 0
    team, month, sent = ch["team_id"], today.strftime("%Y-%m"), 0
    text = messages.survey_reminder(n, phases.SURVEY_TOTAL, phases.survey_has_extra(n), ids.team(team))
    for uid in slack_io.channel_members(team, ch["channel_id"]):
        try:
            if store.consent_status(team, uid) != "consented" or store.survey_month(team, uid) == month:
                continue
            slack_io.dm(team, uid, text)
            store.mark_survey(team, uid, month)
            sent += 1
        except Exception:
            logger.warning("survey DM failed for a member", exc_info=True)
    # Research log (counts only): one row per channel on each survey day, in the bot_message sheet.
    gas.send([gas.channel_row("bot_message", ch, date=today.isoformat(),
                              sent_at=cal.now_jst().isoformat(timespec="seconds"),
                              phase=phases.experiment_phase(phases.to_date(ch.get("exp_start")), today),
                              message="survey_dm", survey_number=n, survey_extra=phases.survey_has_extra(n),
                              recipients=sent)])
    return sent


def run_channel(team_id, channel_id, today=None):
    today = today or cal.today_jst()
    ch = store.get_channel(team_id, channel_id)
    if not ch or not ch.get("active"):
        return "inactive"
    if ch.get("last_daily_date") == today.isoformat():
        return "already_done"

    _report(ch, today)
    _survey(ch, today)

    mode = ch.get("mode") or phases.DEFAULT
    start = phases.to_date(ch.get("exp_start"))
    plan = phases.plan_for(mode, start, today)

    if plan.phase == "completed" and not ch.get("completed_notice_sent") and cal.is_workday(today):
        slack_io.post_message(team_id, channel_id, messages.COMPLETED)
        store.update_channel(team_id, channel_id, completed_notice_sent=True, mode=phases.DEFAULT,
                             last_daily_date=today.isoformat())
        return "completed_notice"

    baseline = start if (mode == phases.EXPERIMENT and start) else phases.to_date(ch.get("joined_date"))
    last_video = phases.to_date(ch.get("last_video_date"))
    if last_video and baseline and last_video < baseline:
        last_video = None
    last_reminder = phases.to_date(ch.get("last_reminder_date"))

    parts, kind = [], None
    if phases.reminder_due(plan, today, last_video, baseline, last_reminder):
        parts.append(messages.REMINDER)
        kind = "reminder"
    elif phases.today1_due(plan, today):
        # Videos shared from the previous workday through yesterday (covers weekends/holidays).
        prev = sum(store.video_counts(team_id, channel_id, cal.previous_workday(today), today).values())
        parts.append(messages.today1(prev))
        kind = "today1"

    summary = phases.summary_due(plan, today)
    if summary == "weekly":
        parts.append(_weekly_text(team_id, channel_id, today))
        kind = kind or "weekly"
    elif summary == "monthly":
        parts.append(_monthly_text(team_id, channel_id, today))
        kind = kind or "monthly"

    updates = {"last_daily_date": today.isoformat()}
    if parts:
        slack_io.post_message(team_id, channel_id, "\n\n".join(parts))
        sent_at = cal.now_jst().isoformat(timespec="seconds")
        label = kind + ("+" + summary if summary and kind != summary else "")
        store.mark_bot_message(team_id, channel_id, today, label, sent_at)
        if kind == "reminder":
            updates["last_reminder_date"] = today.isoformat()
        if mode == phases.EXPERIMENT and store.research_active(team_id):
            gas.send([gas.channel_row("bot_message", ch, date=today.isoformat(), sent_at=sent_at, phase=plan.phase, message=label)])
    store.update_channel(team_id, channel_id, **updates)
    return kind or "none"
