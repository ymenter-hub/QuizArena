import random
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.attempts import services
from apps.attempts.models import Attempt, AttemptQuestion, AttemptStatus
from apps.attempts.services import (
    NotEnoughQuestions,
    draw_questions,
    expire_if_overdue,
    is_within_deadline,
    start_attempt,
)
from apps.quizzes.models import Choice, Difficulty, Question, Quiz, QuizDrawRule, QuizStatus

User = get_user_model()

MARGIN = 5
NOW = timezone.now().replace(microsecond=0)


@pytest.fixture(autouse=True)
def fixed_margin(settings):
    settings.ATTEMPT_NETWORK_MARGIN_SECONDS = MARGIN


def url(quiz):
    return f"/api/quizzes/{quiz.id}/attempts/"


def make_user(username, role="STUDENT"):
    return User.objects.create(username=username, role=role)


def make_quiz(owner=None, easy=5, medium=3, hard=2, draw=(2, 1, 1), **overrides):
    """A PUBLISHED quiz with a pool of questions (each with 3 choices) and a draw rule."""
    owner = owner or User.objects.get_or_create(username="teacher", defaults={"role": "TEACHER"})[0]
    values = {
        "owner": owner,
        "title": "Web basics",
        "status": QuizStatus.PUBLISHED,
        "duration_seconds": 600,
        "points_correct": Decimal("2.00"),
        "points_wrong": Decimal("-0.50"),
    }
    values.update(overrides)
    quiz = Quiz.objects.create(**values)
    sizes = {Difficulty.EASY: easy, Difficulty.MEDIUM: medium, Difficulty.HARD: hard}
    for difficulty, size in sizes.items():
        for number in range(size):
            question = Question.objects.create(
                quiz=quiz, text=f"{difficulty} question {number}", difficulty=difficulty
            )
            Choice.objects.create(question=question, text="right", is_correct=True, position=1)
            Choice.objects.create(question=question, text="wrong", position=2)
            Choice.objects.create(question=question, text="also wrong", position=3)
    for difficulty, count in zip(sizes, draw, strict=True):
        QuizDrawRule.objects.create(quiz=quiz, difficulty=difficulty, count=count)
    return quiz


def api_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


# --- pure: is_within_deadline -------------------------------------------------------------


def test_the_deadline_itself_is_accepted():
    assert is_within_deadline(NOW, NOW, MARGIN) is True


def test_the_margin_is_part_of_the_deadline():
    assert is_within_deadline(NOW + timedelta(seconds=MARGIN), NOW, MARGIN) is True


def test_one_microsecond_after_the_margin_is_late():
    late = NOW + timedelta(seconds=MARGIN, microseconds=1)
    assert is_within_deadline(late, NOW, MARGIN) is False


def test_without_margin_only_the_deadline_counts():
    assert is_within_deadline(NOW + timedelta(seconds=1), NOW, 0) is False


# --- pure: draw_questions -----------------------------------------------------------------

POOL = {"EASY": [1, 2, 3, 4, 5], "MEDIUM": [6, 7, 8], "HARD": [9, 10]}


def test_the_draw_respects_the_count_per_difficulty():
    drawn = draw_questions(POOL, {"EASY": 2, "MEDIUM": 1, "HARD": 1}, random.Random(1))
    assert len(drawn) == 4
    assert len([q for q in drawn if q in POOL["EASY"]]) == 2
    assert len([q for q in drawn if q in POOL["MEDIUM"]]) == 1
    assert len([q for q in drawn if q in POOL["HARD"]]) == 1


def test_the_draw_has_no_duplicates_even_when_taking_the_whole_pool():
    drawn = draw_questions(POOL, {"EASY": 5, "MEDIUM": 3, "HARD": 2}, random.Random(3))
    assert sorted(drawn) == list(range(1, 11))


def test_the_same_seed_gives_the_same_draw_whatever_the_pool_order():
    shuffled_pool = {level: list(reversed(ids)) for level, ids in POOL.items()}
    counts = {"EASY": 3, "MEDIUM": 2, "HARD": 1}
    assert draw_questions(POOL, counts, random.Random(7)) == draw_questions(
        shuffled_pool, counts, random.Random(7)
    )


