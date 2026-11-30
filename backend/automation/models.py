from django.db import models

from leads.models import Lead, LeadSource, PipelineStage


class AutomationRule(models.Model):
    """A transparent "when X happens, do Y" rule.

    Triggers: a new lead is created, or a lead moves to a stage.
    Actions: send an email notification (in the background), or schedule a follow-up date.
    Optional filters narrow the trigger to one source or one target stage.
    """

    class Trigger(models.TextChoices):
        LEAD_CREATED = "lead_created", "New lead created"
        STAGE_CHANGED = "stage_changed", "Lead moved to stage"

    class Action(models.TextChoices):
        SEND_EMAIL = "send_email", "Send email notification"
        SET_FOLLOW_UP = "set_follow_up", "Schedule follow-up"

    name = models.CharField(max_length=200)
    trigger = models.CharField(max_length=30, choices=Trigger.choices)
    action = models.CharField(max_length=30, choices=Action.choices)
    source = models.ForeignKey(
        LeadSource,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        help_text="Only for leads from this source (any source when empty).",
    )
    stage = models.ForeignKey(
        PipelineStage,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        help_text="For 'moved to stage': only this target stage (any stage when empty).",
    )
    # send_email: comma-separated recipients; empty = lead owner, else LEAD_NOTIFY_EMAILS.
    recipients = models.CharField(max_length=500, blank=True, default="")
    # set_follow_up: next contact date = now + this many days.
    follow_up_days = models.PositiveSmallIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def matches(self, trigger, lead, stage=None):
        if not self.is_active or self.trigger != trigger:
            return False
        if self.source_id and self.source_id != lead.source_id:
            return False
        if trigger == self.Trigger.STAGE_CHANGED and self.stage_id and stage is not None:
            return self.stage_id == stage.id
        return True

    def __str__(self):
        return self.name


class TaskLog(models.Model):
    """Journal entry for one background job: status, attempts, timing, last error."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        RETRYING = "retrying", "Retrying"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    class Kind(models.TextChoices):
        NOTIFY_EMAIL = "notify_email", "Email notification"
        CSV_IMPORT = "csv_import", "CSV import"

    kind = models.CharField(max_length=30, choices=Kind.choices)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    lead = models.ForeignKey(
        Lead, on_delete=models.SET_NULL, null=True, blank=True, related_name="task_logs"
    )
    rule = models.ForeignKey(
        AutomationRule, on_delete=models.SET_NULL, null=True, blank=True, related_name="task_logs"
    )
    payload = models.JSONField(default=dict, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    error = models.TextField(blank=True, default="")
    result = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    @property
    def duration_ms(self):
        if self.started_at and self.finished_at:
            return int((self.finished_at - self.started_at).total_seconds() * 1000)
        return None

    def __str__(self):
        return f"{self.get_kind_display()} #{self.pk} ({self.status})"
