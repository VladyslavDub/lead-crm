import pytest
from rest_framework.test import APIClient

from users.models import User
from users.views import DEMO_LOGINS

pytestmark = pytest.mark.django_db


def test_login_me_logout(manager):
    client = APIClient()
    response = client.post("/api/auth/login/", {"email": "MANAGER@test.example.com", "password": "pass12345!"}, format="json")
    assert response.status_code == 200
    assert response.data["role"] == "manager"
    assert client.get("/api/auth/me/").data["email"] == manager.email
    assert client.post("/api/auth/logout/").status_code == 204
    assert client.get("/api/auth/me/").status_code == 403


def test_wrong_password(manager):
    response = APIClient().post("/api/auth/login/", {"email": manager.email, "password": "nope"}, format="json")
    assert response.status_code == 400


def test_demo_login_disabled_by_default():
    client = APIClient()
    assert client.get("/api/auth/demo-login/").data["enabled"] is False
    assert client.post("/api/auth/demo-login/", {"role": "admin"}, format="json").status_code == 404


def test_demo_login_when_enabled(settings):
    settings.DEMO_MODE = True
    User.objects.create_user(DEMO_LOGINS["manager"], "x-pass-123!")
    response = APIClient().post("/api/auth/demo-login/", {"role": "manager"}, format="json")
    assert response.status_code == 200
    assert response.data["email"] == DEMO_LOGINS["manager"]


def test_team_list(api, admin_user, manager):
    emails = {u["email"] for u in api.get("/api/team/").data}
    assert emails == {admin_user.email, manager.email}
