from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.attempts.models import Attempt
from apps.quizzes import services
from apps.quizzes.exceptions import QuizLocked
from apps.quizzes.models import Question, Quiz, QuizDrawRule, QuizStatus

from .factories import add_question, api_for, make_quiz, make_user, quiz_body

LIST = "/api/quizzes/"


def detail(quiz):
    return f"/api/quizzes/{quiz.id}/"


@pytest.fixture
def teacher(db):
    return make_user("teacher")


@pytest.fixture
def student(db):
    return make_user("sam", "STUDENT")


# --- who may do what ----------------------------------------------------------------------


@pytest.mark.django_db
def test_anonymous_is_401_everywhere():
    quiz = make_quiz(make_user("teacher"))
    client = APIClient()
    assert client.get(LIST).status_code == 401
    assert client.post(LIST, quiz_body(), format="json").status_code == 401
    assert client.get(detail(quiz)).status_code == 401
    assert client.patch(detail(quiz), {}, format="json").status_code == 401
    assert client.delete(detail(quiz)).status_code == 401
    assert client.get(LIST).json()["code"] == "not_authenticated"


def test_a_student_cannot_create_edit_or_delete(student, teacher):
    quiz = make_quiz(teacher, status=QuizStatus.PUBLISHED)
    client = api_for(student)
    for response in (
        client.post(LIST, quiz_body(), format="json"),
        client.patch(detail(quiz), {"title": "x"}, format="json"),
        client.delete(detail(quiz)),
    ):
        assert response.status_code == 403
        assert response.json()["code"] == "permission_denied"


def test_put_is_not_allowed(teacher):
    quiz = make_quiz(teacher)
    response = api_for(teacher).put(detail(quiz), quiz_body(), format="json")
    assert (response.status_code, response.json()["code"]) == (405, "method_not_allowed")


# --- create -------------------------------------------------------------------------------


def test_a_teacher_creates_a_draft_quiz(teacher):
    response = api_for(teacher).post(LIST, quiz_body(), format="json")

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {
        "id", "title", "description", "status", "duration_seconds", "points_correct",
        "points_wrong", "max_attempts", "draw", "questions_per_attempt", "max_score",
        "owner", "created_at", "pool",
    }  # fmt: skip
    assert body["status"] == "DRAFT"
    assert body["points_correct"] == "2.00" and body["points_wrong"] == "-0.50"
    assert body["draw"] == {"EASY": 2, "MEDIUM": 1, "HARD": 1}
    assert body["questions_per_attempt"] == 4 and body["max_score"] == "8.00"
    assert body["owner"] == {"id": teacher.id, "username": "teacher"}
    assert body["pool"] == {"EASY": 0, "MEDIUM": 0, "HARD": 0}
    assert Quiz.objects.get(pk=body["id"]).owner == teacher


def test_description_draw_and_max_attempts_are_optional(teacher):
    minimal = {
        "title": "Minimal",
        "duration_seconds": 60,
        "points_correct": "1",
        "points_wrong": "0",
    }
    body = api_for(teacher).post(LIST, minimal, format="json").json()
    assert body["description"] == "" and body["max_attempts"] == 1
    assert body["draw"] == {"EASY": 0, "MEDIUM": 0, "HARD": 0}
    assert (body["questions_per_attempt"], body["max_score"]) == (0, "0.00")


def test_the_status_cannot_be_chosen_at_creation(teacher):
    body = api_for(teacher).post(LIST, quiz_body(status="PUBLISHED"), format="json").json()
    assert body["status"] == "DRAFT"


@pytest.mark.parametrize(
    "bad, field",
    [
        ({"duration_seconds": 29}, "duration_seconds"),
        ({"duration_seconds": 10801}, "duration_seconds"),
        ({"points_correct": "0"}, "points_correct"),
        ({"points_correct": "10.01"}, "points_correct"),
        ({"points_wrong": "0.01"}, "points_wrong"),
        ({"points_wrong": "-10.01"}, "points_wrong"),
        ({"points_correct": "1.005"}, "points_correct"),
        ({"max_attempts": 0}, "max_attempts"),
        ({"max_attempts": 11}, "max_attempts"),
        ({"title": ""}, "title"),
        ({"title": "   "}, "title"),
        ({"title": "x" * 201}, "title"),
        ({"draw": {"EXPERT": 1}}, "draw"),
        ({"draw": {"EASY": 51}}, "draw"),
        ({"draw": [1, 2]}, "draw"),
    ],
)
def test_invalid_values_are_a_400_with_the_field_named(teacher, bad, field):
    response = api_for(teacher).post(LIST, quiz_body(**bad), format="json")
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "validation_error" and field in body["errors"]
    assert not Quiz.objects.exists()


@pytest.mark.parametrize("missing", ["title", "duration_seconds", "points_correct", "points_wrong"])
def test_the_required_fields_are_required(teacher, missing):
    body = quiz_body()
    del body[missing]
    response = api_for(teacher).post(LIST, body, format="json")
    assert response.status_code == 400 and missing in response.json()["errors"]


