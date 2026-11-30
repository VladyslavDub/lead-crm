from datetime import datetime, time

import django_filters
from django.db.models import Q
from django.utils import timezone

from .models import Lead


def end_of_today():
    return timezone.make_aware(datetime.combine(timezone.localdate(), time.max))


class LeadFilter(django_filters.FilterSet):
    stage = django_filters.CharFilter(field_name="stage__slug")
    source = django_filters.CharFilter(field_name="source__slug")
    # owner=<id> | me | none
    owner = django_filters.CharFilter(method="filter_owner")
    created_from = django_filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    created_to = django_filters.DateFilter(field_name="created_at", lookup_expr="date__lte")
    # Open leads whose next contact date is today or overdue.
    needs_attention = django_filters.BooleanFilter(method="filter_needs_attention")
    is_open = django_filters.BooleanFilter(method="filter_is_open")

    class Meta:
        model = Lead
        fields = ["stage", "source", "owner", "created_from", "created_to"]

    def filter_owner(self, queryset, name, value):
        if value == "me":
            return queryset.filter(owner=self.request.user)
        if value == "none":
            return queryset.filter(owner__isnull=True)
        if value.isdigit():
            return queryset.filter(owner_id=int(value))
        return queryset.none()

    def filter_needs_attention(self, queryset, name, value):
        condition = Q(next_contact_at__lte=end_of_today()) & Q(stage__is_won=False, stage__is_lost=False)
        return queryset.filter(condition) if value else queryset.exclude(condition)

    def filter_is_open(self, queryset, name, value):
        closed = Q(stage__is_won=True) | Q(stage__is_lost=True)
        return queryset.exclude(closed) if value else queryset.filter(closed)
