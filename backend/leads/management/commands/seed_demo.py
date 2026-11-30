"""Fills the database with fictional demo data (names, companies, example.com emails).

    python manage.py seed_demo           # add demo data if it is not there yet
    python manage.py seed_demo --reset   # wipe CRM data and recreate it (real user accounts are kept)
"""

import random
import uuid
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from automation.models import AutomationRule, TaskLog
from integrations.models import WebhookEvent
from leads.models import Activity, Lead, LeadImport, LeadSource, PipelineStage
from leads.services import normalize_phone
from users.models import User
from users.views import DEMO_LOGINS

DEMO_PASSWORD = "demo-pass-2026"

TEAM = [
    (DEMO_LOGINS["admin"], "Alex", "Morgan", User.Role.ADMIN),
    (DEMO_LOGINS["manager"], "Dana", "Brooks", User.Role.MANAGER),
    ("sam@demo.example.com", "Sam", "Rivera", User.Role.MANAGER),
]

FIRST = ["Olivia", "Liam", "Emma", "Noah", "Ava", "Lucas", "Mia", "Ethan", "Sofia", "Leo", "Chloe",
         "Mason", "Isla", "Henry", "Zoe", "Jack", "Grace", "Owen", "Ruby", "Adam", "Nora", "Felix"]
LAST = ["Walker", "Bennett", "Hayes", "Carter", "Foster", "Reed", "Price", "Ellis", "Graham", "Shaw",
        "Hughes", "Palmer", "Wells", "Barker", "Lane", "Fisher", "Hunt", "Cole", "Porter", "Webb"]
COMPANIES = ["Northwind Studio", "Bluepeak Labs", "Acme Dental", "Greenleaf Cafe", "Orbit Logistics",
             "Brightside Realty", "Pixel & Pine", "Summit Fitness", "Harbor Legal", "Copperline Auto",
             "Maple Street Bakery", "Nimbus Analytics", "Lumen Clinic", "Atlas Travel", "Foxglove Florals", ""]
REQUESTS = [
    "Looking for a quote on a new website.",
    "We need a CRM integration with our booking system.",
    "Interested in monthly SEO support.",
    "Can you help automate our lead follow-ups?",
    "Need a landing page for a product launch next month.",
    "Please call me back about pricing.",
    "Want to migrate our online store.",
    "",
]
NOTES = [
    "Called, left a voicemail.",
    "Sent the pricing deck by email.",
    "Budget confirmed: around $4k.",
    "Decision maker is the co-founder; meeting next week.",
    "Asked for two references from similar projects.",
    "Prefers communication by email only.",
    "Competitor quote is lower; we offered a phased plan.",
]
# Rough stage distribution of the demo pipeline.
STAGE_WEIGHTS = {"new": 30, "contacted": 22, "qualified": 16, "won": 12, "lost": 10}
SOURCE_WEIGHTS = {"website": 35, "webhook": 15, "api": 10, "referral": 15, "csv": 15, "manual": 10}


