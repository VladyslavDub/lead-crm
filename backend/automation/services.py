"""Runs automation rules for lead events and queues background jobs."""

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from leads.models import Activity, Lead, PipelineStage
from leads.services import log_activity

from .models import AutomationRule, TaskLog

logger = logging.getLogger(__name__)


def dispatch(trigger, lead_id, stage_id=None):
    """Apply every active rule matching the event. Called after the lead change is committed."""
    lead = Lead.objects.select_related("source", "owner", "stage").filter(pk=lead_id).first()
    if lead is None:
        return []
    stage = PipelineStage.objects.filter(pk=stage_id).first() if stage_id else None
    applied = []
    for rule in AutomationRule.objects.filter(trigger=trigger, is_active=True):
        if not rule.matches(trigger, lead, stage):
            continue
        if rule.action == AutomationRule.Action.SEND_EMAIL:
            queue_notification(lead, rule, trigger)
        elif rule.action == AutomationRule.Action.SET_FOLLOW_UP:
            schedule_follow_up(lead, rule)
        applied.append(rule.pk)
    return applied


def schedule_follow_up(lead, rule):
    lead.next_contact_at = timezone.now() + timedelta(days=rule.follow_up_days)
    lead.save(update_fields=["next_contact_at", "updated_at"])
    when = timezone.localtime(lead.next_contact_at).strftime("%Y-%m-%d %H:%M")
    log_activity(lead, Activity.Type.FOLLOW_UP, f"Follow-up scheduled for {when} by rule '{rule.name}'")


def notification_recipients(lead, rule):
    if rule and rule.recipients.strip():
        return [r.strip() for r in rule.recipients.split(",") if r.strip()]
    if lead.owner and lead.owner.email:
        return [lead.owner.email]
    return list(settings.LEAD_NOTIFY_EMAILS)


def queue_notification(lead, rule, trigger):
    log = TaskLog.objects.create(
        kind=TaskLog.Kind.NOTIFY_EMAIL,
        lead=lead,
        rule=rule,
        max_attempts=settings.TASK_MAX_ATTEMPTS,
        payload={"trigger": trigger, "recipients": notification_recipients(lead, rule)},
    )
    enqueue(log)
    return log


def enqueue(log, countdown=None):
    """Send the job to Celery once the surrounding transaction (if any) has committed."""
    from .tasks import run_task_log

    def send():
        try:
            run_task_log.apply_async(args=[log.pk], countdown=countdown)
        except Exception as exc:  # broker down: keep the job visible as failed, retryable by hand
            logger.exception("Could not queue task %s", log.pk)
            TaskLog.objects.filter(pk=log.pk).update(
                status=TaskLog.Status.FAILED,
                error=f"Could not queue the job: {exc}",
                finished_at=timezone.now(),
            )

    transaction.on_commit(send)


def retry(log):
    """Manual retry of a failed job from the task journal: gives it a fresh set of attempts."""
    log.status = TaskLog.Status.PENDING
    log.attempts = 0
    log.error = ""
    log.started_at = None
    log.finished_at = None
    log.save()
    enqueue(log)
    return log