def test_different_seeds_give_different_draws():
    counts = {"EASY": 3, "MEDIUM": 2, "HARD": 1}
    draws = {tuple(draw_questions(POOL, counts, random.Random(seed))) for seed in range(20)}
    assert len(draws) > 1


def test_a_count_of_zero_draws_nothing_for_that_level():
    drawn = draw_questions(POOL, {"EASY": 0, "HARD": 2}, random.Random(1))
    assert sorted(drawn) == [9, 10]


def test_asking_for_more_than_the_pool_holds_is_an_error():
    with pytest.raises(NotEnoughQuestions):
        draw_questions(POOL, {"HARD": 3}, random.Random(1))


def test_a_level_missing_from_the_pool_is_an_error():
    with pytest.raises(NotEnoughQuestions):
        draw_questions({"EASY": [1]}, {"HARD": 1}, random.Random(1))


# --- expire_if_overdue --------------------------------------------------------------------


def running_attempt(quiz, student, deadline_in_seconds, **overrides):
    now = timezone.now()
    return Attempt.objects.create(
        quiz=quiz,
        student=student,
        started_at=now - timedelta(minutes=30),
        deadline_at=now + timedelta(seconds=deadline_in_seconds),
        **overrides,
    )


@pytest.mark.django_db
def test_an_overdue_attempt_becomes_expired_with_a_zero_score():
    quiz, student = make_quiz(), make_user("sam")
    attempt = running_attempt(quiz, student, deadline_in_seconds=-(MARGIN + 1))
    assert expire_if_overdue(attempt, timezone.now()) is True
    attempt.refresh_from_db()
    assert attempt.status == AttemptStatus.EXPIRED
    assert attempt.score == Decimal("0.00")


@pytest.mark.django_db
def test_an_attempt_inside_the_margin_stays_open():
    quiz, student = make_quiz(), make_user("sam")
    attempt = running_attempt(quiz, student, deadline_in_seconds=-(MARGIN - 2))
    assert expire_if_overdue(attempt, timezone.now()) is False
    attempt.refresh_from_db()
    assert attempt.status == AttemptStatus.IN_PROGRESS


@pytest.mark.django_db
def test_a_submitted_attempt_is_never_expired_afterwards():
    quiz, student = make_quiz(), make_user("sam")
    attempt = running_attempt(
        quiz, student, -100, status=AttemptStatus.SUBMITTED, score=Decimal("8.00")
    )
    assert expire_if_overdue(attempt, timezone.now()) is False
    attempt.refresh_from_db()
    assert (attempt.status, attempt.score) == (AttemptStatus.SUBMITTED, Decimal("8.00"))


@pytest.mark.django_db
def test_expiry_does_not_overwrite_an_attempt_submitted_a_moment_earlier():
    quiz, student = make_quiz(), make_user("sam")
    stale = running_attempt(quiz, student, deadline_in_seconds=-(MARGIN + 1))
    # another request submits it after `stale` was loaded
    Attempt.objects.filter(pk=stale.pk).update(status="SUBMITTED", score=Decimal("8.00"))
    assert expire_if_overdue(stale, timezone.now()) is False
    assert (stale.status, stale.score) == ("SUBMITTED", Decimal("8.00"))


# --- who may start ------------------------------------------------------------------------


@pytest.mark.django_db
def test_anonymous_is_401():
    assert APIClient().post(url(make_quiz())).status_code == 401


@pytest.mark.django_db
def test_a_teacher_is_403():
    quiz = make_quiz()
    assert api_for(quiz.owner).post(url(quiz)).status_code == 403


