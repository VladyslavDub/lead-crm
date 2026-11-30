from rest_framework import serializers

from users.models import User

from .models import Activity, Lead, LeadImport, LeadSource, PipelineStage
from .services import normalize_email, normalize_phone


class PipelineStageSerializer(serializers.ModelSerializer):
    class Meta:
        model = PipelineStage
        fields = ["id", "name", "slug", "order", "is_won", "is_lost"]


class LeadSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeadSource
        fields = ["id", "name", "slug"]


class LeadInputMixin:
    """Shared validation for every way a lead enters the system."""

    def validate_email(self, value):
        return normalize_email(value)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Name is required.")
        return value

    def validate_phone(self, value):
        value = (value or "").strip()
        if value and not normalize_phone(value):
            raise serializers.ValidationError("Enter a valid phone number (at least 7 digits).")
        return value

    def require_contact(self, attrs):
        email = attrs.get("email", getattr(self.instance, "email", ""))
        phone = attrs.get("phone", getattr(self.instance, "phone", ""))
        if not email and not phone:
            raise serializers.ValidationError({"email": "Email or phone is required."})


class LeadSerializer(LeadInputMixin, serializers.ModelSerializer):
    stage = serializers.SlugRelatedField(
        slug_field="slug", queryset=PipelineStage.objects.all(), required=False
    )
    source = serializers.SlugRelatedField(
        slug_field="slug", queryset=LeadSource.objects.all(), required=False, allow_null=True
    )
    owner = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True), required=False, allow_null=True
    )
    stage_name = serializers.CharField(source="stage.name", read_only=True)
    source_name = serializers.CharField(source="source.name", read_only=True, default=None)
    owner_name = serializers.CharField(source="owner.display_name", read_only=True, default=None)

    class Meta:
        model = Lead
        fields = [
            "id",
            "name",
            "email",
            "phone",
            "company",
            "stage",
            "stage_name",
            "source",
            "source_name",
            "owner",
            "owner_name",
            "notes",
            "next_contact_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]
        # Uniqueness is handled by the intake (create) and by validate() (update).
        validators = []  # noqa: RUF012

    def validate(self, attrs):
        self.require_contact(attrs)
        email = attrs.get("email")
        if self.instance is not None and email:
            clash = Lead.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).first()
            if clash:
                raise serializers.ValidationError(
                    {"email": f"Another lead already uses this email (#{clash.pk} {clash.name})."}
                )
        return attrs

    def update(self, instance, validated_data):
        if "phone" in validated_data:
            instance.phone_normalized = normalize_phone(validated_data["phone"])
        return super().update(instance, validated_data)


class NoteSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=5000, trim_whitespace=True)


class ActivitySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.display_name", read_only=True, default=None)

    class Meta:
        model = Activity
        fields = ["id", "type", "message", "meta", "actor_name", "created_at"]


class LeadImportSerializer(serializers.ModelSerializer):
    source = serializers.SlugRelatedField(slug_field="slug", read_only=True)
    uploaded_by_name = serializers.CharField(
        source="uploaded_by.display_name", read_only=True, default=None
    )

    class Meta:
        model = LeadImport
        fields = [
            "id",
            "file_name",
            "source",
            "status",
            "uploaded_by_name",
            "total_rows",
            "new_count",
            "duplicate_count",
            "error_count",
            "created_count",
            "skipped_count",
            "error",
            "created_at",
            "finished_at",
        ]


class LeadImportDetailSerializer(LeadImportSerializer):
    class Meta(LeadImportSerializer.Meta):
        fields = [*LeadImportSerializer.Meta.fields, "rows"]


class ImportUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    source = serializers.SlugRelatedField(
        slug_field="slug", queryset=LeadSource.objects.all(), required=False, allow_null=True
    )
