import json

import pytest

from app import main


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main.slack_io, "verify_signature", lambda r: True)
    monkeypatch.setattr(main.tasks, "verify_oidc", lambda r: True)
    queued = []
    monkeypatch.setattr(main.tasks, "enqueue", lambda payload, name: queued.append((payload, name)) or True)
    main.app.testing = True
    return main.app.test_client(), queued


def _event(c, event):
    return c.post("/slack/events", json={"type": "event_callback", "team_id": "T", "event_id": "Ev1", "event": event})


@pytest.fixture
def installed(monkeypatch):
    monkeypatch.setattr(main.store, "get_installation", lambda t: {"team_id": t, "bot_token": "x", "bot_user_id": "UBOT"})
    monkeypatch.setattr(main.slack_io, "bot_user_id", lambda t: "UBOT")
    monkeypatch.setattr(main.store, "get_channel", lambda t, c: {"team_id": t, "channel_id": c, "active": True, "mode": "experiment", "exp_start": "2027-04-05"})


def test_bye_requires_choice(client):
    c, q = client
    r = c.post("/slack/commands", data={"command": "/visref-reminder", "text": "bye", "team_id": "T", "channel_id": "C"})
    assert "bye keep" in r.get_json()["text"] and not q
    c.post("/slack/commands", data={"command": "/visref-reminder", "text": "bye delete", "team_id": "T", "channel_id": "C", "user_id": "U1"})
    assert q[0][0]["kind"] == "bye" and q[0][0]["choice"] == "delete"


def test_video_share_enqueued_and_text_ignored(client, installed):
    c, q = client
    _event(c, {"type": "message", "subtype": "file_share", "channel": "C", "ts": "100.1", "user": "UVIS",
               "text": "secret text", "files": [{"mimetype": "video/mp4"}]})
    assert q[0][0] == {"kind": "video", "team": "T", "channel": "C", "ts": "100.1"}
    assert "secret" not in json.dumps(q)


def test_reply_counted_only_for_consented(client, installed, monkeypatch):
    c, _ = client
    replies = []
    monkeypatch.setattr(main.store, "get_video", lambda t, ch, ts: {"shared_date": "2027-04-06"})
    monkeypatch.setattr(main.store, "video_reply", lambda *a: replies.append(a))
    monkeypatch.setattr(main.consent, "is_consented", lambda t, u: u == "UOK")
    _event(c, {"type": "message", "channel": "C", "ts": "200.2", "thread_ts": "100.1", "user": "UNG", "text": "x"})
    _event(c, {"type": "message", "channel": "C", "ts": "200.3", "thread_ts": "100.1", "user": "UOK", "text": "x"})
    assert len(replies) == 1 and replies[0][2] == "100.1" and "UOK" not in replies[0][4]


def test_consent_buttons_enqueue(client):
    c, q = client
    payload = {"type": "block_actions", "team": {"id": "T"}, "user": {"id": "U1"}, "trigger_id": "tr",
               "actions": [{"action_id": "consent_yes"}], "response_url": "https://hooks.slack.com/x"}
    c.post("/slack/interactions", data={"payload": json.dumps(payload)})
    assert q[0][0]["kind"] == "consent_action" and q[0][0]["action"] == "consent_yes"


def test_install_state_roundtrip(monkeypatch):
    monkeypatch.setattr(main.settings, "SLACK_CLIENT_SECRET", "s")
    st = main._make_state(True)
    assert main._read_state(st)["r"] is True
    assert main._read_state(st[:-1] + ("0" if st[-1] != "0" else "1")) is None


def test_video_task_logs_hashed_row(client, monkeypatch):
    c, _ = client
    rows, reacted = [], []
    monkeypatch.setattr(main.store, "get_channel", lambda t, ch: {"team_id": t, "channel_id": ch, "active": True, "mode": "experiment", "exp_start": "2027-04-05", "label": "S01"})
    monkeypatch.setattr(main.store, "get_video", lambda *a: None)
    monkeypatch.setattr(main.store, "get_day", lambda *a: {})
    monkeypatch.setattr(main.store, "add_video", lambda *a: None)
    monkeypatch.setattr(main.store, "research_active", lambda t: True)
    monkeypatch.setattr(main.slack_io, "add_reaction", lambda *a: reacted.append(a))
    monkeypatch.setattr(main.gas, "send", lambda r: rows.extend(r) or True)
    c.post("/tasks/process", json={"kind": "video", "team": "T", "channel": "C", "ts": "100.1"})
    assert rows and rows[0]["type"] == "video_shared" and rows[0]["label"] == "S01"
    assert "T" not in rows[0].values() and "C" not in rows[0].values()


def test_install_page_has_no_code_input(monkeypatch):
    monkeypatch.setattr(main.settings, "SLACK_CLIENT_ID", "id")
    monkeypatch.setattr(main.settings, "SLACK_CLIENT_SECRET", "s")
    body = main.app.test_client().get("/slack/install").get_data(as_text=True)
    assert "name='research'" in body and "name='label'" not in body


def test_status_shows_hashed_ids(monkeypatch):
    monkeypatch.setattr(main.store, "get_channel", lambda t, ch: {"team_id": t, "channel_id": ch, "active": True,
                                                                  "mode": "experiment", "exp_start": "2027-04-05"})
    monkeypatch.setattr(main.store, "research_active", lambda t: True)
    text = main._status_text("T1", "C1")
    assert main.ids.team("T1") in text and main.ids.channel("T1", "C1") in text
    assert "T1" not in text.replace(main.ids.team("T1"), "")


def test_root_redirects_to_install(client):
    c, _ = client
    r = c.get("/")
    assert r.status_code == 302 and r.headers["Location"].endswith("/slack/install")
