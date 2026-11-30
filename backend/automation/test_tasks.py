import pytest
from django.core import mail

from automation.models import AutomationRule, TaskLog
from leads.models import Activity
from leads.services import ingest_lead

pytestmark = pytest.mark.django_db


@pytest.fixture
def broken_mail(monkeypatch):
    """Make the email backend fail `times` times, then work again."""
    state = {"left": 0}
    import automation.tasks as tasks

    real_send = tasks.send_mail

    def flaky_send(*args, **kwargs):
        if state["left"] > 0:
            state["left"] -= 1
            raise ConnectionError("SMTP server unavailable")
        return real_send(*args, **kwargs)

    monkeypatch.setattr(tasks, "send_mail", flaky_send)
    return state


def create_lead(capture, **data):
    with capture(execute=True):
        return ingest_lead({"name": "Jane", "email": "jane@example.com", **data}, channel="api").lead


def test_transient_error_is_retried_and_then_succeeds(notify_rule, broken_mail, django_capture_on_commit_callbacks):
    broken_mail["left"] = 1
    create_lead(django_capture_on_commit_callbacks)

    task = TaskLog.objects.get()
    assert task.status == TaskLog.Status.SUCCESS
    assert task.attempts == 2
    assert len(mail.outbox) == 1


def test_retries_are_limited_and_failure_is_logged(notify_rule, broken_mail, django_capture_on_commit_callbacks):
    broken_mail["left"] = 10
    create_lead(django_capture_on_commit_callbacks)

    task = TaskLog.objects.get()
    assert task.status == TaskLog.Status.FAILED
    assert task.attempts == task.max_attempts == 3
    assert "SMTP server unavailable" in task.error
    assert task.finished_at is not None
    assert len(mail.outbox) == 0


def test_failed_task_can_be_retried_manually(api, notify_rule, broken_mail, django_capture_on_commit_callbacks):
    broken_mail["left"] = 3
    create_lead(django_capture_on_commit_callbacks)
    task = TaskLog.objects.get()
    assert task.status == TaskLog.Status.FAILED

    with django_capture_on_commit_callbacks(execute=True):
        response = api.post(f"/api/tasks/{task.pk}/retry/")

    assert response.status_code == 202
    task.refresh_from_db()
    assert task.status == TaskLog.Status.SUCCESS
    assert task.attempts == 1
    assert len(mail.outbox) == 1


def test_only_failed_tasks_can_be_retried(api, notify_rule, django_capture_on_commit_callbacks):
    create_lead(django_capture_on_commit_callbacks)
    task = TaskLog.objects.get()
    assert api.post(f"/api/tasks/{task.pk}/retry/").status_code == 409


def test_task_journal_filters_by_status(api, notify_rule, broken_mail, django_capture_on_commit_callbacks):
    broken_mail["left"] = 3
    create_lead(django_capture_on_commit_callbacks)
    create_lead(django_capture_on_commit_callbacks, email="other@example.com")

    failed = api.get("/api/tasks/?status=failed").data
    assert failed["count"] == 1
    assert failed["results"][0]["error"]


def test_notification_goes_to_owner_when_rule_has_no_recipients(manager, django_capture_on_commit_callbacks):
    AutomationRule.objects.create(
        name="Notify owner", trigger="lead_created", action="send_email"
    )
    create_lead(django_capture_on_commit_callbacks, owner=manager)
    assert mail.outbox[0].to == [manager.email]


def test_rule_limited_to_source(source, django_capture_on_commit_callbacks):
    AutomationRule.objects.create(
        name="Referrals only", trigger="lead_created", action="send_email", source=source("referral")
    )
    with django_capture_on_commit_callbacks(execute=True):
        ingest_lead({"name": "A", "email": "a@example.com"}, source=source("website"))
        ingest_lead({"name": "B", "email": "b@example.com"}, source=source("referral"))
    assert TaskLog.objects.get().lead.name == "B"


def test_inactive_rule_does_nothing(notify_rule, django_capture_on_commit_callbacks):
    notify_rule.is_active = False
    notify_rule.save()
    create_lead(django_capture_on_commit_callbacks)
    assert not TaskLog.objects.exists()


def test_follow_up_rule_sets_next_contact(django_capture_on_commit_callbacks):
    AutomationRule.objects.create(
        name="Call back tomorrow", trigger="lead_created", action="set_follow_up", follow_up_days=1
    )
    lead = create_lead(django_capture_on_commit_callbacks)
    lead.refresh_from_db()
    assert lead.next_contact_at is not None
    assert lead.activities.filter(type=Activity.Type.FOLLOW_UP).exists()


def test_stage_changed_rule_fires_for_target_stage_only(api, stage, django_capture_on_commit_callbacks):
    AutomationRule.objects.create(
        name="Won deal", trigger="stage_changed", action="send_email",
        stage=stage("won"), recipients="boss@test.example.com",
    )
    lead = ingest_lead({"name": "Jane", "email": "jane@example.com"}, run_automations=False).lead

    with django_capture_on_commit_callbacks(execute=True):
        api.patch(f"/api/leads/{lead.pk}/", {"stage": "contacted"}, format="json")
    assert not TaskLog.objects.exists()

    with django_capture_on_commit_callbacks(execute=True):
        api.patch(f"/api/leads/{lead.pk}/", {"stage": "won"}, format="json")
    assert mail.outbox[0].to == ["boss@test.example.com"]
    assert "Won" in mail.outbox[0].subject


def test_broker_outage_marks_task_failed(notify_rule, monkeypatch, django_capture_on_commit_callbacks):
    import automation.tasks as tasks

    def down(*args, **kwargs):
        raise ConnectionError("Redis is down")

    monkeypatch.setattr(tasks.run_task_log, "apply_async", down)
    lead = create_lead(django_capture_on_commit_callbacks)

    task = TaskLog.objects.get()
    assert task.status == TaskLog.Status.FAILED
    assert "Redis is down" in task.error
    # The lead itself is saved regardless.
    assert lead.pk is not None
