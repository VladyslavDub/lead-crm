import pytest
from django.core.management import call_command

from leads.models import Lead
from users.models import User

pytestmark = pytest.mark.django_db


def test_seed_demo_is_repeatable_and_keeps_real_users():
    real = User.objects.create_user("real@company.example.com", "pass12345!")

    call_command("seed_demo", "--reset", leads=20)
    call_command("seed_demo", "--reset", leads=20)

    assert Lead.objects.count() == 20
    assert User.objects.filter(pk=real.pk).exists()
    assert all(lead.email.endswith("@example.com") for lead in Lead.objects.exclude(email=""))
    assert all(lead.activities.exists() for lead in Lead.objects.all())
