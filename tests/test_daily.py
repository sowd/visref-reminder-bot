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
    monkeypatch.setattr(daily.slack_io, "channel_members", lambda t, c: [])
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


# --- 月例アンケート -------------------------------------------------------------

def test_survey_schedule_k_months_after_start_or_previous_workday():
    start = D(2026, 12, 9)
    hits = [(d, n) for d in (start + dt.timedelta(days=i) for i in range(0, 400)) if (n := phases.survey_number(start, d))]
    assert [n for _, n in hits] == list(range(1, 13))
    assert hits[0][0] == D(2027, 1, 8)      # 1/9 is Saturday → Friday 1/8
    assert hits[1][0] == D(2027, 2, 9)      # Tuesday
    assert hits[-1][0] == D(2027, 12, 9)    # 12th = the day the experiment ends
    assert all(daily.cal.is_workday(d) for d, _ in hits)
    assert [n for _, n in hits if phases.survey_has_extra(n)] == [3, 6, 9, 12]


def test_survey_day_skips_holidays_and_month_end():
    assert phases.survey_day(D(2027, 3, 31), 1) == D(2027, 4, 30)   # 3/31 + 1 month = 4/30 (Fri)
    assert phases.survey_day(D(2027, 3, 29), 1) == D(2027, 4, 28)   # 4/29 昭和の日 → 4/28
    assert phases.survey_number(D(2027, 3, 29), D(2027, 4, 29)) == 0


class SurveyStore(FakeStore):
    def __init__(self):
        super().__init__()
        self.consents = {"U1": {"status": "consented"}, "U2": {"status": "pending"}, "U3": {"status": "consented"}}

    def consent_status(self, t, u):
        return self.consents.get(u, {}).get("status")

    def survey_month(self, t, u):
        return self.consents.get(u, {}).get("survey_month")

    def mark_survey(self, t, u, m):
        self.consents.setdefault(u, {})["survey_month"] = m


@pytest.fixture
def survey_env(monkeypatch, env):
    global gas_rows
    gas_rows = env[2]
    st = SurveyStore()
    dms = []
    monkeypatch.setattr(daily, "store", st)
    monkeypatch.setattr(daily.slack_io, "channel_members", lambda t, c: ["U1", "U2", "U3", "UBOT"])
    monkeypatch.setattr(daily.slack_io, "dm", lambda t, u, text, blocks=None: dms.append((u, text)))
    monkeypatch.setattr(daily.settings, "SURVEY_URL_TEMPLATE", "https://example.com/f?usp=pp_url&entry.1={code}&entry.2={facility}")
    return st, dms


def test_survey_dm_only_consented_once_per_month_even_in_month12(survey_env):
    st, dms = survey_env
    st.channels[("T", "C")] = _ch(mode="experiment", exp_start="2026-12-09")
    st.channels[("T", "C2")] = _ch(channel_id="C2", mode="experiment", exp_start="2026-12-09")
    # 2027-11-09: month-12 rest period, 11th survey (no extra questions)
    assert daily.run_channel("T", "C", D(2027, 11, 9)) == "none"
    assert sorted(u for u, _ in dms) == ["U1", "U3"]
    assert "11回目" in dms[0][1] and "追加の質問" not in dms[0][1]
    assert f"&amp;entry.1=&amp;entry.2={daily.ids.team('T')}|" in dms[0][1]
    daily.run_channel("T", "C2", D(2027, 11, 9))   # same people in another channel: no duplicate
    assert len(dms) == 2
    rows = [r for r in gas_rows if r.get("message") == "survey_dm"]
    assert [r["recipients"] for r in rows] == [2, 0] and rows[0]["survey_number"] == 11
    assert rows[0]["survey_extra"] is False and rows[0]["phase"] == "month12" and rows[0]["type"] == "bot_message"


def test_survey_extra_month_and_completion_same_day(survey_env):
    st, dms = survey_env
    st.channels[("T", "C")] = _ch(mode="experiment", exp_start="2026-12-09")
    # 2027-12-09: 12th survey (extra questions) and the completion notice on the same morning
    assert daily.run_channel("T", "C", D(2027, 12, 9)) == "completed_notice"
    assert len(dms) == 2 and "12回目" in dms[0][1] and "追加の質問がある月です" in dms[0][1] and "はい（追加の質問がある月）" in dms[0][1]


def test_survey_not_sent_when_research_ended(survey_env):
    st, dms = survey_env
    st.research = False
    st.channels[("T", "C")] = _ch(mode="experiment", exp_start="2026-12-09")
    daily.run_channel("T", "C", D(2027, 1, 8))
    assert dms == []


def test_consent_thanks_has_prefilled_link(monkeypatch):
    from app import messages
    monkeypatch.setattr(messages.settings, "SURVEY_URL_TEMPLATE", "https://example.com/f?usp=pp_url&entry.1={code}&entry.2={facility}")
    t = messages.consent_thanks("01234", "abc123def456")
    assert "<https://example.com/f?usp=pp_url&amp;entry.1=01234&amp;entry.2=abc123def456|" in t
