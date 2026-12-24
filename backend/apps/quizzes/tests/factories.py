"""Small helpers shared by the quizzes tests."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.quizzes.models import Choice, Question, Quiz, QuizDrawRule

User = get_user_model()


def make_user(username, role="TEACHER"):
    return User.objects.create(username=username, role=role)


def api_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def quiz_body(**overrides):
    """A valid body for POST /api/quizzes/."""
    body = {
        "title": "Web basics",
        "description": "HTTP, SQL, JS",
        "duration_seconds": 600,
        "points_correct": "2.00",
        "points_wrong": "-0.50",
        "max_attempts": 2,
        "draw": {"EASY": 2, "MEDIUM": 1, "HARD": 1},
    }
    body.update(overrides)
    return body


def make_quiz(owner, draw=None, **overrides):
    """A quiz made directly in the database (not through the API)."""
    values = {
        "owner": owner,
        "title": "Web basics",
        "duration_seconds": 600,
        "points_correct": Decimal("2.00"),
        "points_wrong": Decimal("-0.50"),
    }
    values.update(overrides)
    quiz = Quiz.objects.create(**values)
    for level, count in (draw or {}).items():
        QuizDrawRule.objects.create(quiz=quiz, difficulty=level, count=count)
    return quiz


def add_question(quiz, difficulty="EASY", text="What does HTTP stand for?"):
    """A question with 3 choices; the one at position 1 is the correct one."""
    question = Question.objects.create(quiz=quiz, text=text, difficulty=difficulty)
    Choice.objects.create(question=question, text="right", is_correct=True, position=1)
    Choice.objects.create(question=question, text="wrong", position=2)
    Choice.objects.create(question=question, text="also wrong", position=3)
    return question


def question_body(**overrides):
    """A valid body for POST /api/quizzes/{id}/questions/."""
    body = {
        "text": "What does HTTP stand for?",
        "difficulty": "EASY",
        "choices": [
            {"text": "HyperText Transfer Protocol", "is_correct": True},
            {"text": "High Transfer Text Process", "is_correct": False},
        ],
    }
    body.update(overrides)
    return body
