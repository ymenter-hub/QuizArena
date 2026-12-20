from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


class QuizStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    PUBLISHED = "PUBLISHED", "Published"
    CLOSED = "CLOSED", "Closed"


class Difficulty(models.TextChoices):
    EASY = "EASY", "Easy"
    MEDIUM = "MEDIUM", "Medium"
    HARD = "HARD", "Hard"


class QuestionSource(models.TextChoices):
    MANUAL = "MANUAL", "Manual"
    IMPORT = "IMPORT", "Imported from a file"
    OPENTDB = "OPENTDB", "Open Trivia DB"


class Quiz(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quizzes"
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=9, choices=QuizStatus.choices, default=QuizStatus.DRAFT)
    duration_seconds = models.PositiveIntegerField(
        validators=[MinValueValidator(30), MaxValueValidator(10800)]
    )
    points_correct = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(Decimal("10"))],
    )
    points_wrong = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("-10")), MaxValueValidator(Decimal("0"))],
    )
    max_attempts = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1), MaxValueValidator(10)]
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["owner", "status"], name="quiz_owner_status_idx"),
            models.Index(fields=["status"], name="quiz_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(duration_seconds__gte=30, duration_seconds__lte=10800),
                name="quiz_duration_between_30_and_10800",
            ),
            models.CheckConstraint(
                condition=Q(points_correct__gt=0, points_correct__lte=10),
                name="quiz_points_correct_between_0_and_10",
            ),
            models.CheckConstraint(
                condition=Q(points_wrong__gte=-10, points_wrong__lte=0),
                name="quiz_points_wrong_between_minus_10_and_0",
            ),
            models.CheckConstraint(
                condition=Q(max_attempts__gte=1, max_attempts__lte=10),
                name="quiz_max_attempts_between_1_and_10",
            ),
        ]


class QuizDrawRule(models.Model):
    """How many questions of one difficulty each attempt draws."""

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="draw_rules")
    difficulty = models.CharField(max_length=6, choices=Difficulty.choices)
    count = models.PositiveSmallIntegerField(validators=[MaxValueValidator(50)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["quiz", "difficulty"], name="one_draw_rule_per_level"),
            models.CheckConstraint(
                condition=Q(count__gte=0, count__lte=50), name="draw_count_between_0_and_50"
            ),
        ]


class Question(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="questions")
    text = models.CharField(max_length=500)
    difficulty = models.CharField(max_length=6, choices=Difficulty.choices)
    source = models.CharField(
        max_length=7, choices=QuestionSource.choices, default=QuestionSource.MANUAL
    )

    class Meta:
        indexes = [models.Index(fields=["quiz", "difficulty"], name="question_quiz_difficulty_idx")]


class Choice(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="choices")
    text = models.CharField(max_length=200)
    is_correct = models.BooleanField(default=False)
    position = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            # At most one correct choice per question (the service checks "exactly one").
            models.UniqueConstraint(
                fields=["question"],
                condition=Q(is_correct=True),
                name="one_correct_choice_per_question",
            ),
            # "Texts distinct ignoring case", enforced by the database.
            models.UniqueConstraint(
                Lower("text"), "question", name="choice_text_unique_per_question_ignoring_case"
            ),
        ]
