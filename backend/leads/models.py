from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class LeadSource(models.Model):
    """Where a lead came from: website form, CSV import, referral, API, webhook..."""

    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class PipelineStage(models.Model):
    """A configurable sales stage. `order` defines the column order on the pipeline board."""

    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_won = models.BooleanField(default=False)
    is_lost = models.BooleanField(default=False)

    class Meta:
        ordering = ["order", "id"]

    @property
    def is_closed(self):
        return self.is_won or self.is_lost

    @classmethod
    def default(cls):
        """The stage new leads start in: the first one by order."""
        return cls.objects.order_by("order", "id").first()

    def __str__(self):
        return self.name


class Lead(models.Model):
    name = models.CharField(max_length=200)
    # Stored lower-cased; unique among non-empty values (the main deduplication key).
    email = models.EmailField(blank=True, default="")
    phone = models.CharField(max_length=32, blank=True, default="")
    # Digits only, used as the fallback deduplication key when a lead has no email.
    phone_normalized = models.CharField(max_length=32, blank=True, default="", db_index=True)
    company = models.CharField(max_length=200, blank=True, default="")
    stage = models.ForeignKey(PipelineStage, on_delete=models.PROTECT, related_name="leads")
    source = models.ForeignKey(
        LeadSource, on_delete=models.SET_NULL, null=True, blank=True, related_name="leads"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="leads",
    )
    notes = models.TextField(blank=True, default="")
    next_contact_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                condition=~models.Q(email=""),
                name="unique_lead_email_ci",
                violation_error_message="A lead with this email already exists.",
            ),
        ]

    def __str__(self):
        return f"{self.name} <{self.email or self.phone}>"


class Activity(models.Model):
    """One entry in a lead's history (timeline)."""

    class Type(models.TextChoices):
        CREATED = "created", "Created"
        UPDATED = "updated", "Updated"
        STAGE_CHANGED = "stage_changed", "Stage changed"
        NOTE = "note", "Note"
        ASSIGNED = "assigned", "Assigned"
        FOLLOW_UP = "follow_up", "Follow-up scheduled"
        NOTIFICATION = "notification", "Notification"
        DUPLICATE = "duplicate", "Duplicate submission"

    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="activities")
    type = models.CharField(max_length=20, choices=Type.choices)
    message = models.TextField()
    meta = models.JSONField(default=dict, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activities",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "activities"

    def __str__(self):
        return f"{self.get_type_display()}: {self.message[:50]}"


class LeadImport(models.Model):
    """A CSV upload: parsed and checked at preview, turned into leads on confirm."""

    class Status(models.TextChoices):
        PREVIEW = "preview", "Preview"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    file_name = models.CharField(max_length=255)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="imports"
    )
    source = models.ForeignKey(LeadSource, on_delete=models.SET_NULL, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PREVIEW)
    # Row-level report from the preview: [{row, status, errors, data, existing_lead_id}, ...]
    rows = models.JSONField(default=list, blank=True)
    total_rows = models.PositiveIntegerField(default=0)
    new_count = models.PositiveIntegerField(default=0)
    duplicate_count = models.PositiveIntegerField(default=0)
    error_count = models.PositiveIntegerField(default=0)
    # Filled after confirm.
    created_count = models.PositiveIntegerField(default=0)
    skipped_count = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"Import #{self.pk} {self.file_name} ({self.status})"