class Command(BaseCommand):
    help = "Create fictional demo data for the Lead CRM."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete CRM data and recreate it.")
        parser.add_argument("--leads", type=int, default=56)

    @transaction.atomic
    def handle(self, *args, **options):
        if options["reset"]:
            self.wipe()
        elif Lead.objects.exists():
            self.stdout.write("Demo data already present; use --reset to recreate.")
            return
        rng = random.Random(2026)
        team = self.create_team()
        rules = self.create_rules()
        self.create_leads(rng, team, rules, options["leads"])
        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready: {Lead.objects.count()} leads. Logins: "
            + ", ".join(f"{email} / {DEMO_PASSWORD}" for email, *_ in TEAM[:2])
        ))

    def wipe(self):
        WebhookEvent.objects.all().delete()
        TaskLog.objects.all().delete()
        LeadImport.objects.all().delete()
        Activity.objects.all().delete()
        Lead.objects.all().delete()
        AutomationRule.objects.all().delete()
        User.objects.filter(email__in=[t[0] for t in TEAM]).delete()

    def create_team(self):
        team = []
        for email, first, last, role in TEAM:
            user, _ = User.objects.get_or_create(
                email=email, defaults={"first_name": first, "last_name": last, "role": role}
            )
            user.set_password(DEMO_PASSWORD)
            user.save()
            team.append(user)
        return team

    def create_rules(self):
        stages = {s.slug: s for s in PipelineStage.objects.all()}
        sources = {s.slug: s for s in LeadSource.objects.all()}
        return {
            "notify": AutomationRule.objects.create(
                name="Email the sales inbox about every new lead",
                trigger=AutomationRule.Trigger.LEAD_CREATED,
                action=AutomationRule.Action.SEND_EMAIL,
                recipients="sales@example.com",
            ),
            "follow_up": AutomationRule.objects.create(
                name="Website leads: call back within 1 day",
                trigger=AutomationRule.Trigger.LEAD_CREATED,
                action=AutomationRule.Action.SET_FOLLOW_UP,
                source=sources.get("website"),
                follow_up_days=1,
            ),
            "won": AutomationRule.objects.create(
                name="Tell the owner when a deal is won",
                trigger=AutomationRule.Trigger.STAGE_CHANGED,
                action=AutomationRule.Action.SEND_EMAIL,
                stage=stages.get("won"),
            ),
        }

    def create_leads(self, rng, team, rules, count):
        stages = {s.slug: s for s in PipelineStage.objects.all()}
        order = list(stages)
        sources = {s.slug: s for s in LeadSource.objects.all()}
        now = timezone.now()
        used = set()

        for i in range(count):
            first, last = rng.choice(FIRST), rng.choice(LAST)
            while (first, last) in used:
                first, last = rng.choice(FIRST), rng.choice(LAST)
            used.add((first, last))
            stage = stages[rng.choices(list(STAGE_WEIGHTS), weights=STAGE_WEIGHTS.values())[0]]
            source = sources[rng.choices(list(SOURCE_WEIGHTS), weights=SOURCE_WEIGHTS.values())[0]]
            # Newer leads are more often still "new".
            age_days = rng.randint(0, 6) if stage.slug == "new" else rng.randint(3, 50)
            created = now - timedelta(days=age_days, hours=rng.randint(0, 9), minutes=rng.randint(0, 59))
            company = rng.choice(COMPANIES)
            has_email = i % 9 != 4
            phone = f"+1 555 01{rng.randint(10, 99)} {rng.randint(1000, 9999)}"
            owner = None if (stage.slug == "new" and rng.random() < 0.5) else rng.choice(team)
            next_contact = None
            if not stage.is_closed and rng.random() < 0.6:
                next_contact = now + timedelta(days=rng.randint(-3, 6), hours=rng.randint(-4, 4))

            lead = Lead.objects.create(
                name=f"{first} {last}",
                email=f"{first}.{last}@example.com".lower() if has_email else "",
                phone=phone,
                phone_normalized=normalize_phone(phone),
                company=company,
                stage=stage,
                source=source,
                owner=owner,
                notes=rng.choice(REQUESTS),
                next_contact_at=next_contact,
            )
            Lead.objects.filter(pk=lead.pk).update(created_at=created, updated_at=created)
            self.history(rng, lead, created, stages, order, team, rules, source)

    def history(self, rng, lead, created, stages, order, team, rules, source):
        now = timezone.now()
        entries = [(created, Activity.Type.CREATED, f"Lead created via {source.slug} (source: {source.name})", None, {})]
        t = created

        def step(minutes_min, minutes_max):
            nonlocal t
            t = min(t + timedelta(minutes=rng.randint(minutes_min, minutes_max)), now)
            return t

        if source.slug in ("website", "webhook", "api"):
            ok = rng.random() > 0.06
            task = TaskLog.objects.create(
                kind=TaskLog.Kind.NOTIFY_EMAIL,
                lead=lead,
                rule=rules["notify"],
                status=TaskLog.Status.SUCCESS if ok else TaskLog.Status.FAILED,
                attempts=1 if ok else 3,
                max_attempts=3,
                payload={"trigger": "lead_created", "recipients": ["sales@example.com"]},
                result="Sent to sales@example.com" if ok else "",
                error="" if ok else "SMTPServerDisconnected: Connection unexpectedly closed",
            )
            started = created + timedelta(seconds=1)
            TaskLog.objects.filter(pk=task.pk).update(
                created_at=created, started_at=started,
                finished_at=started + timedelta(milliseconds=rng.randint(180, 1400)),
            )
            if ok:
                entries.append((step(0, 1), Activity.Type.NOTIFICATION, "Email notification sent to sales@example.com", None, {}))
            if source.slug == "webhook":
                event = WebhookEvent.objects.create(
                    provider="website-form",
                    idempotency_key=str(uuid.UUID(int=rng.getrandbits(128))),
                    payload={"name": lead.name, "email": lead.email, "phone": lead.phone,
                             "company": lead.company, "message": lead.notes},
                    status=WebhookEvent.Status.PROCESSED,
                    response_status=201,
                    response_body={"status": "created", "lead_id": lead.pk},
                    lead=lead,
                )
                WebhookEvent.objects.filter(pk=event.pk).update(created_at=created)

        if lead.owner:
            entries.append((step(5, 120), Activity.Type.ASSIGNED, f"Assigned to {lead.owner.display_name}", team[0], {}))

        target = order.index(lead.stage.slug)
        path = order[: min(target, 3)] + ([lead.stage.slug] if lead.stage.is_closed else [order[target]])
        previous = "new"
        actor = lead.owner or team[1]
        for slug in path[1:]:
            if slug == previous:
                continue
            entries.append((step(60, 60 * 30), Activity.Type.STAGE_CHANGED,
                            f"Stage: {stages[previous].name} -> {stages[slug].name}", actor,
                            {"old": previous, "new": slug}))
            if rng.random() < 0.7:
                entries.append((step(1, 30), Activity.Type.NOTE, rng.choice(NOTES), actor, {}))
            previous = slug

        if rng.random() < 0.12 and lead.email:
            entries.append((step(60, 60 * 48), Activity.Type.DUPLICATE,
                            "Repeated submission via webhook; existing data kept", None,
                            {"channel": "webhook", "submitted": {"name": lead.name, "email": lead.email,
                                                                  "notes": "Following up on my request"}}))
        if lead.next_contact_at:
            when = timezone.localtime(lead.next_contact_at).strftime("%Y-%m-%d %H:%M")
            entries.append((step(1, 20), Activity.Type.FOLLOW_UP, f"Next contact: {when}", actor, {}))

        for when, type_, message, who, meta in entries:
            activity = Activity.objects.create(lead=lead, type=type_, message=message, actor=who, meta=meta)
            Activity.objects.filter(pk=activity.pk).update(created_at=when)
        Lead.objects.filter(pk=lead.pk).update(updated_at=entries[-1][0])
