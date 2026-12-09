"""Cloud Tasks: named tasks (the name doubles as dedup) and OIDC verification
for requests from Cloud Tasks and Cloud Scheduler."""

import json
import logging
import re

import google.auth.transport.requests
from google.api_core.exceptions import AlreadyExists
from google.cloud import tasks_v2
from google.oauth2 import id_token

from app import settings

logger = logging.getLogger(__name__)

_client = None


def _tasks():
    global _client
    if _client is None:
        _client = tasks_v2.CloudTasksClient()
    return _client


def enqueue(payload, name):
    """Returns False when a task with this name already exists."""
    parent = _tasks().queue_path(settings.PROJECT_ID, settings.REGION, settings.QUEUE)
    safe = re.sub(r"[^A-Za-z0-9_-]", "-", name)[:450]
    task = tasks_v2.Task(
        name=f"{parent}/tasks/{safe}",
        dispatch_deadline={"seconds": 120},
        http_request=tasks_v2.HttpRequest(
            http_method=tasks_v2.HttpMethod.POST,
            url=f"{settings.SERVICE_URL}/tasks/process",
            headers={"Content-Type": "application/json"},
            body=json.dumps(payload).encode(),
            oidc_token=tasks_v2.OidcToken(
                service_account_email=settings.SA_EMAIL, audience=settings.SERVICE_URL
            ),
        ),
    )
    try:
        _tasks().create_task(request={"parent": parent, "task": task})
        return True
    except AlreadyExists:
        logger.info("task %s already exists — skipping", safe)
        return False


def verify_oidc(request):
    if settings.DISABLE_TASK_AUTH:
        return True
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return False
    try:
        claims = id_token.verify_oauth2_token(
            auth[len("Bearer ") :],
            google.auth.transport.requests.Request(),
            audience=settings.SERVICE_URL,
        )
    except Exception:
        logger.warning("OIDC verification failed", exc_info=True)
        return False
    return claims.get("email") == settings.SA_EMAIL and claims.get("email_verified") is True
