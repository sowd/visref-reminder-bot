import datetime as dt

import pytest

from app import daily, phases

D = dt.date


class FakeStore:
    def __init__(self):
        self.channels, self.days = {}, {}

    def get_channel(self, t, c):
        return self.channels.get((t, c))

    def update_channel(self, t, c, **f):
        self.channels[(t, c)].update(f)

    def get_day(self, t, c, d):
        return dict(self.days.get((t, c, d), {}))

    def video_counts(self, t, c, start, end):
        out, d = {}, start
        while d < end:
            out[d] = self.days.get((t, c, d), {}).get("videos", 0)
            d += dt.timedelta(days=1)
        return out

    def mark_bot_message(self, t, c, d, kind, at):
        self.days.setdefault((t, c, d), {}).update(bot_kind=kind, bot_sent_at=at)

    research = True
    videos = {}

    def research_active(self, t):
        return self.research

    def videos_due_followup(self, t, c, day):
        return [(ts, v) for (tt, cc, ts), v in self.videos.items() if v["shared_date"] == day.isoformat() and not v.get("followup_sent")]

    def mark_followup_sent(self, t, c, ts):
        self.videos[(t, c, ts)]["followup_sent"] = True


@pytest.fixture
def env(monkeypatch):
    st = FakeStore()
    posts, gas_rows = [], []
    monkeypatch.setattr(daily, "store", st)
    monkeypatch.setattr(daily.slack_io, "post_message", lambda t, c, text: posts.append(text))
    monkeypatch.setattr(daily.gas, "send", lambda rows: gas_rows.extend(rows) or True)
    return st, posts, gas_rows


def _ch(**kw):
    base = dict(team_id="T", channel_id="C", active=True, joined_date="2027-04-01", mode="default",
                exp_start=None, label=None, last_video_date=None,
                last_reminder_date=None, last_daily_date=None, completed_notice_sent=False)
    base.update(kw)
    return base


def test_default_mode_today1_and_once_per_day(env):
    st, posts, _ = env
    st.channels[("T", "C")] = _ch(last_video_date="2027-04-06")
    st.days[("T", "C", D(2027, 4, 6))] = {"videos": 2}
    assert daily.run_channel("T", "C", D(2027, 4, 7)) == "today1"
    assert "2本" in posts[-1]
    assert daily.run_channel("T", "C", D(2027, 4, 7)) == "already_done"
    assert daily.run_channel("T", "C", D(2027, 4, 10)) == "none"  # Saturday


def test_reminder_wins_and_weekly_appended(env):
    st, posts, _ = env
    st.channels[("T", "C")] = _ch(last_video_date="2027-04-06")
    # Mon 2027-04-12: Wed 7, Thu 8, Fri 9 had no videos → reminder + weekly summary
    st.days[("T", "C", D(2027, 4, 6))] = {"videos": 1}
    assert daily.run_channel("T", "C", D(2027, 4, 12)) == "reminder"
    assert "お休み" in posts[-1] and "先週" in posts[-1]
    assert st.channels[("T", "C")]["last_reminder_date"] == "2027-04-12"


def test_experiment_logs_to_gas_and_tapers(env):
    st, posts, rows = env
    st.channels[("T", "C")] = _ch(mode="experiment", exp_start="2027-04-05", label="S01", last_video_date="2027-06-30")
    st.days[("T", "C", D(2027, 6, 30))] = {"videos": 3, "prompted_videos": 1, "r_video_reactions": 2, "r_replies": 4}
    st.videos[("T", "C", "111.1")] = {"shared_date": "2027-06-24", "shared_at": "2027-06-24T10:00:00+09:00", "prompted": False,
                                      "r_reactions": 2, "r_replies": 3, "r_repliers": ["a", "b"], "first_reply_at": "2027-06-24T13:30:00+09:00"}
    # 2027-07-01 = months3_6, first workday of month → monthly summary only
    assert daily.run_channel("T", "C", D(2027, 7, 1)) == "monthly"
    assert any(r["type"] == "daily_summary" and r["unprompted_videos"] == 2 and r["replies"] == 4 for r in rows)
    fu = [r for r in rows if r["type"] == "video_followup"][0]
    assert fu["distinct_repliers"] == 2 and fu["first_reply_minutes"] == 210 and "team_hash" in fu and "T" != fu["team_hash"]
    assert st.videos[("T", "C", "111.1")]["followup_sent"]
    assert any(r["type"] == "bot_message" and r["message"] == "monthly" for r in rows)
    # month 12: nothing is posted even after a long silence
    st.channels[("T", "C")].update(last_daily_date=None, last_video_date="2028-02-01")
    assert daily.run_channel("T", "C", D(2028, 3, 13)) == "none"


def test_completed_notice(env):
    st, posts, _ = env
    st.channels[("T", "C")] = _ch(mode="experiment", exp_start="2026-04-06")
    assert daily.run_channel("T", "C", D(2027, 4, 6)) == "completed_notice"
    assert st.channels[("T", "C")]["mode"] == "default"   # back to normal mode after 12 months


def test_withdrawn_workspace_sends_nothing(env):
    st, posts, rows = env
    st.research = False
    st.channels[("T", "C")] = _ch(mode="experiment", exp_start="2027-04-05", last_video_date="2027-04-08")
    daily.run_channel("T", "C", D(2027, 4, 9))
    assert rows == []
