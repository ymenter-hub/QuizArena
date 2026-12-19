from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.quizzes.models import Choice, Difficulty, Question, Quiz, QuizDrawRule, QuizStatus

User = get_user_model()


def make_quiz(**overrides):
    owner = User.objects.get_or_create(username="teacher", defaults={"role": "TEACHER"})[0]
    values = {
        "owner": owner,
        "title": "Web basics",
        "duration_seconds": 600,
        "points_correct": Decimal("2.00"),
        "points_wrong": Decimal("-0.50"),
    }
    values.update(overrides)
    return Quiz.objects.create(**values)


def make_question(quiz, text="What does HTTP stand for?"):
    return Question.objects.create(quiz=quiz, text=text, difficulty=Difficulty.EASY)


def refused_by_the_database(**create_kwargs):
    """True when the database (not Python) refuses to insert these values."""
    with pytest.raises(IntegrityError), transaction.atomic():
        make_quiz(**create_kwargs)


# --- Quiz ---------------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_new_quiz_is_a_draft_with_one_attempt_allowed():
    quiz = make_quiz()
    assert quiz.status == QuizStatus.DRAFT
    assert quiz.max_attempts == 1
    assert quiz.description == ""
    assert quiz.created_at is not None


@pytest.mark.django_db
@pytest.mark.parametrize(
    "bad_values",
    [
        {"duration_seconds": 29},
        {"duration_seconds": 10801},
        {"points_correct": Decimal("0.00")},
        {"points_correct": Decimal("10.01")},
        {"points_wrong": Decimal("0.01")},
        {"points_wrong": Decimal("-10.01")},
        {"max_attempts": 0},
        {"max_attempts": 11},
    ],
)
def test_the_database_refuses_values_outside_the_contract_limits(bad_values):
    refused_by_the_database(**bad_values)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "edge_values",
    [
        {"duration_seconds": 30},
        {"duration_seconds": 10800},
        {"points_correct": Decimal("0.01")},
        {"points_correct": Decimal("10.00")},
        {"points_wrong": Decimal("0.00")},
        {"points_wrong": Decimal("-10.00")},
        {"max_attempts": 1},
        {"max_attempts": 10},
    ],
)
def test_the_limits_themselves_are_allowed(edge_values):
    assert make_quiz(**edge_values).pk is not None


@pytest.mark.django_db
def test_validators_catch_bad_values_before_the_database_does():
    # full_clean() is what serializers and forms rely on: a friendly error, not an IntegrityError
    quiz = Quiz(
        owner=User.objects.create(username="t", role="TEACHER"),
        title="x",
        duration_seconds=10,
        points_correct=Decimal("2.00"),
        points_wrong=Decimal("1.00"),
        max_attempts=50,
    )
    with pytest.raises(ValidationError) as error:
        quiz.full_clean()
    assert set(error.value.message_dict) == {"duration_seconds", "points_wrong", "max_attempts"}


# --- QuizDrawRule -------------------------------------------------------------------------


@pytest.mark.django_db
def test_one_draw_rule_per_difficulty():
    quiz = make_quiz()
    QuizDrawRule.objects.create(quiz=quiz, difficulty=Difficulty.EASY, count=4)
    with pytest.raises(IntegrityError), transaction.atomic():
        QuizDrawRule.objects.create(quiz=quiz, difficulty=Difficulty.EASY, count=2)
    QuizDrawRule.objects.create(quiz=quiz, difficulty=Difficulty.HARD, count=2)


@pytest.mark.django_db
def test_draw_count_goes_from_0_to_50():
    quiz = make_quiz()
    QuizDrawRule.objects.create(quiz=quiz, difficulty=Difficulty.EASY, count=0)
    QuizDrawRule.objects.create(quiz=quiz, difficulty=Difficulty.MEDIUM, count=50)
    with pytest.raises(IntegrityError), transaction.atomic():
        QuizDrawRule.objects.create(quiz=quiz, difficulty=Difficulty.HARD, count=51)


# --- Choice -------------------------------------------------------------------------------


@pytest.mark.django_db
def test_a_question_cannot_have_two_correct_choices():
    question = make_question(make_quiz())
    Choice.objects.create(question=question, text="A", is_correct=True, position=1)
    Choice.objects.create(question=question, text="B", is_correct=False, position=2)
    Choice.objects.create(question=question, text="C", is_correct=False, position=3)
    with pytest.raises(IntegrityError), transaction.atomic():
        Choice.objects.create(question=question, text="D", is_correct=True, position=4)


@pytest.mark.django_db
def test_each_question_has_its_own_correct_choice():
    quiz = make_quiz()
    for text in ("Q1", "Q2"):
        question = make_question(quiz, text)
        Choice.objects.create(question=question, text="yes", is_correct=True, position=1)


@pytest.mark.django_db
def test_choice_texts_are_distinct_ignoring_case():
    question = make_question(make_quiz())
    Choice.objects.create(question=question, text="HTTP", position=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        Choice.objects.create(question=question, text="http", position=2)


@pytest.mark.django_db
def test_the_same_choice_text_is_fine_on_another_question():
    quiz = make_quiz()
    for text in ("Q1", "Q2"):
        Choice.objects.create(question=make_question(quiz, text), text="True", position=1)


# --- Cascade ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_deleting_a_quiz_deletes_its_rules_questions_and_choices():
    quiz = make_quiz()
    QuizDrawRule.objects.create(quiz=quiz, difficulty=Difficulty.EASY, count=1)
    question = make_question(quiz)
    Choice.objects.create(question=question, text="A", is_correct=True, position=1)

    quiz.delete()

    assert not QuizDrawRule.objects.exists()
    assert not Question.objects.exists()
    assert not Choice.objects.exists()
