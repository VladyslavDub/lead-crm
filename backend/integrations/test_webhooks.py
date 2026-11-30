import json
import time

import pytest
from django.core import mail

from automation.models import TaskLog
from integrations.models import WebhookEvent
from leads.models import Activity, Lead

pytestmark = pytest.mark.django_db

PAYLOAD = {
    "name": "Jane Roe",
    "email": "Jane@Example.com",
    "phone": "+1 555 010 2030",
    "company": "Acme",
    "message": "Need a website",
    "source": "website",
}


# ---------- happy path: lead appears in the CRM, notification runs in the background ----------


def test_valid_webhook_creates_lead_and_sends_notification(
    webhook_post, notify_rule, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        response = webhook_post(PAYLOAD, key="form-123")

    assert response.status_code == 201
    assert response.data["status"] == "created"
    lead = Lead.objects.get(pk=response.data["lead_id"])
    assert (lead.email, lead.source.slug, lead.notes) == ("jane@example.com", "website", "Need a website")
    event = WebhookEvent.objects.get(idempotency_key="form-123")
    assert event.status == "processed" and event.lead == lead

    task = TaskLog.objects.get(kind=TaskLog.Kind.NOTIFY_EMAIL)
    assert task.status == TaskLog.Status.SUCCESS
    assert task.attempts == 1
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["sales@test.example.com"]
    assert "Jane Roe" in mail.outbox[0].subject
    assert lead.activities.filter(type=Activity.Type.NOTIFICATION).exists()


def test_unknown_source_falls_back_to_webhook_source(webhook_post):
    response = webhook_post({**PAYLOAD, "source": "tiktok"})
    assert Lead.objects.get(pk=response.data["lead_id"]).source.slug == "webhook"


# ---------- signature / secret ----------


def test_wrong_signature_is_rejected_and_nothing_is_created(webhook_post):
    response = webhook_post(PAYLOAD, signature="sha256=" + "0" * 64)

    assert response.status_code == 401
    assert Lead.objects.count() == 0
    event = WebhookEvent.objects.get()
    assert event.status == "rejected"
    assert event.payload is None  # unauthenticated payloads are not stored


def test_signature_made_with_another_secret_is_rejected(webhook_post):
    assert webhook_post(PAYLOAD, secret="not-the-secret").status_code == 401


def test_missing_signature_headers_are_rejected(client_for):
    response = client_for().post("/api/webhooks/leads/", PAYLOAD, format="json")
    assert response.status_code == 401


def test_old_timestamp_is_rejected_as_replay(webhook_post):
    response = webhook_post(PAYLOAD, timestamp=int(time.time()) - 3600)
    assert response.status_code == 401
    assert "window" in response.data["detail"]


def test_body_tampered_after_signing_is_rejected(webhook_post):
    from integrations.services import sign

    ts = str(int(time.time()))
    original = json.dumps(PAYLOAD).encode()
    tampered = json.dumps({**PAYLOAD, "email": "attacker@example.com"}).encode()
    response = webhook_post(None, raw=tampered, timestamp=ts, signature=sign(original, ts))
    assert response.status_code == 401


# ---------- payload validation ----------


def test_invalid_payload_returns_field_errors(webhook_post):
    response = webhook_post({"name": "", "email": "not-an-email"})

    assert response.status_code == 400
    assert set(response.data["errors"]) >= {"name", "email"}
    assert Lead.objects.count() == 0


def test_payload_without_contact_is_rejected(webhook_post):
    response = webhook_post({"name": "Anonymous"})
    assert response.status_code == 400


def test_non_json_body_is_rejected(webhook_post):
    assert webhook_post(None, raw=b"name=Jane").status_code == 400


def test_rejected_payload_does_not_consume_idempotency_key(webhook_post):
    assert webhook_post({"name": "Jane"}, key="k-1").status_code == 400
    assert webhook_post(PAYLOAD, key="k-1").status_code == 201


# ---------- idempotency ----------


def test_missing_idempotency_key_is_rejected(webhook_post):
    response = webhook_post(PAYLOAD, key=False)
    assert response.status_code == 400
    assert Lead.objects.count() == 0


def test_same_key_and_body_replays_stored_response(webhook_post, notify_rule, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        first = webhook_post(PAYLOAD, key="retry-me")
    with django_capture_on_commit_callbacks(execute=True):
        second = webhook_post(PAYLOAD, key="retry-me")

    assert second.status_code == first.status_code == 201
    assert second.data == first.data
    assert second["Idempotent-Replayed"] == "true"
    assert Lead.objects.count() == 1
    assert WebhookEvent.objects.filter(status="processed").count() == 1
    # The notification is not sent twice.
    assert TaskLog.objects.count() == 1
    assert len(mail.outbox) == 1
    # A replay is not even a "duplicate submission".
    assert not Activity.objects.filter(type=Activity.Type.DUPLICATE).exists()


def test_same_key_with_different_body_is_a_conflict(webhook_post):
    webhook_post(PAYLOAD, key="k-2")
    response = webhook_post({**PAYLOAD, "name": "Someone Else"}, key="k-2")

    assert response.status_code == 422
    assert Lead.objects.get().name == "Jane Roe"


# ---------- deduplication through the webhook ----------


def test_same_person_with_new_key_is_a_duplicate_not_a_new_lead(
    webhook_post, notify_rule, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        first = webhook_post(PAYLOAD, key="a")
    with django_capture_on_commit_callbacks(execute=True):
        second = webhook_post({**PAYLOAD, "email": "JANE@example.com", "message": "Any news?"}, key="b")

    assert second.status_code == 200
    assert second.data["status"] == "duplicate"
    assert second.data["lead_id"] == first.data["lead_id"]
    assert Lead.objects.count() == 1
    lead = Lead.objects.get()
    duplicate = lead.activities.get(type=Activity.Type.DUPLICATE)
    assert duplicate.meta["submitted"]["notes"] == "Any news?"
    # "New lead" notification only for the first submission.
    assert TaskLog.objects.filter(kind=TaskLog.Kind.NOTIFY_EMAIL).count() == 1
    assert WebhookEvent.objects.get(idempotency_key="b").is_duplicate_lead is True


# ---------- demo helper & event log ----------


def test_sample_webhook_modes(api):
    new = api.post("/api/webhooks/sample/", {"mode": "new"}, format="json").data
    assert new["response"]["status"] == 201

    replay = api.post("/api/webhooks/sample/", {"mode": "replay"}, format="json").data
    assert replay["response"]["status"] == 201
    assert replay["response"]["headers"] == {"Idempotent-Replayed": "true"}

    duplicate = api.post("/api/webhooks/sample/", {"mode": "duplicate"}, format="json").data
    assert duplicate["response"]["status"] == 200
    assert duplicate["response"]["body"]["status"] == "duplicate"
    assert Lead.objects.count() == 1


def test_event_log_requires_login(client_for, api, webhook_post):
    webhook_post(PAYLOAD)
    assert client_for().get("/api/webhooks/events/").status_code == 403
    assert api.get("/api/webhooks/events/").data["count"] == 1
