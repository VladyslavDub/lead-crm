import json
import random
import time
import uuid

from rest_framework import mixins, serializers, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import WebhookEvent
from .services import (
    IDEMPOTENCY_HEADER,
    SIGNATURE_HEADER,
    TIMESTAMP_HEADER,
    handle_lead_webhook,
    sign,
)


def client_ip(request):
    return request.META.get("REMOTE_ADDR") or None


class LeadWebhookView(APIView):
    """Public endpoint for external forms/services. Authenticated by HMAC signature, not by session."""

    permission_classes = [AllowAny]  # noqa: RUF012
    authentication_classes = []  # noqa: RUF012  (no session -> no CSRF check)
    throttle_classes = [ScopedRateThrottle]  # noqa: RUF012
    throttle_scope = "webhook"

    def post(self, request, provider="generic"):
        result = handle_lead_webhook(
            request.body, request.headers, remote_addr=client_ip(request), provider=provider[:50]
        )
        return Response(result.body, status=result.status, headers=result.headers)


class WebhookEventSerializer(serializers.ModelSerializer):
    lead_name = serializers.CharField(source="lead.name", read_only=True, default=None)

    class Meta:
        model = WebhookEvent
        fields = [
            "id",
            "provider",
            "idempotency_key",
            "status",
            "error",
            "response_status",
            "response_body",
            "payload",
            "lead",
            "lead_name",
            "is_duplicate_lead",
            "created_at",
        ]


class WebhookEventViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = WebhookEventSerializer
    queryset = WebhookEvent.objects.select_related("lead")
    filterset_fields = ["status", "provider", "is_duplicate_lead"]  # noqa: RUF012
    ordering = ["-created_at"]  # noqa: RUF012


FIRST_NAMES = ["Olivia", "Liam", "Emma", "Noah", "Ava", "Lucas", "Mia", "Ethan", "Sofia", "Leo"]
LAST_NAMES = ["Walker", "Bennett", "Hayes", "Carter", "Brooks", "Foster", "Reed", "Morgan", "Price"]
COMPANIES = ["Northwind Studio", "Bluepeak Labs", "Acme Dental", "Greenleaf Cafe", "Orbit Logistics"]


class SampleWebhookView(APIView):
    """Demo helper: the server signs a fake form submission and runs it through the real webhook code.

    mode=new       -> a new fake lead with a fresh Idempotency-Key
    mode=replay    -> the last sample sent again with the SAME key (idempotent replay, nothing created)
    mode=duplicate -> the last sample's email with a NEW key (deduplication: no second lead)
    """

    def post(self, request):
        mode = request.data.get("mode", "new")
        last = (
            WebhookEvent.objects.filter(provider="sample", idempotency_key__isnull=False)
            .order_by("-created_at")
            .first()
        )
        if mode in ("replay", "duplicate") and last is None:
            mode = "new"

        if mode == "replay":
            payload, key = last.payload, last.idempotency_key
        elif mode == "duplicate":
            payload = {**last.payload, "message": "Second request from the same person."}
            key = str(uuid.uuid4())
        else:
            first, last_name = random.choice(FIRST_NAMES), random.choice(LAST_NAMES)
            payload = {
                "name": f"{first} {last_name}",
                "email": f"{first}.{last_name}.{random.randint(100, 999)}@example.com".lower(),
                "phone": f"+1 555 01{random.randint(10, 99)} {random.randint(1000, 9999)}",
                "company": random.choice(COMPANIES),
                "message": "Hi! I'd like a quote for a new website.",
                "source": "website",
            }
            key = str(uuid.uuid4())

        # Stable key order: PostgreSQL jsonb does not keep it, and "replay" must send identical bytes.
        body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
        timestamp = str(int(time.time()))
        headers = {
            TIMESTAMP_HEADER: timestamp,
            SIGNATURE_HEADER: sign(body, timestamp),
            IDEMPOTENCY_HEADER: key,
        }
        result = handle_lead_webhook(body, headers, remote_addr=client_ip(request), provider="sample")
        return Response(
            {
                "mode": mode,
                "request": {"headers": {**headers, SIGNATURE_HEADER: headers[SIGNATURE_HEADER][:20] + "..."}, "body": payload},
                "response": {"status": result.status, "body": result.body, "headers": result.headers},
            }
        )
