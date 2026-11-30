import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from automation.models import TaskLog
from leads.models import Activity, Lead, LeadImport
from leads.services import ingest_lead

pytestmark = pytest.mark.django_db

CSV = (
    "Name,Email,Phone,Company,Notes\n"
    "Jane Roe,jane@example.com,,Acme,From the expo\n"           # new
    "Existing Person,EXISTING@example.com,,,\n"                 # duplicate of a lead in the CRM
    "Jane Again,Jane@Example.com,,,\n"                          # duplicate inside the file
    ",nobody@example.com,,,\n"                                  # error: no name
    "Bad Email,not-an-email,,,\n"                               # error: invalid email
    "Phone Only,,+1 555 010 2030,,\n"                           # new (phone key)
    "\n"                                                         # blank lines are ignored
)


def upload(api, content, name="leads.csv", **extra):
    file = SimpleUploadedFile(name, content.encode() if isinstance(content, str) else content, content_type="text/csv")
    return api.post("/api/imports/", {"file": file, **extra}, format="multipart")


@pytest.fixture
def existing():
    return ingest_lead({"name": "Existing Person", "email": "existing@example.com"}, run_automations=False).lead


def test_preview_reports_new_duplicates_and_errors(api, existing):
    response = upload(api, CSV)

    assert response.status_code == 201
    data = response.data
    assert data["status"] == "preview"
    assert (data["total_rows"], data["new_count"], data["duplicate_count"], data["error_count"]) == (6, 2, 2, 2)
    by_row = {r["row"]: r for r in data["rows"]}
    assert by_row[2]["status"] == "new"
    assert by_row[3]["status"] == "duplicate_existing"
    assert by_row[3]["existing_lead_id"] == existing.pk
    assert by_row[4]["status"] == "duplicate_in_file"
    assert by_row[4]["first_row"] == 2
    assert by_row[5]["errors"] == ["Name is empty."]
    assert by_row[6]["errors"] == ["Invalid email: not-an-email"]
    # Preview does not create anything.
    assert Lead.objects.count() == 1


def test_confirm_creates_new_leads_and_logs_duplicates(api, existing, django_capture_on_commit_callbacks):
    preview = upload(api, CSV).data

    with django_capture_on_commit_callbacks(execute=True):
        response = api.post(f"/api/imports/{preview['id']}/confirm/")

    assert response.status_code == 202
    lead_import = LeadImport.objects.get(pk=preview["id"])
    assert lead_import.status == "completed"
    assert (lead_import.created_count, lead_import.skipped_count) == (2, 2)
    assert set(Lead.objects.values_list("name", flat=True)) == {"Existing Person", "Jane Roe", "Phone Only"}
    jane = Lead.objects.get(email="jane@example.com")
    assert jane.source.slug == "csv"
    assert jane.activities.filter(type=Activity.Type.DUPLICATE).count() == 1  # the in-file duplicate
    assert existing.activities.filter(type=Activity.Type.DUPLICATE).count() == 1
    task = TaskLog.objects.get(kind=TaskLog.Kind.CSV_IMPORT)
    assert task.status == TaskLog.Status.SUCCESS
    assert task.duration_ms is not None


def test_confirm_twice_is_rejected(api, django_capture_on_commit_callbacks):
    preview = upload(api, CSV).data
    with django_capture_on_commit_callbacks(execute=True):
        api.post(f"/api/imports/{preview['id']}/confirm/")

    assert api.post(f"/api/imports/{preview['id']}/confirm/").status_code == 409
    assert Lead.objects.count() == 3


def test_duplicates_are_rechecked_at_confirm_time(api, django_capture_on_commit_callbacks):
    preview = upload(api, "name,email\nLate Comer,late@example.com\n").data
    assert preview["new_count"] == 1
    ingest_lead({"name": "Late Comer", "email": "late@example.com"}, run_automations=False)

    with django_capture_on_commit_callbacks(execute=True):
        api.post(f"/api/imports/{preview['id']}/confirm/")

    assert Lead.objects.filter(email="late@example.com").count() == 1
    assert LeadImport.objects.get(pk=preview["id"]).skipped_count == 1


def test_missing_required_column_is_rejected(api):
    response = upload(api, "email,phone\na@example.com,\n")
    assert response.status_code == 400
    assert "name" in response.data["detail"]


def test_semicolon_separated_and_header_aliases(api):
    response = upload(api, "Full Name;E-mail;Organization\nJane Roe;jane@example.com;Acme\n")
    assert response.status_code == 201
    assert response.data["rows"][0]["data"]["company"] == "Acme"


def test_cp1251_file_is_decoded(api):
    content = "name,email\nОлена Петренко,olena@example.com\n".encode("cp1251")
    response = upload(api, content)
    assert response.data["rows"][0]["data"]["name"] == "Олена Петренко"


def test_too_large_file_is_rejected(api, settings):
    settings.CSV_IMPORT_MAX_BYTES = 50
    response = upload(api, "name,email\n" + "A,a@example.com\n" * 10)
    assert response.status_code == 400


def test_import_does_not_fire_new_lead_notifications(api, notify_rule, django_capture_on_commit_callbacks):
    preview = upload(api, "name,email\nJane,jane@example.com\n").data
    with django_capture_on_commit_callbacks(execute=True):
        api.post(f"/api/imports/{preview['id']}/confirm/")
    assert not TaskLog.objects.filter(kind=TaskLog.Kind.NOTIFY_EMAIL).exists()
