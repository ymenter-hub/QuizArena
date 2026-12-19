from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from apps.attempts.models import Attempt, AttemptAnswer, AttemptQuestion, AttemptStatus
from apps.quizzes.models import Choice, Difficulty, Question, Quiz

User = get_user_model()


@pytest.fixture
def quiz(db):
    teacher = User.objects.create(username="teacher", role="TEACHER")
    return Quiz.objects.create(
        owner=teacher,
        title="Web basics",
        duration_seconds=600,
        points_correct=Decimal("2.00"),
        points_wrong=Decimal("-0.50"),
    )


@pytest.fixture
def student(db):
    return User.objects.create(username="sam", role="STUDENT")


@pytest.fixture
def question(quiz):
    question = Question.objects.create(quiz=quiz, text="Q1", difficulty=Difficulty.EASY)
    Choice.objects.create(question=question, text="right", is_correct=True, position=1)
    Choice.objects.create(question=question, text="wrong", is_correct=False, position=2)
    return question


def start_attempt(quiz, student, **overrides):
    values = {"deadline_at": timezone.now() + timedelta(minutes=10)}
    values.update(overrides)
    return Attempt.objects.create(quiz=quiz, student=student, **values)


# --- Attempt ------------------------------------------------------------------------------


def test_a_new_attempt_is_in_progress_without_a_score(quiz, student):
    attempt = start_attempt(quiz, student)
    assert attempt.status == AttemptStatus.IN_PROGRESS
    assert attempt.score is None
    assert attempt.submitted_at is None
    assert attempt.started_at is not None


def test_a_student_cannot_have_two_attempts_in_progress_on_the_same_quiz(quiz, student):
    start_attempt(quiz, student)
    with pytest.raises(IntegrityError), transaction.atomic():
        start_attempt(quiz, student)


def test_a_new_attempt_is_possible_once_the_previous_one_is_finished(quiz, student):
    for status in (AttemptStatus.SUBMITTED, AttemptStatus.EXPIRED):
        start_attempt(quiz, student, status=status)
    start_attempt(quiz, student)
    assert Attempt.objects.filter(quiz=quiz, student=student).count() == 3


def test_two_students_can_be_in_progress_on_the_same_quiz(quiz, student):
    other = User.objects.create(username="lea", role="STUDENT")
    start_attempt(quiz, student)
    start_attempt(quiz, other)


def test_a_quiz_with_attempts_cannot_be_deleted(quiz, student):
    start_attempt(quiz, student)
    with pytest.raises(ProtectedError):
        quiz.delete()
    assert Quiz.objects.filter(pk=quiz.pk).exists()


# --- AttemptQuestion ----------------------------------------------------------------------


def test_a_question_is_drawn_once_per_attempt(quiz, student, question):
    attempt = start_attempt(quiz, student)
    AttemptQuestion.objects.create(attempt=attempt, question=question, position=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        AttemptQuestion.objects.create(attempt=attempt, question=question, position=2)


# --- AttemptAnswer ------------------------------------------------------------------------


def test_one_answer_per_question(quiz, student, question):
    attempt = start_attempt(quiz, student)
    right = question.choices.get(is_correct=True)
    AttemptAnswer.objects.create(
        attempt=attempt, question=question, choice=right, is_correct=True, points=Decimal("2.00")
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        AttemptAnswer.objects.create(
            attempt=attempt, question=question, choice=right, is_correct=True, points=Decimal("2")
        )


def test_a_blank_answer_has_no_choice_and_is_not_correct(quiz, student, question):
    attempt = start_attempt(quiz, student)
    answer = AttemptAnswer.objects.create(
        attempt=attempt, question=question, choice=None, is_correct=False, points=Decimal("0")
    )
    assert answer.choice is None


def test_a_blank_answer_can_never_be_marked_correct(quiz, student, question):
    attempt = start_attempt(quiz, student)
    with pytest.raises(IntegrityError), transaction.atomic():
        AttemptAnswer.objects.create(
            attempt=attempt, question=question, choice=None, is_correct=True, points=Decimal("2")
        )


def test_a_wrong_answer_keeps_its_negative_points(quiz, student, question):
    attempt = start_attempt(quiz, student)
    wrong = question.choices.get(is_correct=False)
    answer = AttemptAnswer.objects.create(
        attempt=attempt, question=question, choice=wrong, is_correct=False, points=Decimal("-0.50")
    )
    answer.refresh_from_db()
    assert answer.points == Decimal("-0.50")


# --- Cascade ------------------------------------------------------------------------------


def test_deleting_an_attempt_deletes_its_drawn_questions_and_answers(quiz, student, question):
    attempt = start_attempt(quiz, student)
    AttemptQuestion.objects.create(attempt=attempt, question=question, position=1)
    AttemptAnswer.objects.create(
        attempt=attempt, question=question, choice=None, is_correct=False, points=Decimal("0")
    )

    attempt.delete()

    assert not AttemptQuestion.objects.exists()
    assert not AttemptAnswer.objects.exists()
    assert Question.objects.filter(pk=question.pk).exists()
