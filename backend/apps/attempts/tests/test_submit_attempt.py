from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.attempts.models import Attempt, AttemptAnswer, AttemptStatus
from apps.attempts.services import start_attempt, validate_answers
from apps.quizzes.models import Quiz, QuizStatus

from .factories import api_for, make_quiz, make_user

MARGIN = 5


@pytest.fixture(autouse=True)
def fixed_margin(settings):
    settings.ATTEMPT_NETWORK_MARGIN_SECONDS = MARGIN


def submit_url(attempt):
    return f"/api/attempts/{attempt.id}/submit/"


def start(quiz, student):
    attempt, _ = start_attempt(student, quiz.id)
    return attempt


def drawn(attempt):
    """[(question, right choice, wrong choice)] in the order the student saw them."""
    rows = []
    for aq in attempt.attempt_questions.select_related("question").order_by("position"):
        choices = {c.text: c for c in aq.question.choices.all()}
        rows.append((aq.question, choices["right"], choices["wrong"]))
    return rows


def item(question, choice):
    return {"question_id": question.id, "choice_id": choice.id if choice else None}


def move_deadline(attempt, seconds_from_now):
    Attempt.objects.filter(pk=attempt.pk).update(
        deadline_at=timezone.now() + timedelta(seconds=seconds_from_now)
    )


def error_code(response):
    return response.json()["code"]


# --- pure: validate_answers ---------------------------------------------------------------

DRAWN = {10: {1, 2, 3}, 11: {4, 5, 6}}


def problems(raw):
    with pytest.raises(Exception) as error:
        validate_answers(raw, DRAWN)
    return error.value.detail["answers"]


def test_a_valid_body_becomes_a_map_of_choices():
    raw = {"answers": [{"question_id": 10, "choice_id": 2}, {"question_id": 11, "choice_id": None}]}
    assert validate_answers(raw, DRAWN) == {10: 2, 11: None}


def test_an_empty_list_and_a_missing_choice_id_are_blanks():
    assert validate_answers({"answers": []}, DRAWN) == {}
    assert validate_answers({"answers": [{"question_id": 10}]}, DRAWN) == {10: None}


@pytest.mark.parametrize("raw", [None, [], "x", {}, {"answers": "x"}, {"answers": {"a": 1}}])
def test_the_answers_list_is_required(raw):
    assert len(problems(raw)) == 1


@pytest.mark.parametrize(
    "bad_item",
    [
        "x",
        {"question_id": "10", "choice_id": 1},
        {"question_id": True, "choice_id": 1},
        {"choice_id": 1},
        {"question_id": 10, "choice_id": "1"},
        {"question_id": 10, "choice_id": 1.5},
        {"question_id": 99, "choice_id": 1},
        {"question_id": 10, "choice_id": 4},
    ],
)
def test_each_kind_of_bad_item_is_refused(bad_item):
    assert len(problems({"answers": [bad_item]})) == 1


def test_the_same_question_twice_is_refused():
    twice = {"answers": [{"question_id": 10, "choice_id": 1}, {"question_id": 10, "choice_id": 2}]}
    assert "more than once" in problems(twice)[0]


def test_every_problem_is_reported_not_only_the_first():
    raw = {"answers": [{"question_id": 99}, {"question_id": 10, "choice_id": 4}, "x"]}
    messages = problems(raw)
    assert len(messages) == 3
    assert messages[0].startswith("answers[0]") and messages[2].startswith("answers[2]")


# --- who may submit -----------------------------------------------------------------------


@pytest.mark.django_db
def test_anonymous_is_401():
    attempt = start(make_quiz(), make_user("sam"))
    assert APIClient().post(submit_url(attempt), {"answers": []}, format="json").status_code == 401


@pytest.mark.django_db
def test_a_teacher_is_403():
    quiz = make_quiz()
    attempt = start(quiz, make_user("sam"))
    response = api_for(quiz.owner).post(submit_url(attempt), {"answers": []}, format="json")
    assert response.status_code == 403


@pytest.mark.django_db
def test_an_unknown_attempt_is_404():
    response = api_for(make_user("sam")).post(
        "/api/attempts/9999/submit/", {"answers": []}, format="json"
    )
    assert response.status_code == 404


@pytest.mark.django_db
def test_someone_elses_attempt_is_404_and_stays_untouched():
    quiz = make_quiz()
    attempt = start(quiz, make_user("sam"))
    response = api_for(make_user("lea")).post(submit_url(attempt), {"answers": []}, format="json")
    assert response.status_code == 404
    attempt.refresh_from_db()
    assert attempt.status == AttemptStatus.IN_PROGRESS


# --- scoring and the result ---------------------------------------------------------------


