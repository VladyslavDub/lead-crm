"""Celery tasks. Each task works through a TaskLog row, so every run is visible in the journal."""

import logging
import time

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from leads.models import Activity
from leads.services import log_activity

from .models import TaskLog

logger = logging.getLogger(__name__)


@shared_task(acks_late=True)
def run_task_log(log_id):
    log = TaskLog.objects.select_related("lead", "rule").filter(pk=log_id).first()
    if log is None or log.status in (TaskLog.Status.SUCCESS, TaskLog.Status.RUNNING):
        return  # already done, or a duplicate delivery of the same job
    handler = HANDLERS[log.kind]

    log.status = TaskLog.Status.RUNNING
    log.attempts += 1
    log.started_at = timezone.now()
    log.finished_at = None
    log.save(update_fields=["status", "attempts", "started_at", "finished_at"])
    started = time.monotonic()
    try:
        result = handler(log)
    except Exception as exc:
        logger.warning("Task %s (%s) attempt %s failed: %s", log.pk, log.kind, log.attempts, exc)
        log.error = f"{type(exc).__name__}: {exc}"
        log.finished_at = timezone.now()
        if log.attempts < log.max_attempts:
            log.status = TaskLog.Status.RETRYING
            log.save(update_fields=["status", "error", "finished_at"])
            from .services import enqueue

            # Exponential backoff: 10s, 20s, 40s... (ignored when tasks run eagerly).
            enqueue(log, countdown=settings.TASK_RETRY_BASE_SECONDS * 2 ** (log.attempts - 1))
        else:
            log.status = TaskLog.Status.FAILED
            log.save(update_fields=["status", "error", "finished_at"])
            if log.kind == TaskLog.Kind.CSV_IMPORT:
                from leads.imports import mark_failed

                mark_failed(log.payload["import_id"], log.error)
        return
    log.status = TaskLog.Status.SUCCESS
    log.error = ""
    log.result = result or ""
    log.finished_at = timezone.now()
    log.save(update_fields=["status", "error", "result", "finished_at"])
    logger.info("Task %s (%s) done in %.0f ms", log.pk, log.kind, (time.monotonic() - started) * 1000)


def notify_email(log):
    lead = log.lead
    if lead is None:
        raise ValueError("Lead no longer exists")
    recipients = log.payload.get("recipients") or list(settings.LEAD_NOTIFY_EMAILS)
    trigger = log.payload.get("trigger", "lead_created")
    if trigger == "stage_changed":
        subject = f"Lead moved to {lead.stage.name}: {lead.name}"
    else:
        subject = f"New lead: {lead.name}" + (f" ({lead.company})" if lead.company else "")
    body = "\n".join(
        [
            f"Name: {lead.name}",
            f"Email: {lead.email or '-'}",
            f"Phone: {lead.phone or '-'}",
            f"Company: {lead.company or '-'}",
            f"Source: {lead.source.name if lead.source else '-'}",
            f"Stage: {lead.stage.name}",
            "",
            lead.notes or "",
        ]
    )
    send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, recipients, fail_silently=False)
    log_activity(
        lead,
        Activity.Type.NOTIFICATION,
        f"Email notification sent to {', '.join(recipients)}",
        task_log=log.pk,
    )
    return f"Sent to {', '.join(recipients)}"


def csv_import(log):
    from leads.imports import run_import

    lead_import = run_import(log.payload["import_id"])
    return f"Created {lead_import.created_count}, skipped {lead_import.skipped_count} duplicates"


HANDLERS = {
    TaskLog.Kind.NOTIFY_EMAIL: notify_email,
    TaskLog.Kind.CSV_IMPORT: csv_import,
}
