from django.db import models

from leads.models import Lead


class WebhookEvent(models.Model):
    """Log of every incoming webhook call, kept for diagnostics and idempotency.

    Accepted calls store their Idempotency-Key (unique) and the response sent back,
    so a repeated call with the same key gets the same answer and creates nothing new.
    Rejected calls (bad signature, invalid payload) are logged without a key,
    so the sender can fix the request and retry with the same key.
    """

    class Status(models.TextChoices):
        PROCESSED = "processed", "Processed"
        REJECTED = "rejected", "Rejected"
        FAILED = "failed", "Failed"

    provider = models.CharField(max_length=50, default="generic")
    idempotency_key = models.CharField(max_length=255, unique=True, null=True, blank=True)
    body_sha256 = models.CharField(max_length=64, blank=True, default="")
    payload = models.JSONField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, db_index=True)
    error = models.TextField(blank=True, default="")
    response_status = models.PositiveSmallIntegerField(default=200)
    response_body = models.JSONField(default=dict, blank=True)
    lead = models.ForeignKey(
        Lead, on_delete=models.SET_NULL, null=True, blank=True, related_name="webhook_events"
    )
    is_duplicate_lead = models.BooleanField(default=False)
    remote_addr = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"Webhook #{self.pk} {self.status}"
