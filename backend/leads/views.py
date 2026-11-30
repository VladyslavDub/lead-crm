from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from automation.models import TaskLog
from users.permissions import IsAdminOrReadOnly

from .filters import LeadFilter, end_of_today
from .imports import ImportFileError, build_preview
from .models import Activity, Lead, LeadImport, LeadSource, PipelineStage
from .serializers import (
    ActivitySerializer,
    ImportUploadSerializer,
    LeadImportDetailSerializer,
    LeadImportSerializer,
    LeadSerializer,
    LeadSourceSerializer,
    NoteSerializer,
    PipelineStageSerializer,
)
from .services import ingest_lead, log_activity, record_changes

TRACKED_FIELDS = ("name", "email", "phone", "company", "notes", "source_id")


class IsAdminForDelete(IsAuthenticated):
    message = "Only admins can delete leads."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.method != "DELETE" or request.user.is_admin


class LeadViewSet(viewsets.ModelViewSet):
    """Leads: list (search, filters, ordering, pagination), create via intake, edit, history."""

    serializer_class = LeadSerializer
    permission_classes = [IsAdminForDelete]  # noqa: RUF012
    filterset_class = LeadFilter
    search_fields = ["name", "email", "phone", "company"]  # noqa: RUF012
    ordering_fields = ["created_at", "name", "company", "next_contact_at", "updated_at"]  # noqa: RUF012
    ordering = ["-created_at"]  # noqa: RUF012

    def get_queryset(self):
        return Lead.objects.select_related("stage", "source", "owner")

    def create(self, request, *args, **kwargs):
        """Create a lead; a duplicate (same email, or same phone without email) is not created again.

        201 + {"created": true, "lead": {...}} for a new lead,
        200 + {"created": false, "lead": <existing lead>, "filled_fields": [...]} for a duplicate.
        """
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        source = data.pop("source", None) or LeadSource.objects.filter(slug="api").first()
        channel = request.data.get("channel") if request.data.get("channel") == "manual" else "api"
        result = ingest_lead(data, source=source, actor=request.user, channel=channel)
        return Response(
            {
                "created": result.created,
                "lead": LeadSerializer(result.lead).data,
                "filled_fields": result.filled_fields,
            },
            status=status.HTTP_201_CREATED if result.created else status.HTTP_200_OK,
        )

    @transaction.atomic
    def perform_update(self, serializer):
        lead = serializer.instance
        before = {
            "stage": lead.stage_id,
            "owner": lead.owner_id,
            "next_contact_at": lead.next_contact_at,
            **{f: getattr(lead, f) for f in TRACKED_FIELDS},
        }
        lead = serializer.save()
        changed = [f.removesuffix("_id") for f in TRACKED_FIELDS if before[f] != getattr(lead, f)]
        if changed:
            log_activity(
                lead,
                Activity.Type.UPDATED,
                f"Updated: {', '.join(changed)}",
                actor=self.request.user,
                fields=changed,
            )
        record_changes(lead, before, actor=self.request.user)

    @action(detail=True, methods=["get"])
    def activities(self, request, pk=None):
        lead = self.get_object()
        items = lead.activities.select_related("actor")[:500]
        return Response(ActivitySerializer(items, many=True).data)

    @action(detail=True, methods=["post"])
    def notes(self, request, pk=None):
        lead = self.get_object()
        serializer = NoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        activity = log_activity(
            lead, Activity.Type.NOTE, serializer.validated_data["text"], actor=request.user
        )
        return Response(ActivitySerializer(activity).data, status=status.HTTP_201_CREATED)


