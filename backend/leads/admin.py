from django.contrib import admin

from .models import Activity, Lead, LeadImport, LeadSource, PipelineStage


@admin.register(PipelineStage)
class PipelineStageAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "order", "is_won", "is_lost"]
    list_editable = ["order"]


@admin.register(LeadSource)
class LeadSourceAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]


class ActivityInline(admin.TabularInline):
    model = Activity
    extra = 0
    readonly_fields = ["type", "message", "actor", "created_at"]
    fields = readonly_fields


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ["name", "email", "phone", "company", "stage", "source", "owner", "created_at"]
    list_filter = ["stage", "source", "owner"]
    search_fields = ["name", "email", "phone", "company"]
    inlines = [ActivityInline]


@admin.register(LeadImport)
class LeadImportAdmin(admin.ModelAdmin):
    list_display = ["id", "file_name", "status", "total_rows", "created_count", "skipped_count", "created_at"]
    exclude = ["rows"]