def test_the_limits_themselves_are_accepted(teacher):
    body = quiz_body(
        duration_seconds=30, points_correct="10.00", points_wrong="-10.00", max_attempts=10
    )
    assert api_for(teacher).post(LIST, body, format="json").status_code == 201
    body = quiz_body(duration_seconds=10800, points_correct="0.01", points_wrong="0.00")
    assert api_for(teacher).post(LIST, body, format="json").status_code == 201


# --- list ---------------------------------------------------------------------------------


def test_a_teacher_lists_only_their_own_quizzes_in_any_status(teacher):
    other = make_user("other")
    mine = [make_quiz(teacher, title=f"q{i}", status=s) for i, s in enumerate(QuizStatus.values)]
    make_quiz(other, title="not mine", status=QuizStatus.PUBLISHED)

    body = api_for(teacher).get(LIST).json()

    assert set(body) == {"count", "next", "previous", "results"}
    assert body["count"] == 3
    assert [q["id"] for q in body["results"]] == [q.id for q in reversed(mine)]  # newest first


def test_the_list_can_be_filtered_by_status_and_refuses_unknown_values(teacher):
    make_quiz(teacher, title="draft")
    make_quiz(teacher, title="live", status=QuizStatus.PUBLISHED)
    client = api_for(teacher)
    assert [q["title"] for q in client.get(LIST + "?status=PUBLISHED").json()["results"]] == [
        "live"
    ]
    refused = client.get(LIST + "?status=ARCHIVED")
    assert refused.status_code == 400 and "status" in refused.json()["errors"]


def test_the_list_is_paginated_by_20(teacher):
    for number in range(21):
        make_quiz(teacher, title=f"q{number}")
    first = api_for(teacher).get(LIST).json()
    assert (first["count"], len(first["results"])) == (21, 20)
    assert first["next"] is not None
    second = api_for(teacher).get(LIST + "?page=2").json()
    assert len(second["results"]) == 1 and second["previous"] is not None


def test_a_student_sees_only_published_and_closed_quizzes(student, teacher):
    make_quiz(teacher, title="draft")
    make_quiz(teacher, title="live", status=QuizStatus.PUBLISHED)
    make_quiz(teacher, title="over", status=QuizStatus.CLOSED)
    titles = {q["title"] for q in api_for(student).get(LIST).json()["results"]}
    assert titles == {"live", "over"}
    assert api_for(student).get(LIST + "?status=DRAFT").json()["count"] == 0


def test_the_teacher_object_has_a_pool_and_the_student_object_has_my_fields(student, teacher):
    quiz = make_quiz(teacher, status=QuizStatus.PUBLISHED, draw={"EASY": 1})
    add_question(quiz, "EASY")
    add_question(quiz, "EASY", text="Second")
    add_question(quiz, "HARD")

    as_teacher = api_for(teacher).get(detail(quiz)).json()
    assert as_teacher["pool"] == {"EASY": 2, "MEDIUM": 0, "HARD": 1}
    assert "my_attempts_used" not in as_teacher and "my_best_score" not in as_teacher

    as_student = api_for(student).get(detail(quiz)).json()
    assert "pool" not in as_student
    assert (as_student["my_attempts_used"], as_student["my_best_score"]) == (0, None)


def test_my_attempts_used_and_best_score_count_only_my_attempts(student, teacher):
    quiz = make_quiz(teacher, status=QuizStatus.PUBLISHED, max_attempts=5)
    other = make_user("lea", "STUDENT")
    deadline = timezone.now() + timedelta(minutes=10)

    def attempt(who, status, score=None):
        Attempt.objects.create(
            quiz=quiz, student=who, status=status, deadline_at=deadline, score=score
        )

    attempt(student, "SUBMITTED", Decimal("3.50"))
    attempt(student, "SUBMITTED", Decimal("5.00"))
    attempt(student, "EXPIRED", Decimal("0.00"))
    attempt(student, "IN_PROGRESS")
    attempt(other, "SUBMITTED", Decimal("9.00"))

    body = api_for(student).get(detail(quiz)).json()
    assert body["my_attempts_used"] == 4
    assert body["my_best_score"] == "5.00"


def test_the_list_needs_a_constant_number_of_queries(
    teacher, student, django_assert_max_num_queries
):
    for number in range(25):
        quiz = make_quiz(
            teacher, title=f"q{number}", status=QuizStatus.PUBLISHED, draw={"EASY": 1, "HARD": 2}
        )
        add_question(quiz)
    with django_assert_max_num_queries(6):
        assert api_for(teacher).get(LIST).json()["count"] == 25
    with django_assert_max_num_queries(6):
        assert api_for(student).get(LIST).json()["count"] == 25


# --- retrieve -----------------------------------------------------------------------------


def test_a_teacher_cannot_see_another_teachers_quiz(teacher):
    quiz = make_quiz(make_user("other"))
    assert api_for(teacher).get(detail(quiz)).status_code == 404


def test_a_student_cannot_see_a_draft(student, teacher):
    quiz = make_quiz(teacher)
    response = api_for(student).get(detail(quiz))
    assert (response.status_code, response.json()["code"]) == (404, "not_found")


