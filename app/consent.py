"""Individual consent via DM (案A: only consented members' replies/reactions
are recorded for research; bot functions run for everyone)."""

import logging
import secrets

from app import gas, ids, messages, slack_io, store

logger = logging.getLogger(__name__)


def request(team_id, user_id, force=False):
    """DMs the consent request once per user (or again when force=True)."""
    if not store.research_active(team_id):
        return False
    status = store.consent_status(team_id, user_id)
    if status in ("consented",) or (status and not force):
        return False
    if slack_io.is_bot_or_deleted(team_id, user_id):
        return False
    store.set_consent(team_id, user_id, "pending")
    slack_io.dm(team_id, user_id, "研究参加へのお願い", blocks=messages.consent_request_blocks())
    return True


def request_channel_members(team_id, channel_id):
    n = 0
    for uid in slack_io.channel_members(team_id, channel_id):
        try:
            n += 1 if request(team_id, uid) else 0
        except Exception:
            logger.warning("consent DM failed for a member", exc_info=True)
    return n


def is_consented(team_id, user_id):
    return bool(user_id) and store.consent_status(team_id, user_id) == "consented"


def on_action(team_id, user_id, action_id, inst_label=None):
    if action_id == "consent_yes":
        if not store.research_active(team_id):
            slack_io.dm(team_id, user_id, "このワークスペースは現在、研究に参加していません。")
            return
        store.set_consent(team_id, user_id, "consented")
        code = f"{secrets.randbelow(100000):05d}"
        gas.send([gas.row("consent", team_id, label=inst_label, status="consented")])
        slack_io.dm(team_id, user_id, messages.consent_thanks(code, ids.team(team_id)))
    elif action_id == "consent_no":
        store.set_consent(team_id, user_id, "declined")
        gas.send([gas.row("consent", team_id, label=inst_label, status="declined")])
        slack_io.dm(team_id, user_id, messages.CONSENT_DECLINED)
    elif action_id in ("withdraw_keep", "withdraw_delete"):
        choice = "keep" if action_id == "withdraw_keep" else "delete"
        store.set_consent(team_id, user_id, "withdrawn")
        gas.send([gas.row("consent", team_id, label=inst_label, status="withdrawn", data_choice=choice)])
        slack_io.dm(team_id, user_id, messages.WITHDRAWN)