@pytest.mark.django_db
def test_all_right_gives_the_full_score_and_the_result_shape():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    answers = [item(q, right) for q, right, _ in drawn(attempt)]

    response = api_for(student).post(submit_url(attempt), {"answers": answers}, format="json")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "id", "quiz_id", "status", "score", "max_score", "correct_count", "wrong_count",
        "blank_count", "started_at", "submitted_at", "time_taken_seconds", "corrections",
    }  # fmt: skip
    assert body["status"] == "SUBMITTED"
    assert body["score"] == "8.00" and body["max_score"] == "8.00"
    assert (body["correct_count"], body["wrong_count"], body["blank_count"]) == (4, 0, 0)
    assert body["submitted_at"] is not None


@pytest.mark.django_db
def test_right_wrong_and_blank_are_scored_with_the_quiz_points():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    (q1, r1, _), (q2, r2, _), (q3, _, w3), (q4, _, _) = drawn(attempt)
    answers = [item(q1, r1), item(q2, r2), item(q3, w3)]  # q4 is not listed: blank

    body = api_for(student).post(submit_url(attempt), {"answers": answers}, format="json").json()

    assert body["score"] == "3.50"  # 2 + 2 - 0.5 + 0
    assert (body["correct_count"], body["wrong_count"], body["blank_count"]) == (2, 1, 1)
    attempt.refresh_from_db()
    assert (attempt.status, attempt.score) == (AttemptStatus.SUBMITTED, Decimal("3.50"))


@pytest.mark.django_db
def test_all_wrong_is_floored_at_zero_but_each_answer_keeps_its_negative_points():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    answers = [item(q, wrong) for q, _, wrong in drawn(attempt)]

    body = api_for(student).post(submit_url(attempt), {"answers": answers}, format="json").json()

    assert body["score"] == "0.00"
    assert {c["points"] for c in body["corrections"]} == {"-0.50"}


@pytest.mark.django_db
def test_an_empty_submission_is_all_blank():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    body = api_for(student).post(submit_url(attempt), {"answers": []}, format="json").json()
    assert body["score"] == "0.00"
    assert (body["correct_count"], body["wrong_count"], body["blank_count"]) == (0, 0, 4)
    assert AttemptAnswer.objects.filter(attempt=attempt, choice__isnull=True).count() == 4


@pytest.mark.django_db
def test_one_answer_row_is_saved_per_drawn_question_blanks_included():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    first = drawn(attempt)[0]
    api_for(student).post(
        submit_url(attempt), {"answers": [item(first[0], first[1])]}, format="json"
    )
    assert AttemptAnswer.objects.filter(attempt=attempt).count() == 4


@pytest.mark.django_db
def test_corrections_follow_the_drawn_order_and_reveal_the_right_choices():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    rows = drawn(attempt)
    answers = [item(rows[0][0], rows[0][2])]  # the first question answered wrong

    body = api_for(student).post(submit_url(attempt), {"answers": answers}, format="json").json()

    corrections = body["corrections"]
    assert [c["question_id"] for c in corrections] == [q.id for q, _, _ in rows]
    first = corrections[0]
    assert first["selected_choice_id"] == rows[0][2].id and first["is_correct"] is False
    assert [(c["text"], c["is_correct"]) for c in first["choices"]] == [
        ("right", True), ("wrong", False), ("also wrong", False),
    ]  # fmt: skip
    assert corrections[1]["selected_choice_id"] is None  # a blank


@pytest.mark.django_db
def test_time_taken_is_submit_time_minus_start_time():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    Attempt.objects.filter(pk=attempt.pk).update(started_at=timezone.now() - timedelta(seconds=412))
    body = api_for(student).post(submit_url(attempt), {"answers": []}, format="json").json()
    assert 412 <= body["time_taken_seconds"] <= 414


@pytest.mark.django_db
def test_a_quiz_closed_meanwhile_still_accepts_the_running_attempt():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    Quiz.objects.filter(pk=quiz.pk).update(status=QuizStatus.CLOSED)
    response = api_for(student).post(submit_url(attempt), {"answers": []}, format="json")
    assert response.status_code == 200


# --- one submission only ------------------------------------------------------------------


@pytest.mark.django_db
def test_a_second_submit_is_409_attempt_closed_and_changes_nothing():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    answers = [item(q, right) for q, right, _ in drawn(attempt)]
    client = api_for(student)

    first = client.post(submit_url(attempt), {"answers": answers}, format="json")
    second = client.post(submit_url(attempt), {"answers": []}, format="json")

    assert (first.status_code, second.status_code) == (200, 409)
    assert error_code(second) == "attempt_closed"
    attempt.refresh_from_db()
    assert attempt.score == Decimal("8.00")
    assert AttemptAnswer.objects.filter(attempt=attempt).count() == 4


@pytest.mark.django_db
def test_a_finished_attempt_with_a_malformed_body_is_409_not_400():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    client = api_for(student)
    client.post(submit_url(attempt), {"answers": []}, format="json")
    response = client.post(submit_url(attempt), {"nonsense": True}, format="json")
    assert (response.status_code, error_code(response)) == (409, "attempt_closed")


