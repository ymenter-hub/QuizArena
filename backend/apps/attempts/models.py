from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class AttemptStatus(models.TextChoices):
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    SUBMITTED = "SUBMITTED", "Submitted"
    EXPIRED = "EXPIRED", "Expired"


class Attempt(models.Model):
    # PROTECT: a quiz that has attempts can never be deleted by accident.
    quiz = models.ForeignKey("quizzes.Quiz", on_delete=models.PROTECT, related_name="attempts")
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attempts"
    )
    status = models.CharField(
        max_length=11, choices=AttemptStatus.choices, default=AttemptStatus.IN_PROGRESS
    )
    started_at = models.DateTimeField(default=timezone.now)
    # Stored, not computed: editing the quiz later must not move a running deadline.
    deadline_at = models.DateTimeField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["quiz", "student", "status"], name="att_quiz_student_status_idx"),
            models.Index(fields=["status", "deadline_at"], name="att_status_deadline_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["quiz", "student"],
                condition=Q(status="IN_PROGRESS"),
                name="one_in_progress_attempt_per_student_and_quiz",
            ),
        ]


class AttemptQuestion(models.Model):
    """The questions drawn for one attempt, in the order the student sees them."""

    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="attempt_questions")
    question = models.ForeignKey(
        "quizzes.Question", on_delete=models.PROTECT, related_name="attempt_questions"
    )
    position = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["attempt", "question"], name="one_row_per_drawn_question"
            ),
        ]


class AttemptAnswer(models.Model):
    """Created at submit. choice is NULL for a blank answer; a blank is never correct."""

    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(
        "quizzes.Question", on_delete=models.PROTECT, related_name="attempt_answers"
    )
    choice = models.ForeignKey(
        "quizzes.Choice",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="attempt_answers",
    )
    is_correct = models.BooleanField(default=False)
    points = models.DecimalField(max_digits=4, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["attempt", "question"], name="one_answer_per_question"),
            models.CheckConstraint(
                condition=Q(choice__isnull=False) | Q(is_correct=False),
                name="a_blank_answer_is_never_correct",
            ),
        ]
