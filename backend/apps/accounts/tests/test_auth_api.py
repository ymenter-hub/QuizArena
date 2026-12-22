import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from rest_framework.test import APIClient

from apps.accounts.permissions import IsStudent, IsTeacher
from apps.accounts.services import is_invite_code_valid

User = get_user_model()

REGISTER = "/api/auth/register/"
LOGIN = "/api/auth/login/"
REFRESH = "/api/auth/refresh/"
ME = "/api/auth/me/"
PASSWORD = "S3cret-pass-123"


class FakeRequest:
    def __init__(self, user):
        self.user = user


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def invite(settings):
    settings.TEACHER_INVITE_CODE = "open-sesame"
    return "open-sesame"


@pytest.fixture
def student(db):
    return User.objects.create_user(username="sam", email="sam@example.com", password=PASSWORD)


def error_code(response):
    return response.json()["code"]


def register_body(**overrides):
    body = {"username": "lea", "email": "lea@example.com", "password": PASSWORD}
    body.update(overrides)
    return body


def login_tokens(client, username="sam"):
    response = client.post(LOGIN, {"username": username, "password": PASSWORD}, format="json")
    return response.data


# --- pure rule: no database ---------------------------------------------------------------


def test_invite_code_must_match_exactly():
    assert is_invite_code_valid("open-sesame", "open-sesame") is True
    assert is_invite_code_valid("open-sesame ", "open-sesame") is False
    assert is_invite_code_valid("OPEN-SESAME", "open-sesame") is False


def test_invite_code_is_refused_when_missing_or_when_none_is_configured():
    assert is_invite_code_valid(None, "open-sesame") is False
    assert is_invite_code_valid("", "open-sesame") is False
    assert is_invite_code_valid(12345, "12345") is False
    # empty == empty must NOT open the door
    assert is_invite_code_valid("", "") is False


def test_role_permissions():
    teacher = User(username="t", role=User.Role.TEACHER)
    learner = User(username="s", role=User.Role.STUDENT)
    assert IsTeacher().has_permission(FakeRequest(teacher), None) is True
    assert IsTeacher().has_permission(FakeRequest(learner), None) is False
    assert IsStudent().has_permission(FakeRequest(learner), None) is True
    assert IsStudent().has_permission(FakeRequest(teacher), None) is False
    assert IsTeacher().has_permission(FakeRequest(AnonymousUser()), None) is False


# --- register -----------------------------------------------------------------------------


@pytest.mark.django_db
def test_register_student_without_code(client):
    response = client.post(REGISTER, register_body(role="STUDENT"), format="json")
    assert response.status_code == 201
    assert set(response.data) == {"id", "username", "email", "role"}
    assert response.data["role"] == "STUDENT"
    user = User.objects.get(username="lea")
    assert user.password.startswith("argon2$")


@pytest.mark.django_db
def test_register_without_role_gives_a_student(client):
    response = client.post(REGISTER, register_body(), format="json")
    assert response.status_code == 201
    assert response.data["role"] == "STUDENT"


@pytest.mark.django_db
def test_register_teacher_with_the_right_code(client, invite):
    body = register_body(role="TEACHER", invite_code=invite)
    response = client.post(REGISTER, body, format="json")
    assert response.status_code == 201
    assert response.data["role"] == "TEACHER"


@pytest.mark.django_db
@pytest.mark.parametrize("extra", [{"invite_code": "wrong"}, {}, {"invite_code": ""}])
def test_register_teacher_with_wrong_or_missing_code_is_403(client, invite, extra):
    response = client.post(REGISTER, register_body(role="TEACHER", **extra), format="json")
    assert response.status_code == 403
    assert error_code(response) == "invalid_invite_code"
    assert not User.objects.filter(username="lea").exists()


@pytest.mark.django_db
def test_nobody_becomes_teacher_when_no_code_is_configured(client, settings):
    settings.TEACHER_INVITE_CODE = ""
    body = register_body(role="TEACHER", invite_code="")
    assert client.post(REGISTER, body, format="json").status_code == 403


@pytest.mark.django_db
def test_wrong_invite_code_beats_a_bad_body(client, invite):
    # 403 comes before 400 in the contract's order of checks
    body = register_body(role="TEACHER", invite_code="wrong", password="123")
    assert client.post(REGISTER, body, format="json").status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("password", ["short1", "password", "12345678"])
def test_register_refuses_weak_passwords(client, password):
    response = client.post(REGISTER, register_body(password=password), format="json")
    assert response.status_code == 400
    assert "password" in response.json()["errors"]


@pytest.mark.django_db
def test_register_refuses_a_duplicate_username(client, student):
    response = client.post(REGISTER, register_body(username="sam"), format="json")
    assert response.status_code == 400
    assert "username" in response.json()["errors"]


@pytest.mark.django_db
def test_register_requires_a_valid_email(client):
    response = client.post(REGISTER, register_body(email="not-an-email"), format="json")
    assert response.status_code == 400
    assert "email" in response.json()["errors"]


@pytest.mark.django_db
def test_register_refuses_an_unknown_role(client):
    response = client.post(REGISTER, register_body(role="ADMIN"), format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_register_with_a_json_list_body_is_400_not_500(client):
    assert client.post(REGISTER, [1, 2], format="json").status_code == 400


# --- login --------------------------------------------------------------------------------


def test_login_returns_tokens_and_the_user(client, student):
    response = client.post(LOGIN, {"username": "sam", "password": PASSWORD}, format="json")
    assert response.status_code == 200
    assert response.data["access"] and response.data["refresh"]
    assert response.data["user"] == {
        "id": student.id,
        "username": "sam",
        "email": "sam@example.com",
        "role": "STUDENT",
    }


@pytest.mark.parametrize(
    "credentials",
    [
        {"username": "sam", "password": "wrong-password"},
        {"username": "nobody", "password": PASSWORD},
    ],
)
def test_login_with_bad_credentials_is_401(client, student, credentials):
    response = client.post(LOGIN, credentials, format="json")
    assert response.status_code == 401
    assert error_code(response) == "invalid_credentials"


def test_login_ignores_a_garbage_authorization_header(client, student):
    client.credentials(HTTP_AUTHORIZATION="Bearer garbage")
    response = client.post(LOGIN, {"username": "sam", "password": PASSWORD}, format="json")
    assert response.status_code == 200


# --- refresh ------------------------------------------------------------------------------


def test_refresh_gives_a_new_access_token(client, student):
    tokens = login_tokens(client)
    response = client.post(REFRESH, {"refresh": tokens["refresh"]}, format="json")
    assert response.status_code == 200
    assert response.data["access"]


def test_refresh_with_garbage_is_401_token_invalid(client, student):
    response = client.post(REFRESH, {"refresh": "garbage"}, format="json")
    assert response.status_code == 401
    assert error_code(response) == "token_invalid"


def test_an_access_token_cannot_be_used_as_refresh_token(client, student):
    tokens = login_tokens(client)
    response = client.post(REFRESH, {"refresh": tokens["access"]}, format="json")
    assert response.status_code == 401


# --- me -----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_me_needs_a_token(client):
    response = client.get(ME)
    assert response.status_code == 401
    assert error_code(response) == "not_authenticated"


def test_me_returns_the_current_user(client, student):
    tokens = login_tokens(client)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    response = client.get(ME)
    assert response.status_code == 200
    assert response.data["username"] == "sam"
    assert "password" not in response.data


@pytest.mark.django_db
def test_me_with_a_garbage_token_is_401(client):
    client.credentials(HTTP_AUTHORIZATION="Bearer garbage")
    assert client.get(ME).status_code == 401
