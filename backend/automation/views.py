from django.db import transaction
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from leads.models import LeadImport
from users.permissions import IsAdminOrReadOnly

from . import services
from .models import AutomationRule, TaskLog
from .serializers import AutomationRuleSerializer, TaskLogSerializer


class AutomationRuleViewSet(viewsets.ModelViewSet):
    serializer_class = AutomationRuleSerializer
    permission_classes = [IsAdminOrReadOnly]  # noqa: RUF012
    pagination_class = None
    filter_backends = []  # noqa: RUF012
    queryset = AutomationRule.objects.select_related("source", "stage")


class TaskLogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Background job journal: status, attempts, duration, last error, manual retry."""

    serializer_class = TaskLogSerializer
    filterset_fields = ["status", "kind", "lead"]  # noqa: RUF012
    ordering_fields = ["created_at", "finished_at"]  # noqa: RUF012
    ordering = ["-created_at"]  # noqa: RUF012

    def get_queryset(self):
        return TaskLog.objects.select_related("lead", "rule")

    @action(detail=True, methods=["post"])
    def retry(self, request, pk=None):
        with transaction.atomic():
            log = TaskLog.objects.select_for_update().get(pk=self.get_object().pk)
            if log.status != TaskLog.Status.FAILED:
                return Response(
                    {"detail": "Only failed tasks can be retried."},
                    status=status.HTTP_409_CONFLICT,
                )
            if log.kind == TaskLog.Kind.CSV_IMPORT:
                LeadImport.objects.filter(pk=log.payload.get("import_id")).update(
                    status=LeadImport.Status.PROCESSING, error=""
                )
            services.retry(log)
        log.refresh_from_db()
        return Response(TaskLogSerializer(log).data, status=status.HTTP_202_ACCEPTED)