@pytest.mark.django_db
def test_an_unknown_quiz_is_404():
    response = api_for(make_user("sam")).post("/api/quizzes/9999/attempts/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_a_draft_quiz_is_hidden_from_students_with_404():
    quiz = make_quiz(status=QuizStatus.DRAFT)
    assert api_for(make_user("sam")).post(url(quiz)).status_code == 404


# --- starting -----------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_first_start_draws_the_questions_and_returns_201():
    quiz, student = make_quiz(), make_user("sam")
    response = api_for(student).post(url(quiz))

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {
        "id",
        "quiz_id",
        "status",
        "started_at",
        "deadline_at",
        "server_time",
        "remaining_seconds",
        "questions",
    }
    assert body["quiz_id"] == quiz.id
    assert body["status"] == "IN_PROGRESS"
    assert len(body["questions"]) == 4  # 2 easy + 1 medium + 1 hard
    assert [q["position"] for q in body["questions"]] == [1, 2, 3, 4]
    assert AttemptQuestion.objects.filter(attempt_id=body["id"]).count() == 4


@pytest.mark.django_db
def test_the_response_never_contains_is_correct():
    quiz, student = make_quiz(), make_user("sam")
    response = api_for(student).post(url(quiz))
    assert "is_correct" not in response.content.decode()
    first = response.json()["questions"][0]
    assert set(first) == {"id", "position", "text", "difficulty", "choices"}
    assert [set(c) for c in first["choices"]] == [{"id", "text"}] * 3


@pytest.mark.django_db
def test_choices_come_in_their_stored_order():
    quiz, student = make_quiz(), make_user("sam")
    first = api_for(student).post(url(quiz)).json()["questions"][0]
    assert [c["text"] for c in first["choices"]] == ["right", "wrong", "also wrong"]


@pytest.mark.django_db
def test_the_draw_follows_the_rule_per_difficulty():
    quiz, student = make_quiz(draw=(3, 2, 0)), make_user("sam")
    questions = api_for(student).post(url(quiz)).json()["questions"]
    levels = sorted(q["difficulty"] for q in questions)
    assert levels == ["EASY"] * 3 + ["MEDIUM"] * 2


@pytest.mark.django_db
def test_the_deadline_is_start_plus_duration_and_the_clock_comes_from_the_server():
    quiz, student = make_quiz(duration_seconds=600), make_user("sam")
    api_for(student).post(url(quiz))
    attempt = Attempt.objects.get()
    assert attempt.deadline_at - attempt.started_at == timedelta(seconds=600)

    body = api_for(student).post(url(quiz)).json()
    assert 590 <= body["remaining_seconds"] <= 600
    assert body["server_time"] <= body["deadline_at"]


@pytest.mark.django_db
def test_editing_the_quiz_later_does_not_move_a_running_deadline():
    quiz, student = make_quiz(duration_seconds=600), make_user("sam")
    api_for(student).post(url(quiz))
    before = Attempt.objects.get().deadline_at
    Quiz.objects.filter(pk=quiz.pk).update(duration_seconds=60)
    api_for(student).post(url(quiz))
    assert Attempt.objects.get().deadline_at == before


# --- resume -------------------------------------------------------------------------------


@pytest.mark.django_db
def test_starting_twice_resumes_the_same_attempt_with_the_same_questions():
    quiz, student = make_quiz(), make_user("sam")
    client = api_for(student)
    first = client.post(url(quiz))
    second = client.post(url(quiz))

    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json()["id"] == first.json()["id"]
    assert [q["id"] for q in second.json()["questions"]] == [
        q["id"] for q in first.json()["questions"]
    ]
    assert Attempt.objects.count() == 1
    assert AttemptQuestion.objects.count() == 4  # no second draw


@pytest.mark.django_db
def test_each_student_gets_their_own_attempt():
    quiz = make_quiz()
    first = api_for(make_user("sam")).post(url(quiz))
    second = api_for(make_user("lea")).post(url(quiz))
    assert (first.status_code, second.status_code) == (201, 201)
    assert first.json()["id"] != second.json()["id"]


@pytest.mark.django_db
def test_an_attempt_inside_the_margin_is_still_resumed():
    quiz, student = make_quiz(), make_user("sam")
    attempt = running_attempt(quiz, student, deadline_in_seconds=-(MARGIN - 2))
    AttemptQuestion.objects.create(attempt=attempt, question=quiz.questions.first(), position=1)
    response = api_for(student).post(url(quiz))
    assert (response.status_code, response.json()["id"]) == (200, attempt.id)
    assert response.json()["remaining_seconds"] == 0


@pytest.mark.django_db
def test_an_in_progress_attempt_can_be_resumed_after_the_quiz_is_closed():
    quiz, student = make_quiz(), make_user("sam")
    client = api_for(student)
    started = client.post(url(quiz))
    Quiz.objects.filter(pk=quiz.pk).update(status=QuizStatus.CLOSED)
    resumed = client.post(url(quiz))
    assert (resumed.status_code, resumed.json()["id"]) == (200, started.json()["id"])


# --- lazy expiry on start -----------------------------------------------------------------


@pytest.mark.django_db
def test_an_overdue_attempt_is_expired_and_a_new_one_is_drawn_when_attempts_remain():
    quiz, student = make_quiz(max_attempts=2), make_user("sam")
    old = running_attempt(quiz, student, deadline_in_seconds=-(MARGIN + 1))
    response = api_for(student).post(url(quiz))

    assert response.status_code == 201
    assert response.json()["id"] != old.id
    old.refresh_from_db()
    assert (old.status, old.score) == (AttemptStatus.EXPIRED, Decimal("0.00"))


@pytest.mark.django_db
def test_an_expired_attempt_counts_toward_max_attempts():
    quiz, student = make_quiz(max_attempts=1), make_user("sam")
    old = running_attempt(quiz, student, deadline_in_seconds=-(MARGIN + 1))
    response = api_for(student).post(url(quiz))

    assert response.status_code == 409
    assert response.data["detail"].code == "max_attempts_reached"
    old.refresh_from_db()
    assert old.status == AttemptStatus.EXPIRED


# --- refusals -----------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_closed_quiz_refuses_new_attempts():
    quiz = make_quiz(status=QuizStatus.CLOSED)
    response = api_for(make_user("sam")).post(url(quiz))
    assert response.status_code == 409
    assert response.data["detail"].code == "quiz_not_open"


@pytest.mark.django_db
def test_quiz_not_open_is_checked_before_max_attempts():
    quiz, student = make_quiz(status=QuizStatus.CLOSED, max_attempts=1), make_user("sam")
    running_attempt(quiz, student, 100, status=AttemptStatus.SUBMITTED, score=Decimal("5"))
    response = api_for(student).post(url(quiz))
    assert response.data["detail"].code == "quiz_not_open"


@pytest.mark.django_db
def test_max_attempts_reached_after_a_submitted_attempt():
    quiz, student = make_quiz(max_attempts=1), make_user("sam")
    running_attempt(quiz, student, 100, status=AttemptStatus.SUBMITTED, score=Decimal("5"))
    response = api_for(student).post(url(quiz))
    assert response.status_code == 409
    assert response.data["detail"].code == "max_attempts_reached"


@pytest.mark.django_db
def test_a_second_attempt_is_allowed_when_max_attempts_is_two():
    quiz, student = make_quiz(max_attempts=2), make_user("sam")
    running_attempt(quiz, student, 100, status=AttemptStatus.SUBMITTED, score=Decimal("5"))
    assert api_for(student).post(url(quiz)).status_code == 201
    assert Attempt.objects.filter(student=student).count() == 2


# --- race condition -----------------------------------------------------------------------


@pytest.mark.django_db
def test_a_parallel_start_resumes_the_winner_instead_of_drawing_twice(monkeypatch):
    # max_attempts=2 so the stale request is not stopped by the count check and reaches the insert
    quiz, student = make_quiz(max_attempts=2), make_user("sam")
    winner, _ = start_attempt(student, quiz.id)

    # Simulate the race: this request looked, saw no open attempt, then the other one won.
    real_find = services._find_in_progress
    calls = {"count": 0}

    def stale_first_lookup(student, quiz):
        calls["count"] += 1
        return None if calls["count"] == 1 else real_find(student, quiz)

    monkeypatch.setattr(services, "_find_in_progress", stale_first_lookup)
    attempt, created = start_attempt(student, quiz.id)

    assert created is False
    assert attempt.id == winner.id
    assert Attempt.objects.count() == 1
    assert AttemptQuestion.objects.count() == 4


# --- performance --------------------------------------------------------------------------


@pytest.mark.django_db
def test_the_number_of_queries_does_not_grow_with_the_number_of_questions(
    django_assert_max_num_queries,
):
    quiz = make_quiz(easy=20, medium=20, hard=20, draw=(10, 10, 10))
    student = make_user("sam")
    with django_assert_max_num_queries(14):
        response = api_for(student).post(url(quiz))
    assert len(response.json()["questions"]) == 30