@pytest.mark.skipif(
    not connection.features.has_select_for_update, reason="this database has no row locks"
)
@pytest.mark.django_db
def test_the_attempt_row_is_locked_while_submitting():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    with CaptureQueriesContext(connection) as queries:
        api_for(student).post(submit_url(attempt), {"answers": []}, format="json")
    locking = [q["sql"] for q in queries if "FOR UPDATE" in q["sql"]]
    assert len(locking) == 1
    assert 'OF "attempts_attempt"' in locking[0]  # the quiz row is not locked


# --- the timer ----------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_late_submit_is_409_attempt_expired_and_the_expiry_is_saved():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    answers = [item(q, right) for q, right, _ in drawn(attempt)]
    move_deadline(attempt, -(MARGIN + 1))

    response = api_for(student).post(submit_url(attempt), {"answers": answers}, format="json")

    assert response.status_code == 409
    assert error_code(response) == "attempt_expired"
    attempt.refresh_from_db()  # the status change must survive the error response
    assert (attempt.status, attempt.score) == (AttemptStatus.EXPIRED, Decimal("0.00"))
    assert attempt.submitted_at is None
    assert not AttemptAnswer.objects.filter(attempt=attempt).exists()


@pytest.mark.django_db
def test_a_late_submit_with_a_malformed_body_is_still_409_not_400():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    move_deadline(attempt, -(MARGIN + 1))
    response = api_for(student).post(submit_url(attempt), {"nonsense": True}, format="json")
    assert (response.status_code, error_code(response)) == (409, "attempt_expired")


@pytest.mark.django_db
def test_after_expiry_a_new_submit_is_409_attempt_closed():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    move_deadline(attempt, -(MARGIN + 1))
    client = api_for(student)
    client.post(submit_url(attempt), {"answers": []}, format="json")
    again = client.post(submit_url(attempt), {"answers": []}, format="json")
    assert (again.status_code, error_code(again)) == (409, "attempt_closed")


@pytest.mark.django_db
def test_a_submit_just_after_the_deadline_but_inside_the_margin_is_accepted():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    move_deadline(attempt, -(MARGIN - 2))
    response = api_for(student).post(submit_url(attempt), {"answers": []}, format="json")
    assert response.status_code == 200


# --- a bad body (400) ---------------------------------------------------------------------


@pytest.mark.django_db
def test_a_bad_body_is_400_changes_nothing_and_the_student_can_retry():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    rows = drawn(attempt)
    client = api_for(student)

    bad = {"answers": [{"question_id": 99999, "choice_id": 1}]}
    refused = client.post(submit_url(attempt), bad, format="json")
    assert refused.status_code == 400
    attempt.refresh_from_db()
    assert attempt.status == AttemptStatus.IN_PROGRESS
    assert not AttemptAnswer.objects.filter(attempt=attempt).exists()

    good = {"answers": [item(q, right) for q, right, _ in rows]}
    assert client.post(submit_url(attempt), good, format="json").status_code == 200


@pytest.mark.django_db
def test_a_choice_of_another_question_is_400():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    (q1, _, _), (_, other_right, _) = drawn(attempt)[:2]
    response = api_for(student).post(
        submit_url(attempt), {"answers": [item(q1, other_right)]}, format="json"
    )
    assert response.status_code == 400
    assert "does not belong" in response.json()["errors"]["answers"][0]


@pytest.mark.django_db
def test_a_question_that_was_not_drawn_is_400():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    not_drawn = quiz.questions.exclude(
        id__in=attempt.attempt_questions.values("question_id")
    ).first()
    response = api_for(student).post(
        submit_url(attempt),
        {"answers": [{"question_id": not_drawn.id, "choice_id": None}]},
        format="json",
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_answering_the_same_question_twice_is_400():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    q, right, wrong = drawn(attempt)[0]
    response = api_for(student).post(
        submit_url(attempt), {"answers": [item(q, right), item(q, wrong)]}, format="json"
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_a_body_without_answers_is_400():
    quiz, student = make_quiz(), make_user("sam")
    attempt = start(quiz, student)
    assert api_for(student).post(submit_url(attempt), {}, format="json").status_code == 400


# --- performance --------------------------------------------------------------------------


@pytest.mark.django_db
def test_the_number_of_queries_does_not_grow_with_the_number_of_questions(
    django_assert_max_num_queries,
):
    quiz = make_quiz(easy=20, medium=20, hard=20, draw=(10, 10, 10))
    student = make_user("sam")
    attempt = start(quiz, student)
    answers = [item(q, right) for q, right, _ in drawn(attempt)]
    with django_assert_max_num_queries(13):
        response = api_for(student).post(submit_url(attempt), {"answers": answers}, format="json")
    assert response.status_code == 200
    assert len(response.json()["corrections"]) == 30
