from datetime import timedelta

import pytest
from django.utils import timezone

from leads.models import Activity, Lead
from leads.services import ingest_lead

pytestmark = pytest.mark.django_db


def make_lead(**kwargs):
    data = {"name": "Lead", "email": f"{kwargs.get('name', 'lead').lower().replace(' ', '.')}@example.com"}
    data.update(kwargs)
    source = data.pop("source", None)
    return ingest_lead(data, source=source, run_automations=False).lead


# ---------- permissions ----------


def test_anonymous_users_cannot_read_leads(client_for):
    assert client_for().get("/api/leads/").status_code == 403


def test_manager_cannot_delete_but_admin_can(api, admin_api):
    lead = make_lead(name="Delete Me")
    assert api.delete(f"/api/leads/{lead.pk}/").status_code == 403
    assert admin_api.delete(f"/api/leads/{lead.pk}/").status_code == 204


def test_only_admin_changes_pipeline_stages(api, admin_api):
    assert api.get("/api/stages/").status_code == 200
    payload = {"name": "Proposal", "slug": "proposal", "order": 35}
    assert api.post("/api/stages/", payload).status_code == 403
    assert admin_api.post("/api/stages/", payload).status_code == 201


def test_stage_with_leads_cannot_be_deleted(admin_api, stage):
    make_lead(name="Someone")
    response = admin_api.delete(f"/api/stages/{stage('new').pk}/")
    assert response.status_code == 400


# ---------- create / update ----------


def test_create_lead_via_api(api, manager):
    response = api.post("/api/leads/", {"name": "Jane Roe", "email": "Jane@Example.com", "company": "Acme"}, format="json")

    assert response.status_code == 201
    assert response.data["created"] is True
    lead = Lead.objects.get()
    assert lead.email == "jane@example.com"
    assert lead.source.slug == "api"
    created = lead.activities.get(type=Activity.Type.CREATED)
    assert created.actor == manager


def test_create_duplicate_via_api_returns_existing_lead(api):
    existing = make_lead(name="Jane", email="jane@example.com")

    response = api.post("/api/leads/", {"name": "Jane 2", "email": "JANE@example.com"}, format="json")

    assert response.status_code == 200
    assert response.data["created"] is False
    assert response.data["lead"]["id"] == existing.pk
    assert Lead.objects.count() == 1


def test_create_requires_email_or_phone(api):
    response = api.post("/api/leads/", {"name": "No contact"}, format="json")
    assert response.status_code == 400


def test_update_records_stage_owner_and_field_changes(api, manager):
    lead = make_lead(name="Jane")
    next_contact = (timezone.now() + timedelta(days=2)).isoformat()

    response = api.patch(
        f"/api/leads/{lead.pk}/",
        {"stage": "contacted", "owner": manager.pk, "company": "Acme", "next_contact_at": next_contact},
        format="json",
    )

    assert response.status_code == 200
    types = set(lead.activities.values_list("type", flat=True))
    assert {Activity.Type.STAGE_CHANGED, Activity.Type.ASSIGNED, Activity.Type.UPDATED, Activity.Type.FOLLOW_UP} <= types
    stage_entry = lead.activities.get(type=Activity.Type.STAGE_CHANGED)
    assert stage_entry.meta == {"old": "new", "new": "contacted"}
    assert stage_entry.actor == manager


def test_update_cannot_take_another_leads_email(api):
    make_lead(name="Taken", email="taken@example.com")
    lead = make_lead(name="Other", email="other@example.com")

    response = api.patch(f"/api/leads/{lead.pk}/", {"email": "TAKEN@example.com"}, format="json")

    assert response.status_code == 400
    assert "email" in response.data


def test_notes_are_added_to_history(api, manager):
    lead = make_lead(name="Jane")

    response = api.post(f"/api/leads/{lead.pk}/notes/", {"text": "Called, asked for a quote"}, format="json")
    assert response.status_code == 201

    history = api.get(f"/api/leads/{lead.pk}/activities/").data
    assert history[0]["type"] == "note"
    assert history[0]["actor_name"] == manager.display_name
    assert [h["type"] for h in history][-1] == "created"


# ---------- list: search, filters, ordering, pagination ----------


def test_search_by_name_email_company(api):
    make_lead(name="Jane Roe", company="Bluepeak")
    make_lead(name="John Doe", company="Northwind")

    assert [r["name"] for r in api.get("/api/leads/?search=bluepeak").data["results"]] == ["Jane Roe"]
    assert [r["name"] for r in api.get("/api/leads/?search=john.doe@").data["results"]] == ["John Doe"]


def test_filters_by_stage_source_owner(api, manager, source, stage):
    a = make_lead(name="A", source=source("website"))
    make_lead(name="B", source=source("referral"))
    a.stage = stage("qualified")
    a.owner = manager
    a.save()

    assert [r["name"] for r in api.get("/api/leads/?stage=qualified").data["results"]] == ["A"]
    assert [r["name"] for r in api.get("/api/leads/?source=referral").data["results"]] == ["B"]
    assert [r["name"] for r in api.get("/api/leads/?owner=me").data["results"]] == ["A"]
    assert [r["name"] for r in api.get("/api/leads/?owner=none").data["results"]] == ["B"]


def test_needs_attention_filter_shows_due_open_leads_only(api, stage):
    due = make_lead(name="Due")
    closed = make_lead(name="Closed")
    later = make_lead(name="Later")
    yesterday = timezone.now() - timedelta(days=1)
    Lead.objects.filter(pk=due.pk).update(next_contact_at=yesterday)
    Lead.objects.filter(pk=closed.pk).update(next_contact_at=yesterday, stage=stage("won"))
    Lead.objects.filter(pk=later.pk).update(next_contact_at=timezone.now() + timedelta(days=5))

    names = [r["name"] for r in api.get("/api/leads/?needs_attention=true").data["results"]]
    assert names == ["Due"]


def test_ordering_and_pagination(api):
    for name in ["Charlie", "Alpha", "Bravo"]:
        make_lead(name=name)

    data = api.get("/api/leads/?ordering=name&page_size=2").data
    assert data["count"] == 3
    assert [r["name"] for r in data["results"]] == ["Alpha", "Bravo"]
    assert data["next"] is not None
    page2 = api.get("/api/leads/?ordering=name&page_size=2&page=2").data
    assert [r["name"] for r in page2["results"]] == ["Charlie"]


# ---------- pipeline & dashboard ----------


def test_pipeline_returns_all_stages_with_counts(api, stage):
    make_lead(name="A")
    b = make_lead(name="B")
    Lead.objects.filter(pk=b.pk).update(stage=stage("won"))

    columns = api.get("/api/pipeline/").data
    assert [c["stage"]["slug"] for c in columns] == ["new", "contacted", "qualified", "won", "lost"]
    counts = {c["stage"]["slug"]: c["count"] for c in columns}
    assert counts["new"] == 1 and counts["won"] == 1


def test_dashboard_totals(api, stage):
    make_lead(name="A")
    won = make_lead(name="B")
    lost = make_lead(name="C")
    Lead.objects.filter(pk=won.pk).update(stage=stage("won"))
    Lead.objects.filter(pk=lost.pk).update(stage=stage("lost"))

    data = api.get("/api/dashboard/").data
    assert [s["slug"] for s in data["by_stage"]] == ["new", "contacted", "qualified", "won", "lost"]
    totals = data["totals"]
    assert totals["all"] == 3
    assert totals["won"] == 1
    assert totals["conversion_rate"] == 50
    assert totals["new_this_week"] == 3
