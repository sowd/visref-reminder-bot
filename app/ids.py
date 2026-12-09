"""Pseudonymous IDs: HMAC-SHA256(HASH_SALT, kind:id), first 12 hex chars.
The same workspace/channel/user always maps to the same value; the raw Slack
IDs never leave the service."""

import hashlib
import hmac

from app import settings


def h(kind, raw):
    if not raw:
        return ""
    key = (settings.HASH_SALT or "dev-salt").encode()
    return hmac.new(key, f"{kind}:{raw}".encode(), hashlib.sha256).hexdigest()[:12]


def team(team_id):
    return h("team", team_id)


def channel(team_id, channel_id):
    return h("channel", f"{team_id}/{channel_id}")


def user(team_id, user_id):
    return h("user", f"{team_id}/{user_id}")


def message(team_id, channel_id, ts):
    return h("msg", f"{team_id}/{channel_id}/{ts}")
