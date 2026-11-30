from django.contrib import admin

from .models import AutomationRule, TaskLog


@admin.register(AutomationRule)
class AutomationRuleAdmin(admin.ModelAdmin):
    list_display = ["name", "trigger", "action", "source", "stage", "is_active"]
    list_filter = ["trigger", "action", "is_active"]


@admin.register(TaskLog)
class TaskLogAdmin(admin.ModelAdmin):
    list_display = ["id", "kind", "status", "lead", "attempts", "created_at", "finished_at"]
    list_filter = ["kind", "status"]
