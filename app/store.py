"""Firestore persistence. Only counts, timestamps and pseudonymous hashes are
stored — never message text, file names or raw user IDs.

installations/{team_id}
    bot_token, bot_user_id, team_name, installed_at,
    research: {participating, consented_at, version, label}
withdrawn_workspaces/{team_hash}            (survives uninstall: no re-entry)
    withdrawn_at, data_choice
channels/{team_id}_{channel_id}
    team_id, channel_id, active, joined_date, mode, exp_start, label,
    last_video_date, last_reminder_date, last_daily_date, completed_notice_sent
channels/{id}/days/{YYYY-MM-DD}
    videos, prompted_videos, r_video_reactions, r_replies, bot_kind, bot_sent_at, expire_at
channels/{id}/videos/{message_ts}
    shared_date, shared_at, prompted, r_reactions, r_replies, r_repliers[], first_reply_at,
    followup_sent, expire_at
consents/{team_hash}_{user_hash}
    status (pending|consented|declined|withdrawn), version, updated_at,
    survey_month (YYYY-MM of the last 月例アンケート DM; the 被験者コード is never stored)
"""

import datetime as dt

from google.cloud import firestore

from app import calendar_jp as cal
from app import ids, settings

_db = None


def db():
    global _db
    if _db is None:
        _db = firestore.Client(project=settings.PROJECT_ID or None, database=settings.FIRESTORE_DATABASE)
    return _db


def _expire(day, days=None):
    return dt.datetime.combine(day, dt.time(), tzinfo=cal.JST) + dt.timedelta(days=days or settings.DAY_RETENTION_DAYS)


# --- installations / workspace consent ---------------------------------------

def get_installation(team_id):
    if not team_id:
        return None
    snap = db().collection("installations").document(team_id).get()
    return snap.to_dict() if snap.exists else None


def save_installation(data):
    db().collection("installations").document(data["team_id"]).set(data)


def delete_installation(team_id):
    db().collection("installations").document(team_id).delete()
    for snap in db().collection("channels").where("team_id", "==", team_id).stream():
        snap.reference.update({"active": False})


def is_withdrawn(team_id):
    return db().collection("withdrawn_workspaces").document(ids.team(team_id)).get().exists


def mark_withdrawn(team_id, data_choice):
    db().collection("withdrawn_workspaces").document(ids.team(team_id)).set(
        {"withdrawn_at": cal.now_jst().isoformat(timespec="seconds"), "data_choice": data_choice}
    )


def research_active(team_id):
    inst = get_installation(team_id) or {}
    return bool((inst.get("research") or {}).get("participating")) and not is_withdrawn(team_id)


# --- channels --------------------------------------------------------------

def _channel_ref(team_id, channel_id):
    return db().collection("channels").document(f"{team_id}_{channel_id}")


def get_channel(team_id, channel_id):
    snap = _channel_ref(team_id, channel_id).get()
    return snap.to_dict() if snap.exists else None


def register_channel(team_id, channel_id, experiment, label):
    """Creates (or re-activates) a channel. Returns (channel, created)."""
    ch = get_channel(team_id, channel_id)
    if ch and ch.get("active"):
        return ch, False
    today = cal.today_jst().isoformat()
    data = {
        "team_id": team_id,
        "channel_id": channel_id,
        "active": True,
        "joined_date": today,
        "mode": "experiment" if experiment else "default",
        "exp_start": today if experiment else None,
        "label": label,
        "last_video_date": None,
        "last_reminder_date": None,
        "last_daily_date": None,
        "completed_notice_sent": False,
    }
    _channel_ref(team_id, channel_id).set(data)
    return data, True


def update_channel(team_id, channel_id, **fields):
    _channel_ref(team_id, channel_id).set(fields, merge=True)


def deactivate_channel(team_id, channel_id):
    if get_channel(team_id, channel_id):
        update_channel(team_id, channel_id, active=False)


def active_channels(team_id=None):
    q = db().collection("channels").where("active", "==", True)
    if team_id:
        q = q.where("team_id", "==", team_id)
    return [s.to_dict() for s in q.stream()]


# --- daily counters --------------------------------------------------------

def _day_ref(team_id, channel_id, day):
    return _channel_ref(team_id, channel_id).collection("days").document(day.isoformat())


