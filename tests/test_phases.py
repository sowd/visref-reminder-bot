import datetime as dt

from app import calendar_jp as cal
from app import phases

D = dt.date


def test_holidays_and_weekends():
    assert not cal.is_workday(D(2027, 1, 1))      # 元日
    assert not cal.is_workday(D(2027, 1, 11))     # 成人の日
    assert not cal.is_workday(D(2027, 1, 9))      # 土曜
    assert cal.is_workday(D(2027, 1, 12))
    assert cal.workdays_between(D(2027, 1, 8), D(2027, 1, 13)) == 1  # 12日のみ（9-11は休み）


def test_experiment_phases():
    s = D(2027, 4, 5)
    assert phases.experiment_phase(s, s) == "start"
    assert phases.experiment_phase(s, s + dt.timedelta(days=1)) == "week1"
    assert phases.experiment_phase(s, s + dt.timedelta(days=7)) == "week1"
    assert phases.experiment_phase(s, s + dt.timedelta(days=8)) == "weeks2_3"
    assert phases.experiment_phase(s, s + dt.timedelta(days=21)) == "weeks2_3"
    assert phases.experiment_phase(s, s + dt.timedelta(days=22)) == "to_month2"
    assert phases.experiment_phase(s, D(2027, 6, 4)) == "to_month2"
    assert phases.experiment_phase(s, D(2027, 6, 5)) == "months3_6"
    assert phases.experiment_phase(s, D(2027, 10, 5)) == "months7_11"
    assert phases.experiment_phase(s, D(2028, 3, 5)) == "month12"
    assert phases.experiment_phase(s, D(2028, 4, 5)) == "completed"


def test_default_plan_never_tapers():
    p = phases.plan_for("default", None, D(2030, 1, 7))
    assert (p.today1, p.reaction, p.reminder, p.summary) == ("daily", True, True, "weekly")


def test_today1_frequency():
    s = D(2027, 4, 5)  # Monday
    wk1 = phases.plan_for("experiment", s, D(2027, 4, 7))
    assert phases.today1_due(wk1, D(2027, 4, 7))
    twice = phases.plan_for("experiment", s, D(2027, 4, 19))
    days = [D(2027, 4, 19) + dt.timedelta(days=i) for i in range(7)]
    assert [d for d in days if phases.today1_due(twice, d)] == [D(2027, 4, 19), D(2027, 4, 22)]
    weekly = phases.plan_for("experiment", s, D(2027, 5, 10))
    days = [D(2027, 5, 10) + dt.timedelta(days=i) for i in range(7)]
    assert [d for d in days if phases.today1_due(weekly, d)] == [D(2027, 5, 10)]
    # holiday Monday → first workday of the week is Tuesday
    hol = phases.plan_for("experiment", D(2027, 6, 1), D(2027, 7, 19))
    assert hol.phase == "to_month2"
    assert not phases.today1_due(hol, D(2027, 7, 19))  # 海の日
    assert phases.today1_due(hol, D(2027, 7, 20))


def test_reminder_rules():
    p = phases.plan_for("default", None, D(2027, 4, 8))
    mon, thu = D(2027, 4, 5), D(2027, 4, 8)
    assert phases.reminder_due(p, thu, mon, mon, None)          # Tue, Wed empty
    assert not phases.reminder_due(p, D(2027, 4, 7), mon, mon, None)
    # already reminded Thu, no new video: wait until 3 workdays pass
    assert not phases.reminder_due(p, D(2027, 4, 12), mon, mon, thu)
    assert phases.reminder_due(p, D(2027, 4, 14), mon, mon, thu)
    # month 12: silent
    s = D(2026, 4, 6)
    m12 = phases.plan_for("experiment", s, D(2027, 3, 15))
    assert m12.phase == "month12" and not phases.reminder_due(m12, D(2027, 3, 15), None, s, None)


def test_summaries():
    s = D(2027, 4, 5)
    p = phases.plan_for("experiment", s, D(2027, 5, 10))
    assert phases.summary_due(p, D(2027, 5, 10)) == "weekly"
    m = phases.plan_for("experiment", s, D(2027, 7, 1))
    assert m.phase == "months3_6" and phases.summary_due(m, D(2027, 7, 1)) == "monthly"
