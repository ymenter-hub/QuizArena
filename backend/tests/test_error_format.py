"""The error body, as the frontend receives it (JSON on the wire), not as a Python object.

Contract: docs/API_CONTRACT.md, section 1, "Error body (every non-2xx)".
"""

import pytest
from rest_framework.exceptions import APIException
from rest_framework.test import APIClient

from apps.attempts.services import start_attempt
from apps.attempts.tests.factories import api_for, make_quiz, make_user
from apps.quizzes.models import QuizStatus
from config.exceptions import api_exception_handler

REGISTER = "/api/auth/register/"
LOGIN = "/api/auth/login/"
REFRESH = "/api/auth/refresh/"
ME = "/api/auth/me/"


def assert_error(response, status_code, code):
    body = response.json()
    assert response.status_code == status_code
    assert body["code"] == code
    assert isinstance(body["detail"], str) and body["detail"]
    return body


# --- 401 ----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_no_token_is_401_not_authenticated():
    body = assert_error(APIClient().get(ME), 401, "not_authenticated")
    assert set(body) == {"code", "detail"}  # `errors` only exists for validation_error


@pytest.mark.django_db
def test_a_garbage_access_token_is_401_not_authenticated():
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")
    assert_error(client.get(ME), 401, "not_authenticated")


@pytest.mark.django_db
def test_wrong_credentials_are_401_invalid_credentials():
    response = APIClient().post(LOGIN, {"username": "x", "password": "y"}, format="json")
    assert_error(response, 401, "invalid_credentials")


@pytest.mark.django_db
def test_a_bad_refresh_token_is_401_token_invalid():
    response = APIClient().post(REFRESH, {"refresh": "garbage"}, format="json")
    assert_error(response, 401, "token_invalid")


# --- 403 and 404 --------------------------------------------------------------------------


@pytest.mark.django_db
def test_wrong_role_is_403_permission_denied():
    quiz, teacher = make_quiz(), make_user("tina", role="TEACHER")
    response = api_for(teacher).post(f"/api/quizzes/{quiz.id}/attempts/")
    assert_error(response, 403, "permission_denied")


@pytest.mark.django_db
def test_wrong_invite_code_is_403_invalid_invite_code(settings):
    settings.TEACHER_INVITE_CODE = "open-sesame"
    body = {"username": "t", "email": "t@example.com", "password": "S3cret-pass-123"}
    response = APIClient().post(REGISTER, {**body, "role": "TEACHER"}, format="json")
    assert_error(response, 403, "invalid_invite_code")


@pytest.mark.django_db
def test_an_unknown_resource_is_404_not_found():
    response = api_for(make_user("sam")).post("/api/quizzes/999999/attempts/")
    assert_error(response, 404, "not_found")


@pytest.mark.django_db
def test_an_unknown_url_is_a_json_404_too():
    assert_error(APIClient().get("/api/nothing-here/"), 404, "not_found")


# --- 400 ----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_field_errors_are_400_validation_error_with_errors():
    response = APIClient().post(REGISTER, {"username": "lea"}, format="json")
    body = assert_error(response, 400, "validation_error")
    assert set(body["errors"]) == {"email", "password"}
    assert all(isinstance(messages, list) for messages in body["errors"].values())


@pytest.mark.django_db
def test_a_bad_submit_body_keeps_its_messages_under_errors():
    quiz, student = make_quiz(), make_user("sam")
    attempt, _ = start_attempt(student, quiz.id)
    response = api_for(student).post(
        f"/api/attempts/{attempt.id}/submit/", {"answers": "nope"}, format="json"
    )
    body = assert_error(response, 400, "validation_error")
    assert body["errors"] == {"answers": ["A list of answers is required."]}


@pytest.mark.django_db
def test_broken_json_is_400_parse_error():
    response = APIClient().post(LOGIN, "{not json", content_type="application/json")
    assert_error(response, 400, "parse_error")


# --- 405, 409 -----------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_wrong_method_is_405_method_not_allowed():
    assert_error(APIClient().get(LOGIN), 405, "method_not_allowed")


@pytest.mark.django_db
def test_a_closed_quiz_is_409_quiz_not_open():
    quiz = make_quiz(status=QuizStatus.CLOSED)
    response = api_for(make_user("sam")).post(f"/api/quizzes/{quiz.id}/attempts/")
    assert_error(response, 409, "quiz_not_open")


# --- 500 ----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_crash_is_a_json_500_without_a_stack_trace(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr("apps.attempts.views.start_attempt", boom)
    quiz = make_quiz()
    client = api_for(make_user("sam"))
    client.raise_request_exception = False  # let Django build the 500 page, as in production
    response = client.post(f"/api/quizzes/{quiz.id}/attempts/")

    body = assert_error(response, 500, "server_error")
    assert "secret internal detail" not in response.content.decode()
    assert set(body) == {"code", "detail"}


# --- an exception that carries details of its own ------------------------------------------


class PublishBlocked(APIException):
    """The shape ticket BE18 will use for publish_blocked."""

    status_code = 400
    default_code = "publish_blocked"
    default_detail = "The quiz cannot be published."

    def __init__(self, problems):
        super().__init__()
        self.errors = {"problems": problems}


def test_an_exception_with_an_errors_attribute_sends_it_as_is():
    problem = {"code": "not_enough_questions", "difficulty": "HARD", "needed": 3, "available": 1}
    response = api_exception_handler(PublishBlocked([problem]), {})
    assert response.status_code == 400
    assert response.data == {
        "code": "publish_blocked",
        "detail": "The quiz cannot be published.",
        "errors": {"problems": [problem]},
    }
