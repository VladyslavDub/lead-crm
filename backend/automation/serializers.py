from rest_framework import serializers

from leads.models import LeadSource, PipelineStage

from .models import AutomationRule, TaskLog


class AutomationRuleSerializer(serializers.ModelSerializer):
    source = serializers.SlugRelatedField(
        slug_field="slug", queryset=LeadSource.objects.all(), required=False, allow_null=True
    )
    stage = serializers.SlugRelatedField(
        slug_field="slug", queryset=PipelineStage.objects.all(), required=False, allow_null=True
    )
    trigger_display = serializers.CharField(source="get_trigger_display", read_only=True)
    action_display = serializers.CharField(source="get_action_display", read_only=True)

    class Meta:
        model = AutomationRule
        fields = [
            "id",
            "name",
            "trigger",
            "trigger_display",
            "action",
            "action_display",
            "source",
            "stage",
            "recipients",
            "follow_up_days",
            "is_active",
        ]

    def validate_recipients(self, value):
        emails = [e.strip() for e in value.split(",") if e.strip()]
        field = serializers.EmailField()
        for email in emails:
            field.run_validation(email)
        return ", ".join(emails)


class TaskLogSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    lead_name = serializers.CharField(source="lead.name", read_only=True, default=None)
    rule_name = serializers.CharField(source="rule.name", read_only=True, default=None)
    duration_ms = serializers.IntegerField(read_only=True)

    class Meta:
        model = TaskLog
        fields = [
            "id",
            "kind",
            "kind_display",
            "status",
            "lead",
            "lead_name",
            "rule_name",
            "payload",
            "attempts",
            "max_attempts",
            "error",
            "result",
            "created_at",
            "started_at",
            "finished_at",
            "duration_ms",
        ]
