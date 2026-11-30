"""Incoming webhook handling: signature check, payload validation, idempotency, lead intake.

Request contract (POST /api/webhooks/leads/):
  X-Webhook-Timestamp: <unix seconds>
  X-Webhook-Signature: sha256=<hex HMAC-SHA256 of "<timestamp>.<raw body>" with WEBHOOK_SECRET>
  Idempotency-Key:     <unique id of this submission, max 255 chars>
  Body (JSON):         {"name": "...", "email": "...", "phone": "...", "company": "...",
                        "message": "...", "source": "website"}
"""

import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass, field

from django.conf import settings
from django.db import IntegrityError, transaction
from rest_framework import serializers

from leads.models import LeadSource
from leads.serializers import LeadInputMixin
from leads.services import ingest_lead

from .models import WebhookEvent

logger = logging.getLogger(__name__)

SIGNATURE_HEADER = "X-Webhook-Signature"
TIMESTAMP_HEADER = "X-Webhook-Timestamp"
IDEMPOTENCY_HEADER = "Idempotency-Key"


class WebhookLeadSerializer(LeadInputMixin, serializers.Serializer):
    name = serializers.CharField(max_length=200)
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    company = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    message = serializers.CharField(max_length=5000, required=False, allow_blank=True, default="")
    source = serializers.SlugField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        self.require_contact(attrs)
        return attrs


@dataclass
class WebhookResult:
    status: int
    body: dict
    headers: dict = field(default_factory=dict)


def sign(body: bytes, timestamp: str, secret: str | None = None) -> str:
    secret = secret if secret is not None else settings.WEBHOOK_SECRET
    message = timestamp.encode() + b"." + body
    return "sha256=" + hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify_signature(body: bytes, timestamp: str, signature: str) -> str | None:
    """Return an error message, or None when the request is authentic and fresh."""
    if not timestamp or not signature:
        return f"Missing {TIMESTAMP_HEADER} or {SIGNATURE_HEADER} header."
    try:
        ts = int(timestamp)
    except ValueError:
        return "Invalid timestamp."
    if abs(time.time() - ts) > settings.WEBHOOK_TOLERANCE_SECONDS:
        return "Timestamp is outside the allowed window (possible replay)."
    if not hmac.compare_digest(sign(body, timestamp), signature.strip()):
        return "Invalid signature."
    return None


def _reject(status, message, payload=None, remote_addr=None, provider="generic"):
    WebhookEvent.objects.create(
        provider=provider,
        payload=payload,
        status=WebhookEvent.Status.REJECTED,
        error=message if isinstance(message, str) else json.dumps(message),
        response_status=status,
        response_body={"detail": message},
        remote_addr=remote_addr,
    )
    return WebhookResult(status, {"detail": message})


def _parse(body):
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def handle_lead_webhook(body: bytes, headers, remote_addr=None, provider="generic") -> WebhookResult:
    payload = _parse(body)

    error = verify_signature(body, headers.get(TIMESTAMP_HEADER, ""), headers.get(SIGNATURE_HEADER, ""))
    if error:
        # The payload of an unauthenticated request is not stored.
        return _reject(401, error, None, remote_addr, provider)

    key = (headers.get(IDEMPOTENCY_HEADER) or "").strip()
    if not key or len(key) > 255:
        return _reject(400, f"{IDEMPOTENCY_HEADER} header is required (max 255 chars).", payload, remote_addr, provider)

    body_hash = hashlib.sha256(body).hexdigest()
    replay = _replay(key, body_hash)
    if replay:
        return replay

    if not isinstance(payload, dict):
        return _reject(400, "Body must be a JSON object.", None, remote_addr, provider)
    serializer = WebhookLeadSerializer(data=payload)
    if not serializer.is_valid():
        result = _reject(400, "Invalid payload.", payload, remote_addr, provider)
        result.body["errors"] = serializer.errors
        return result
    data = serializer.validated_data

    try:
        with transaction.atomic():
            # The unique key is claimed first: a parallel request with the same key fails here.
            event = WebhookEvent.objects.create(
                provider=provider,
                idempotency_key=key,
                body_sha256=body_hash,
                payload=payload,
                status=WebhookEvent.Status.PROCESSED,
                remote_addr=remote_addr,
            )
            source = (
                LeadSource.objects.filter(slug=data["source"]).first()
                if data["source"]
                else None
            ) or LeadSource.objects.filter(slug="webhook").first()
            intake = ingest_lead(
                {
                    "name": data["name"],
                    "email": data["email"],
                    "phone": data["phone"],
                    "company": data["company"],
                    "notes": data["message"],
                },
                source=source,
                channel="webhook",
            )
            status = 201 if intake.created else 200
            response = {
                "status": "created" if intake.created else "duplicate",
                "lead_id": intake.lead.pk,
                "event_id": event.pk,
            }
            event.lead = intake.lead
            event.is_duplicate_lead = not intake.created
            event.response_status = status
            event.response_body = response
            event.save()
    except IntegrityError:
        replay = _replay(key, body_hash)
        if replay:
            return replay
        raise
    except Exception as exc:
        logger.exception("Webhook processing failed")
        WebhookEvent.objects.create(
            provider=provider,
            body_sha256=body_hash,
            payload=payload,
            status=WebhookEvent.Status.FAILED,
            error=f"{type(exc).__name__}: {exc}",
            response_status=500,
            remote_addr=remote_addr,
        )
        # The key was not consumed (rolled back), so the sender can safely retry.
        return WebhookResult(500, {"detail": "Internal error, please retry."})
    return WebhookResult(status, response)


def _replay(key, body_hash):
    """Same key seen before: return the stored answer, or 422 if the body is different."""
    event = WebhookEvent.objects.filter(idempotency_key=key).first()
    if event is None:
        return None
    if event.body_sha256 != body_hash:
        return WebhookResult(
            422, {"detail": f"{IDEMPOTENCY_HEADER} was already used with a different payload."}
        )
    return WebhookResult(
        event.response_status, event.response_body, {"Idempotent-Replayed": "true"}
    )
