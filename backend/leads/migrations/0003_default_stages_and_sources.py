from django.db import migrations

STAGES = [
    # (slug, name, order, is_won, is_lost)
    ("new", "New", 10, False, False),
    ("contacted", "Contacted", 20, False, False),
    ("qualified", "Qualified", 30, False, False),
    ("won", "Won", 40, True, False),
    ("lost", "Lost", 50, False, True),
]

SOURCES = [
    ("website", "Website form"),
    ("api", "API"),
    ("webhook", "Webhook"),
    ("csv", "CSV import"),
    ("referral", "Referral"),
    ("manual", "Manual entry"),
]


def create_defaults(apps, schema_editor):
    PipelineStage = apps.get_model("leads", "PipelineStage")
    LeadSource = apps.get_model("leads", "LeadSource")
    for slug, name, order, is_won, is_lost in STAGES:
        PipelineStage.objects.get_or_create(
            slug=slug,
            defaults={"name": name, "order": order, "is_won": is_won, "is_lost": is_lost},
        )
    for slug, name in SOURCES:
        LeadSource.objects.get_or_create(slug=slug, defaults={"name": name})


class Migration(migrations.Migration):
    dependencies = [
        ("leads", "0002_initial"),
    ]

    operations = [
        migrations.RunPython(create_defaults, migrations.RunPython.noop),
    ]
