import json
import time
import uuid

import pytest
from rest_framework.test import APIClient

from automation.models import AutomationRule
from integrations.services import sign
from leads.models import LeadSource, PipelineStage
from users.models import User


@pytest.fixture(autouse=True)
def _fast_tests(settings):
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
    settings.WEBHOOK_SECRET = "test-secret"
    settings.TASK_RETRY_BASE_SECONDS = 0
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_CLASSES": [],
    }


@pytest.fixture(autouse=True)
def _eager_celery(settings):
    from config.celery import app

    app.conf.task_always_eager = True
    yield


@pytest.fixture
def admin_user(db):
    return User.objects.create_user(
        "admin@test.example.com", "pass12345!", role=User.Role.ADMIN, first_name="Ada"
    )


@pytest.fixture
def manager(db):
    return User.objects.create_user(
        "manager@test.example.com", "pass12345!", role=User.Role.MANAGER, first_name="Max"
    )


@pytest.fixture
def client_for():
    def make(user=None):
        client = APIClient()
        if user is not None:
            client.force_authenticate(user)
        return client

    return make


@pytest.fixture
def api(client_for, manager):
    return client_for(manager)


@pytest.fixture
def admin_api(client_for, admin_user):
    return client_for(admin_user)


@pytest.fixture
def stage(db):
    return lambda slug: PipelineStage.objects.get(slug=slug)


@pytest.fixture
def source(db):
    return lambda slug: LeadSource.objects.get(slug=slug)


@pytest.fixture
def notify_rule(db):
    return AutomationRule.objects.create(
        name="Notify sales about new leads",
        trigger=AutomationRule.Trigger.LEAD_CREATED,
        action=AutomationRule.Action.SEND_EMAIL,
        recipients="sales@test.example.com",
    )


@pytest.fixture
def webhook_post(client_for):
    """POST a correctly signed webhook. Override pieces to build bad requests."""

    def post(payload, key=None, timestamp=None, signature=None, secret=None, raw=None, url="/api/webhooks/leads/"):
        body = raw if raw is not None else json.dumps(payload).encode()
        ts = str(timestamp if timestamp is not None else int(time.time()))
        headers = {
            "HTTP_X_WEBHOOK_TIMESTAMP": ts,
            "HTTP_X_WEBHOOK_SIGNATURE": signature if signature is not None else sign(body, ts, secret),
        }
        if key is not False:
            headers["HTTP_IDEMPOTENCY_KEY"] = key or str(uuid.uuid4())
        return client_for().post(url, data=body, content_type="application/json", **headers)

    return post
