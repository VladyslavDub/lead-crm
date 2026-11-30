from django.contrib import admin

from .models import WebhookEvent


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = ["id", "provider", "status", "response_status", "lead", "is_duplicate_lead", "created_at"]
    list_filter = ["status", "provider"]
    search_fields = ["idempotency_key"]