def get_day(team_id, channel_id, day):
    snap = _day_ref(team_id, channel_id, day).get()
    return snap.to_dict() if snap.exists else {}


def incr_day(team_id, channel_id, day, **counters):
    data = {k: firestore.Increment(v) for k, v in counters.items()}
    data["expire_at"] = _expire(day)
    _day_ref(team_id, channel_id, day).set(data, merge=True)


def mark_bot_message(team_id, channel_id, day, kind, sent_at):
    _day_ref(team_id, channel_id, day).set(
        {"bot_kind": kind, "bot_sent_at": sent_at, "expire_at": _expire(day)}, merge=True
    )


def video_counts(team_id, channel_id, start, end_exclusive):
    """{date: videos} for start <= date < end_exclusive (missing days are 0)."""
    days, d = [], start
    while d < end_exclusive:
        days.append(d)
        d += dt.timedelta(days=1)
    out = {d: 0 for d in days}
    refs = [_day_ref(team_id, channel_id, d) for d in days]
    for snap in db().get_all(refs):
        if snap.exists:
            out[dt.date.fromisoformat(snap.id)] = (snap.to_dict() or {}).get("videos", 0)
    return out


# --- videos (per message) --------------------------------------------------

def _video_ref(team_id, channel_id, ts):
    return _channel_ref(team_id, channel_id).collection("videos").document(ts)


def add_video(team_id, channel_id, ts, day, shared_at, prompted):
    _video_ref(team_id, channel_id, ts).set(
        {
            "shared_date": day.isoformat(),
            "shared_at": shared_at,
            "prompted": prompted,
            "r_reactions": 0,
            "r_replies": 0,
            "r_repliers": [],
            "first_reply_at": None,
            "followup_sent": False,
            "expire_at": _expire(day, 60),
        }
    )
    incr_day(team_id, channel_id, day, videos=1, prompted_videos=1 if prompted else 0)
    update_channel(team_id, channel_id, last_video_date=day.isoformat())


def get_video(team_id, channel_id, ts):
    snap = _video_ref(team_id, channel_id, ts).get()
    return snap.to_dict() if snap.exists else None


def video_reaction(team_id, channel_id, ts, day):
    _video_ref(team_id, channel_id, ts).update({"r_reactions": firestore.Increment(1)})
    incr_day(team_id, channel_id, day, r_video_reactions=1)


def video_reply(team_id, channel_id, ts, day, user_hash, at):
    ref = _video_ref(team_id, channel_id, ts)
    v = ref.get().to_dict() or {}
    upd = {"r_replies": firestore.Increment(1), "r_repliers": firestore.ArrayUnion([user_hash])}
    if not v.get("first_reply_at"):
        upd["first_reply_at"] = at
    ref.update(upd)
    incr_day(team_id, channel_id, day, r_replies=1)


def videos_due_followup(team_id, channel_id, shared_date):
    col = _channel_ref(team_id, channel_id).collection("videos")
    q = col.where("shared_date", "==", shared_date.isoformat()).where("followup_sent", "==", False)
    return [(s.id, s.to_dict()) for s in q.stream()]


def mark_followup_sent(team_id, channel_id, ts):
    _video_ref(team_id, channel_id, ts).update({"followup_sent": True, "r_repliers": []})


# --- individual consent ----------------------------------------------------

def _consent_ref(team_id, user_id):
    return db().collection("consents").document(f"{ids.team(team_id)}_{ids.user(team_id, user_id)}")


def consent_status(team_id, user_id):
    snap = _consent_ref(team_id, user_id).get()
    return (snap.to_dict() or {}).get("status") if snap.exists else None


def survey_month(team_id, user_id):
    snap = _consent_ref(team_id, user_id).get()
    return (snap.to_dict() or {}).get("survey_month") if snap.exists else None


def mark_survey(team_id, user_id, month):
    _consent_ref(team_id, user_id).set({"survey_month": month}, merge=True)


def set_consent(team_id, user_id, status):
    _consent_ref(team_id, user_id).set(
        {"status": status, "version": settings.CONSENT_VERSION, "updated_at": cal.now_jst().isoformat(timespec="seconds")}
    )
