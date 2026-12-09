"""Sends research rows to the single Apps Script web app (settings.GAS_URL),
which appends them to the study spreadsheet (gas/Code.gs). Rows carry only
pseudonymous IDs."""

import logging

import requests

from app import calendar_jp as cal
from app import ids, settings

logger = logging.getLogger(__name__)


def send(rows, timeout=20):
    if not settings.GAS_URL or not rows:
        return False
    stamp = cal.now_jst().isoformat(timespec="seconds")
    body = {"source": "visref-reminder-bot", "rows": [{"recorded_at": stamp, **r} for r in rows]}
    try:
        resp = requests.post(settings.GAS_URL, json=body, timeout=timeout)
        resp.raise_for_status()
        return bool(resp.json().get("ok"))
    except Exception:
        logger.warning("GAS send failed", exc_info=True)
        return False


def row(row_type, team_id, channel_id=None, label=None, exp_start=None, **extra):
    return {
        "type": row_type,
        "team_hash": ids.team(team_id),
        "channel_hash": ids.channel(team_id, channel_id) if channel_id else "",
        "label": label or "",
        "exp_start": exp_start or "",
        **extra,
    }


def channel_row(row_type, ch, **extra):
    return row(row_type, ch["team_id"], ch["channel_id"], ch.get("label"), ch.get("exp_start"), **extra)
