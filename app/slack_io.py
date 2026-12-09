"""Slack I/O. Every call takes the workspace (team_id) so it uses that
workspace's bot token."""

import logging

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from slack_sdk.signature import SignatureVerifier

from app import settings, store

logger = logging.getLogger(__name__)

_verifier = None
_clients = {}


class NotInstalledError(RuntimeError):
    pass


def verify_signature(request):
    global _verifier
    if _verifier is None:
        _verifier = SignatureVerifier(signing_secret=settings.SLACK_SIGNING_SECRET)
    return _verifier.is_valid_request(request.get_data(), dict(request.headers))


def _inst(team_id):
    inst = store.get_installation(team_id)
    if not inst or not inst.get("bot_token"):
        raise NotInstalledError(f"no installation for {team_id}")
    return inst


def client(team_id):
    token = _inst(team_id)["bot_token"]
    cached = _clients.get(team_id)
    if cached is None or cached[0] != token:
        cached = (token, WebClient(token=token))
        _clients[team_id] = cached
    return cached[1]


def bot_user_id(team_id):
    inst = _inst(team_id)
    if inst.get("bot_user_id"):
        return inst["bot_user_id"]
    return client(team_id).auth_test()["user_id"]


def revoke_token(token):
    try:
        WebClient(token=token).auth_revoke()
    except SlackApiError as exc:
        logger.info("auth.revoke skipped: %s", exc.response.get("error"))


def is_workspace_admin(team_id, user_id):
    if not user_id:
        return False
    info = client(team_id).users_info(user=user_id)["user"]
    return bool(info.get("is_admin") or info.get("is_owner") or info.get("is_primary_owner"))


def channel_members(team_id, channel_id):
    out, cursor = [], None
    while True:
        resp = client(team_id).conversations_members(channel=channel_id, cursor=cursor, limit=200)
        out.extend(resp.get("members") or [])
        cursor = (resp.get("response_metadata") or {}).get("next_cursor")
        if not cursor:
            return out


def is_bot_or_deleted(team_id, user_id):
    info = client(team_id).users_info(user=user_id)["user"]
    return bool(info.get("is_bot") or info.get("deleted") or user_id == "USLACKBOT")


def dm(team_id, user_id, text, blocks=None):
    ch = client(team_id).conversations_open(users=user_id)["channel"]["id"]
    client(team_id).chat_postMessage(channel=ch, text=text, blocks=blocks)


def post_message(team_id, channel_id, text):
    client(team_id).chat_postMessage(channel=channel_id, text=text)


def add_reaction(team_id, channel_id, ts, name="eyes"):
    try:
        client(team_id).reactions_add(channel=channel_id, timestamp=ts, name=name)
    except SlackApiError as exc:
        logger.info("reactions.add skipped: %s", exc.response.get("error"))