@pytest.mark.parametrize("path", ["/api/quizzes/99999/", "/api/quizzes/abc/"])
def test_an_unknown_quiz_is_a_json_404(teacher, path):
    response = api_for(teacher).get(path)
    assert (response.status_code, response.json()["code"]) == (404, "not_found")


# --- update -------------------------------------------------------------------------------


def test_a_draft_can_be_changed_completely(teacher):
    quiz = make_quiz(teacher, draw={"EASY": 2, "HARD": 1})
    body = {"title": "New", "duration_seconds": 900, "max_attempts": 3, "draw": {"MEDIUM": 5}}

    response = api_for(teacher).patch(detail(quiz), body, format="json")

    assert response.status_code == 200
    data = response.json()
    assert (data["title"], data["duration_seconds"], data["max_attempts"]) == ("New", 900, 3)
    assert data["draw"] == {"EASY": 0, "MEDIUM": 5, "HARD": 0}  # the map replaces the old one
    assert not QuizDrawRule.objects.filter(quiz=quiz, difficulty="EASY").exists()


def test_a_patch_without_draw_keeps_the_draw(teacher):
    quiz = make_quiz(teacher, draw={"EASY": 2})
    data = api_for(teacher).patch(detail(quiz), {"title": "x"}, format="json").json()
    assert data["draw"]["EASY"] == 2


@pytest.mark.parametrize("status", [QuizStatus.PUBLISHED, QuizStatus.CLOSED])
def test_after_the_draft_title_and_description_still_change(teacher, status):
    quiz = make_quiz(teacher, status=status)
    body = {"title": "Better title", "description": "More words"}
    response = api_for(teacher).patch(detail(quiz), body, format="json")
    assert response.status_code == 200 and response.json()["title"] == "Better title"


@pytest.mark.parametrize(
    "locked",
    [
        {"duration_seconds": 900},
        {"points_correct": "3.00"},
        {"points_wrong": "-1.00"},
        {"max_attempts": 5},
        {"draw": {"EASY": 1}},
    ],
)
def test_after_the_draft_the_rules_are_locked_with_409(teacher, locked):
    quiz = make_quiz(teacher, status=QuizStatus.PUBLISHED, title="Original")
    response = api_for(teacher).patch(detail(quiz), {"title": "Sneaky", **locked}, format="json")
    assert (response.status_code, response.json()["code"]) == (409, "quiz_locked")
    quiz.refresh_from_db()
    assert quiz.title == "Original"  # nothing of the body was applied


def test_the_lock_409_comes_before_the_validation_400(teacher):
    quiz = make_quiz(teacher, status=QuizStatus.PUBLISHED)
    response = api_for(teacher).patch(detail(quiz), {"duration_seconds": 1}, format="json")
    assert response.status_code == 409


def test_an_invalid_patch_is_a_400_and_changes_nothing(teacher):
    quiz = make_quiz(teacher, title="Original")
    response = api_for(teacher).patch(
        detail(quiz), {"title": "New", "duration_seconds": 5}, format="json"
    )
    assert response.status_code == 400
    quiz.refresh_from_db()
    assert quiz.title == "Original"


def test_the_status_cannot_be_changed_by_a_patch(teacher):
    quiz = make_quiz(teacher)
    api_for(teacher).patch(detail(quiz), {"status": "PUBLISHED"}, format="json")
    quiz.refresh_from_db()
    assert quiz.status == QuizStatus.DRAFT


def test_another_teacher_gets_404_when_editing_or_deleting(teacher):
    quiz = make_quiz(make_user("other"))
    client = api_for(teacher)
    assert client.patch(detail(quiz), {"title": "x"}, format="json").status_code == 404
    assert client.delete(detail(quiz)).status_code == 404
    assert Quiz.objects.filter(pk=quiz.pk).exists()


def test_the_service_rechecks_the_lock_when_the_status_changed_after_the_view_looked(teacher):
    quiz = make_quiz(teacher)  # the view saw a DRAFT ...
    Quiz.objects.filter(pk=quiz.pk).update(status=QuizStatus.PUBLISHED)  # ... then it was published
    with pytest.raises(QuizLocked):
        services.update_quiz(quiz.pk, {"duration_seconds": 900})
    with pytest.raises(QuizLocked):
        services.update_quiz(quiz.pk, {"draw": {"EASY": 3}})


# --- delete -------------------------------------------------------------------------------


def test_a_quiz_without_attempts_is_deleted_with_its_questions_and_rules(teacher):
    quiz = make_quiz(teacher, draw={"EASY": 1})
    add_question(quiz)
    assert api_for(teacher).delete(detail(quiz)).status_code == 204
    assert not Quiz.objects.exists()
    assert not Question.objects.exists() and not QuizDrawRule.objects.exists()


def test_a_quiz_with_attempts_cannot_be_deleted(teacher, student):
    quiz = make_quiz(teacher, status=QuizStatus.PUBLISHED)
    Attempt.objects.create(quiz=quiz, student=student, deadline_at=timezone.now())
    response = api_for(teacher).delete(detail(quiz))
    assert (response.status_code, response.json()["code"]) == (409, "quiz_has_attempts")
    assert Quiz.objects.filter(pk=quiz.pk).exists()
