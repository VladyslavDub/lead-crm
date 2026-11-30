"""Deduplication rule: email first (case-insensitive), phone when there is no email; never overwrite."""

import pytest

from leads.models import Activity, Lead
from leads.services import find_duplicate, ingest_lead, normalize_phone

pytestmark = pytest.mark.django_db


def test_new_lead_is_created_in_first_stage_with_history(source):
    result = ingest_lead({"name": "Jane Roe", "email": "Jane@Example.com"}, source=source("api"), channel="api")

    assert result.created is True
    lead = result.lead
    assert lead.email == "jane@example.com"
    assert lead.stage.slug == "new"
    assert lead.activities.filter(type=Activity.Type.CREATED).count() == 1


def test_same_email_in_different_case_is_a_duplicate():
    first = ingest_lead({"name": "Jane Roe", "email": "jane@example.com"}).lead
    second = ingest_lead({"name": "J. Roe", "email": "  JANE@EXAMPLE.COM "})

    assert second.created is False
    assert second.lead.pk == first.pk
    assert Lead.objects.count() == 1


def test_duplicate_keeps_existing_data_and_fills_only_empty_fields():
    lead = ingest_lead({"name": "Jane Roe", "email": "jane@example.com", "company": "Acme"}).lead

    result = ingest_lead(
        {"name": "Other Name", "email": "jane@example.com", "company": "Other Co", "phone": "+1 555 010 2030"}
    )

    lead.refresh_from_db()
    assert lead.name == "Jane Roe"
    assert lead.company == "Acme"
    assert lead.phone == "+1 555 010 2030"
    assert result.filled_fields == ["phone"]


def test_duplicate_submission_is_recorded_in_history_with_submitted_data():
    lead = ingest_lead({"name": "Jane Roe", "email": "jane@example.com"}).lead
    ingest_lead({"name": "Jane R", "email": "jane@example.com", "notes": "Second try"}, channel="webhook")

    entry = lead.activities.get(type=Activity.Type.DUPLICATE)
    assert "webhook" in entry.message
    assert entry.meta["submitted"]["notes"] == "Second try"


def test_phone_is_the_key_when_there_is_no_email():
    first = ingest_lead({"name": "Bob", "phone": "+1 (555) 010-2030"}).lead
    second = ingest_lead({"name": "Bobby", "phone": "15550102030"})

    assert second.created is False
    assert second.lead.pk == first.pk


def test_email_wins_over_phone_match():
    """An incoming lead with an email is matched by email only, so a shared office phone does not merge people."""
    ingest_lead({"name": "Bob", "email": "bob@example.com", "phone": "+1 555 010 2030"})
    result = ingest_lead({"name": "Alice", "email": "alice@example.com", "phone": "+1 555 010 2030"})

    assert result.created is True
    assert Lead.objects.count() == 2


def test_incoming_email_is_matched_by_email_even_if_phone_is_known():
    """The phone is only a fallback key, so a submission with a new email creates a new lead."""
    lead = ingest_lead({"name": "Bob", "phone": "+1 555 010 2030"}).lead

    assert ingest_lead({"name": "Bob", "email": "bob@example.com", "phone": "+1 555 010 2030"}).created
    lead.refresh_from_db()
    assert lead.email == ""


def test_short_numbers_are_not_used_as_keys():
    assert normalize_phone("12-34") == ""
    ingest_lead({"name": "A", "phone": "1234"})
    assert find_duplicate(phone="1234") is None


def test_database_rejects_two_leads_with_same_email(stage):
    from django.db import IntegrityError, transaction

    Lead.objects.create(name="A", email="a@example.com", stage=stage("new"))
    with pytest.raises(IntegrityError), transaction.atomic():
        Lead.objects.create(name="B", email="A@example.com", stage=stage("new"))
