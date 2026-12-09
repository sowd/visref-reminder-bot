"""Japanese business-day helpers. Holidays = Saturdays, Sundays and national
holidays (国民の祝日・振替休日・国民の休日, via jpholiday)."""

import datetime as dt
from zoneinfo import ZoneInfo

import jpholiday

JST = ZoneInfo("Asia/Tokyo")


def now_jst():
    return dt.datetime.now(JST)


def today_jst():
    return now_jst().date()


def is_workday(d):
    return d.weekday() < 5 and not jpholiday.is_holiday(d)


def workdays_between(a, b):
    """Number of workdays strictly between dates a and b (a < x < b)."""
    if b <= a:
        return 0
    n = 0
    d = a + dt.timedelta(days=1)
    while d < b:
        if is_workday(d):
            n += 1
        d += dt.timedelta(days=1)
    return n


def previous_workday(d):
    p = d - dt.timedelta(days=1)
    while not is_workday(p):
        p -= dt.timedelta(days=1)
    return p


def _first_workday_from(start, end_exclusive):
    d = start
    while d < end_exclusive:
        if is_workday(d):
            return d
        d += dt.timedelta(days=1)
    return None


def week_start(d):
    return d - dt.timedelta(days=d.weekday())


def is_first_workday_of_week(d):
    ws = week_start(d)
    return _first_workday_from(ws, ws + dt.timedelta(days=7)) == d


def is_first_workday_of_half_week(d):
    """Half-weeks are Mon–Wed and Thu–Sun; used for 'twice a week'."""
    ws = week_start(d)
    if d.weekday() < 3:
        return _first_workday_from(ws, ws + dt.timedelta(days=3)) == d
    return _first_workday_from(ws + dt.timedelta(days=3), ws + dt.timedelta(days=7)) == d


def is_first_workday_of_month(d):
    first = d.replace(day=1)
    nxt = (first + dt.timedelta(days=32)).replace(day=1)
    return _first_workday_from(first, nxt) == d


def is_last_workday_of_month(d):
    if not is_workday(d):
        return False
    n = d + dt.timedelta(days=1)
    while not is_workday(n):
        n += dt.timedelta(days=1)
    return n.month != d.month
