"""Lead business logic: deduplication, intake from any channel, history entries.

Deduplication rule (the same for the manual form, API, webhook and CSV import):
  1. Email (case-insensitive) is the primary key.
  2. When the incoming lead has no email, the phone number (digits only) is used.
  3. A duplicate never creates a second lead and never overwrites existing data.
     Only empty fields of the existing lead are filled in (phone, company),
     and a "duplicate submission" entry with the incoming data is added to its history.
"""

import re
from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Activity, Lead, LeadSource, PipelineStage

PHONE_DIGITS_MIN = 7


def normalize_email(value):
    return (value or "").strip().lower()


def normalize_phone(value):
    digits = re.sub(r"\D", "", value or "")
    return digits if len(digits) >= PHONE_DIGITS_MIN else ""


def find_duplicate(email="", phone=""):
    """Return the existing lead that matches by email, else by phone (when no email), else None."""
    email = normalize_email(email)
    if email:
        return Lead.objects.filter(email__iexact=email).first()
    phone_key = normalize_phone(phone)
    if phone_key:
        return Lead.objects.filter(phone_normalized=phone_key).order_by("created_at").first()
    return None


def log_activity(lead, type_, message, actor=None, **meta):
    return Activity.objects.create(lead=lead, type=type_, message=message, actor=actor, meta=meta)


@dataclass
class IntakeResult:
    lead: Lead
    created: bool
    filled_fields: list


def ingest_lead(data, source=None, actor=None, channel="manual", run_automations=True):
    """Create a lead or, if it is a duplicate, attach the submission to the existing one.

    `data` holds name, email, phone, company, notes (already validated).
    Returns IntakeResult(lead, created, filled_fields).
    """
    email = normalize_email(data.get("email"))
    phone = (data.get("phone") or "").strip()
    if isinstance(source, str):
        source = LeadSource.objects.filter(slug=source).first()

    with transaction.atomic():
        existing = _lock_duplicate(email, phone)
        if existing is None:
            try:
                # Savepoint: a concurrent insert of the same email must not break the outer transaction.
                with transaction.atomic():
                    lead = Lead.objects.create(
                        name=data.get("name", "").strip(),
                        email=email,
                        phone=phone,
                        phone_normalized=normalize_phone(phone),
                        company=(data.get("company") or "").strip(),
                        notes=(data.get("notes") or "").strip(),
                        source=source,
                        owner=data.get("owner"),
                        stage=data.get("stage") or PipelineStage.default(),
                    )
            except IntegrityError:
                # Lost a race with a parallel request for the same email: treat as a duplicate.
                existing = _lock_duplicate(email, phone)
                if existing is None:
                    raise
            else:
                log_activity(
                    lead,
                    Activity.Type.CREATED,
                    f"Lead created via {channel}" + (f" (source: {source.name})" if source else ""),
                    actor=actor,
                    channel=channel,
                )
                if run_automations:
                    from automation.services import dispatch

                    transaction.on_commit(lambda: dispatch("lead_created", lead.pk))
                return IntakeResult(lead, True, [])

        filled = _fill_empty_fields(existing, email=email, phone=phone, company=data.get("company"))
        log_activity(
            existing,
            Activity.Type.DUPLICATE,
            f"Repeated submission via {channel}"
            + (f"; filled empty fields: {', '.join(filled)}" if filled else "; existing data kept"),
            actor=actor,
            channel=channel,
            source=source.slug if source else None,
            submitted={
                k: (data.get(k) or "") for k in ("name", "email", "phone", "company", "notes")
            },
        )
        return IntakeResult(existing, False, filled)


def _lock_duplicate(email, phone):
    lead = find_duplicate(email, phone)
    if lead is None:
        return None
    return Lead.objects.select_for_update().get(pk=lead.pk)


def _fill_empty_fields(lead, email="", phone="", company=""):
    filled = []
    if email and not lead.email and not Lead.objects.filter(email__iexact=email).exists():
        lead.email = email
        filled.append("email")
    if phone and not lead.phone:
        lead.phone = phone.strip()
        lead.phone_normalized = normalize_phone(phone)
        filled.append("phone")
    company = (company or "").strip()
    if company and not lead.company:
        lead.company = company
        filled.append("company")
    if filled:
        lead.save()
    return filled


def record_changes(lead, before, actor=None):
    """Write history entries for stage/owner/next-contact changes made through the API.

    `before` is a dict with the old stage, owner and next_contact_at.
    """
    if before["stage"] != lead.stage_id:
        old = PipelineStage.objects.filter(pk=before["stage"]).first()
        log_activity(
            lead,
            Activity.Type.STAGE_CHANGED,
            f"Stage: {old.name if old else '-'} -> {lead.stage.name}",
            actor=actor,
            old=old.slug if old else None,
            new=lead.stage.slug,
        )
        from automation.services import dispatch

        stage_id = lead.stage_id
        transaction.on_commit(lambda: dispatch("stage_changed", lead.pk, stage_id=stage_id))
    if before["owner"] != lead.owner_id:
        owner = lead.owner.display_name if lead.owner else "nobody"
        log_activity(lead, Activity.Type.ASSIGNED, f"Assigned to {owner}", actor=actor)
    if before["next_contact_at"] != lead.next_contact_at:
        when = (
            timezone.localtime(lead.next_contact_at).strftime("%Y-%m-%d %H:%M")
            if lead.next_contact_at
            else "none"
        )
        log_activity(lead, Activity.Type.FOLLOW_UP, f"Next contact: {when}", actor=actor)
