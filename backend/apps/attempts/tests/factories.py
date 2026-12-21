"""Small helpers shared by the attempts tests."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.quizzes.models import Choice, Difficulty, Question, Quiz, QuizDrawRule, QuizStatus

User = get_user_model()


def make_user(username, role="STUDENT"):
    return User.objects.create(username=username, role=role)


def make_quiz(owner=None, easy=5, medium=3, hard=2, draw=(2, 1, 1), **overrides):
    """A PUBLISHED quiz with a pool of questions (each with 3 choices) and a draw rule.

    In every question the choice at position 1 is the correct one.
    """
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
