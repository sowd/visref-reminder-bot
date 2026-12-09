"""Which bot functions run on a given day.

default mode   — no tapering: every function runs every workday (for anyone who
                 installs the bot outside the study).
experiment mode — the VisRef長期実証 schedule, counted from the day
                 the bot joined the channel in a participating workspace (day 0):

  phase            period (from start date S)        今日の1本     反応  リマインド  まとめ
  start            day 0                              ―            ○     ○          ―
  week1            day 1–7                            毎勤務日      ○     ○          ―
  weeks2_3         day 8–21                           週2回         ○     ○          ―
  to_month2        day 22 – S+2ヶ月の前日              週1回         ○     ○          週
  months3_6        S+2ヶ月 – S+6ヶ月の前日              ―            ―     ○          月
  months7_11       S+6ヶ月 – S+11ヶ月の前日             ―            ―     ○          ―
  month12          S+11ヶ月 – S+12ヶ月の前日            ―            ―     ―          ―   (お休み期間)
  completed        S+12ヶ月 以降                       ―            ―     ―          ―

月例アンケートのお知らせ（同意者への DM）は上の表とは別で、S の翌日から S+12ヶ月までの
各月の最終勤務日に送る（全12回、12か月目のお休み期間も送る）。3・6・9・12回目は
「3か月ごとの追加の質問がある月」。
"""

import datetime as dt
from dataclasses import dataclass

from dateutil.relativedelta import relativedelta

from app import calendar_jp as cal

DEFAULT = "default"
EXPERIMENT = "experiment"

PHASE_LABELS = {
    "default": "通常モード（介入を減らさない）",
    "start": "導入日",
    "week1": "立ち上げ週（1週目）",
    "weeks2_3": "定着期①（2〜3週目）",
    "to_month2": "定着期②（4週目〜2ヶ月目末）",
    "months3_6": "移行期（3〜6ヶ月目）",
    "months7_11": "自走期（7〜11ヶ月目）",
    "month12": "お休み期間（12ヶ月目）",
    "completed": "実験期間終了",
}


@dataclass(frozen=True)
class Plan:
    phase: str
    today1: str  # "daily" | "twice_weekly" | "weekly" | "none"
    reaction: bool
    reminder: bool
    summary: str  # "weekly" | "monthly" | "none"


def experiment_phase(start, today):
    d = (today - start).days
    if d < 0:
        return "start"
    if d == 0:
        return "start"
    if d <= 7:
        return "week1"
    if d <= 21:
        return "weeks2_3"
    if today < start + relativedelta(months=2):
        return "to_month2"
    if today < start + relativedelta(months=6):
        return "months3_6"
    if today < start + relativedelta(months=11):
        return "months7_11"
    if today < start + relativedelta(months=12):
        return "month12"
    return "completed"


_EXPERIMENT_PLANS = {
    "start": Plan("start", "none", True, True, "none"),
    "week1": Plan("week1", "daily", True, True, "none"),
    "weeks2_3": Plan("weeks2_3", "twice_weekly", True, True, "none"),
    "to_month2": Plan("to_month2", "weekly", True, True, "weekly"),
    "months3_6": Plan("months3_6", "none", False, True, "monthly"),
    "months7_11": Plan("months7_11", "none", False, True, "none"),
    "month12": Plan("month12", "none", False, False, "none"),
    "completed": Plan("completed", "none", False, False, "none"),
}

_DEFAULT_PLAN = Plan("default", "daily", True, True, "weekly")


def plan_for(mode, start, today):
    if mode != EXPERIMENT or start is None:
        return _DEFAULT_PLAN
    return _EXPERIMENT_PLANS[experiment_phase(start, today)]


def today1_due(plan, today):
    if not cal.is_workday(today):
        return False
    if plan.today1 == "daily":
        return True
    if plan.today1 == "twice_weekly":
        return cal.is_first_workday_of_half_week(today)
    if plan.today1 == "weekly":
        return cal.is_first_workday_of_week(today)
    return False


def summary_due(plan, today):
    if not cal.is_workday(today):
        return None
    if plan.summary == "weekly" and cal.is_first_workday_of_week(today):
        return "weekly"
    if plan.summary == "monthly" and cal.is_first_workday_of_month(today):
        return "monthly"
    return None


def reminder_due(plan, today, last_video_date, baseline_date, last_reminder_date):
    """お休みのリマインド: 勤務日で2日続けて動画の共有がないとき。
    一度送ったら、次の投稿があるまで、または勤務日で3日たつまで再送しない。"""
    if not plan.reminder or not cal.is_workday(today):
        return False
    since = last_video_date or baseline_date
    if since is None or cal.workdays_between(since, today) < 2:
        return False
    if last_reminder_date and (last_video_date is None or last_reminder_date > last_video_date):
        return cal.workdays_between(last_reminder_date, today) >= 3
    return True


def to_date(s):
    return dt.date.fromisoformat(s) if s else None


SURVEY_TOTAL = 12


def survey_number(start, today):
    """月例アンケートの回数（1〜12）。今日がお知らせの日でなければ 0。"""
    if start is None or not cal.is_last_workday_of_month(today):
        return 0
    if not (start < today <= start + relativedelta(months=12)):
        return 0
    n = (today.year * 12 + today.month) - (start.year * 12 + start.month)
    last_of_start_month = start + relativedelta(day=31)
    while not cal.is_workday(last_of_start_month):
        last_of_start_month -= dt.timedelta(days=1)
    if last_of_start_month > start:
        n += 1
    return n if 1 <= n <= SURVEY_TOTAL else 0


def survey_has_extra(n):
    return n % 3 == 0