class PipelineStageViewSet(viewsets.ModelViewSet):
    serializer_class = PipelineStageSerializer
    permission_classes = [IsAdminOrReadOnly]  # noqa: RUF012
    pagination_class = None
    filter_backends = []  # noqa: RUF012
    queryset = PipelineStage.objects.all()

    def destroy(self, request, *args, **kwargs):
        stage = self.get_object()
        if stage.leads.exists():
            return Response(
                {"detail": "Move the leads out of this stage before deleting it."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)


class LeadSourceViewSet(viewsets.ModelViewSet):
    serializer_class = LeadSourceSerializer
    permission_classes = [IsAdminOrReadOnly]  # noqa: RUF012
    pagination_class = None
    filter_backends = []  # noqa: RUF012
    queryset = LeadSource.objects.all()


class PipelineView(APIView):
    """Board data: every stage with its lead count and the most recent leads (filters as in the list)."""

    PER_STAGE = 50

    def get(self, request):
        leads = LeadFilter(request.GET, queryset=Lead.objects.all(), request=request).qs
        query = request.GET.get("search", "").strip()
        if query:
            leads = leads.filter(
                Q(name__icontains=query) | Q(email__icontains=query) | Q(company__icontains=query)
            )
        leads = leads.select_related("stage", "source", "owner")
        columns = []
        for stage in PipelineStage.objects.all():
            stage_leads = leads.filter(stage=stage).order_by("-updated_at")
            columns.append(
                {
                    "stage": PipelineStageSerializer(stage).data,
                    "count": stage_leads.count(),
                    "leads": LeadSerializer(stage_leads[: self.PER_STAGE], many=True).data,
                }
            )
        return Response(columns)


class DashboardView(APIView):
    def get(self, request):
        now = timezone.now()
        week_ago = now - timedelta(days=7)
        total = Lead.objects.count()
        won = Lead.objects.filter(stage__is_won=True).count()
        lost = Lead.objects.filter(stage__is_lost=True).count()
        by_stage = (
            PipelineStage.objects.annotate(count=Count("leads"))
            .order_by("order", "id")
            .values("slug", "name", "count", "order")
        )
        by_source = (
            LeadSource.objects.annotate(count=Count("leads"))
            .filter(count__gt=0)
            .values("slug", "name", "count")
            .order_by("-count")
        )
        attention = (
            Lead.objects.select_related("stage", "source", "owner")
            .filter(next_contact_at__lte=end_of_today(), stage__is_won=False, stage__is_lost=False)
            .order_by("next_contact_at")[:10]
        )
        recent = Activity.objects.select_related("lead", "actor")[:12]
        return Response(
            {
                "totals": {
                    "all": total,
                    "new_this_week": Lead.objects.filter(created_at__gte=week_ago).count(),
                    "in_progress": Lead.objects.filter(
                        stage__is_won=False, stage__is_lost=False
                    ).exclude(stage=PipelineStage.default()).count(),
                    "won": won,
                    "lost": lost,
                    # Share of closed leads that were won.
                    "conversion_rate": round(won * 100 / (won + lost)) if won + lost else 0,
                    "needs_attention": Lead.objects.filter(
                        next_contact_at__lte=end_of_today(), stage__is_won=False, stage__is_lost=False
                    ).count(),
                    "failed_tasks": TaskLog.objects.filter(status=TaskLog.Status.FAILED).count(),
                },
                "by_stage": list(by_stage),
                "by_source": list(by_source),
                "needs_attention": LeadSerializer(attention, many=True).data,
                "recent_activity": [
                    {
                        **ActivitySerializer(a).data,
                        "lead_id": a.lead_id,
                        "lead_name": a.lead.name,
                    }
                    for a in recent
                ],
            }
        )


class LeadImportViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """CSV import: POST a file to get a preview, then POST .../confirm/ to import."""

    parser_classes = [MultiPartParser, FormParser]  # noqa: RUF012
    filter_backends = []  # noqa: RUF012

    def get_queryset(self):
        return LeadImport.objects.select_related("source", "uploaded_by")

    def get_serializer_class(self):
        return LeadImportDetailSerializer if self.action == "retrieve" else LeadImportSerializer

    def create(self, request):
        upload = ImportUploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)
        file = upload.validated_data["file"]
        if file.size > settings.CSV_IMPORT_MAX_BYTES:
            return Response(
                {"detail": f"File is too large (max {settings.CSV_IMPORT_MAX_BYTES // 1024} KB)."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        source = upload.validated_data.get("source") or LeadSource.objects.filter(slug="csv").first()
        try:
            lead_import = build_preview(file.read(), file.name, request.user, source)
        except ImportFileError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            LeadImportDetailSerializer(lead_import).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        from automation.services import enqueue

        with transaction.atomic():
            lead_import = get_object_or_404(
                LeadImport.objects.select_for_update(), pk=pk
            )
            if lead_import.status != LeadImport.Status.PREVIEW:
                return Response(
                    {"detail": f"This import is already {lead_import.status}."},
                    status=status.HTTP_409_CONFLICT,
                )
            lead_import.status = LeadImport.Status.PROCESSING
            lead_import.save(update_fields=["status"])
            log = TaskLog.objects.create(
                kind=TaskLog.Kind.CSV_IMPORT,
                payload={"import_id": lead_import.pk, "file_name": lead_import.file_name},
                max_attempts=settings.TASK_MAX_ATTEMPTS,
            )
            enqueue(log)
        lead_import.refresh_from_db()
        return Response(
            LeadImportSerializer(lead_import).data, status=status.HTTP_202_ACCEPTED
        )
