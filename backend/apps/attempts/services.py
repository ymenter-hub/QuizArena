"""Business rules for attempts.

Pure functions (no database, no clock, no randomness unless injected): compute_score,
is_within_deadline, draw_questions. The rest talks to the database.
"""

import random
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.quizzes.models import Question, Quiz, QuizStatus

from .exceptions import MaxAttemptsReached, QuizNotOpen
from .models import Attempt, AttemptQuestion, AttemptStatus

CENTS = Decimal("0.01")


@dataclass(frozen=True)
class ScoreResult:
    """What compute_score returns. `answer_points` is in the same order as the input."""

    score: Decimal
    correct_count: int
    wrong_count: int
    blank_count: int
    answer_points: list[Decimal]


def _to_decimal(value) -> Decimal:
    """Accept Decimal, int or str. Refuse float: Decimal(0.1) is not exactly 0.1."""
    if isinstance(value, float):
        raise TypeError("points must be Decimal, int or str, never float")
    return Decimal(value)


def compute_score(outcomes, points_correct, points_wrong) -> ScoreResult:
    """Score one attempt.

    outcomes: one item per question, in order.
        True  = the chosen option was correct
        False = the chosen option was wrong
        None  = blank (no answer)
    points_correct: points for a right answer (for example Decimal("2.00")).
    points_wrong: points for a wrong answer, zero or negative (for example Decimal("-0.50")).

    A blank is worth 0. The total is rounded to 2 decimals and floored at 0.
    """
    correct = _to_decimal(points_correct)
    wrong = _to_decimal(points_wrong)

    answer_points = []
    correct_count = wrong_count = blank_count = 0

    for outcome in outcomes:
        if outcome is None:
            blank_count += 1
            answer_points.append(Decimal("0.00"))
        elif outcome:
            correct_count += 1
            answer_points.append(correct.quantize(CENTS, ROUND_HALF_UP))
        else:
            wrong_count += 1
            answer_points.append(wrong.quantize(CENTS, ROUND_HALF_UP))

    total = sum(answer_points, Decimal("0.00"))
    score = max(total, Decimal("0.00"))

    return ScoreResult(
        score=score,
        correct_count=correct_count,
        wrong_count=wrong_count,
        blank_count=blank_count,
        answer_points=answer_points,
    )


# --- Timer rules ---------------------------------------------------------------------------


def is_within_deadline(now, deadline_at, margin_seconds) -> bool:
    """True while a submission is still accepted: now <= deadline_at + margin."""
    return now <= deadline_at + timedelta(seconds=margin_seconds)


def expire_if_overdue(attempt, now) -> bool:
    """Lazy expiry: close an IN_PROGRESS attempt whose deadline plus margin has passed.

    Returns True when this call expired it. The in-memory `attempt` always ends up showing
    the real state, even when another request finished it a moment earlier.
    """
    if attempt.status != AttemptStatus.IN_PROGRESS:
        return False
    if is_within_deadline(now, attempt.deadline_at, settings.ATTEMPT_NETWORK_MARGIN_SECONDS):
        return False

    # Compare-and-set in one SQL statement: never overwrites an attempt that was just submitted.
    changed = Attempt.objects.filter(pk=attempt.pk, status=AttemptStatus.IN_PROGRESS).update(
        status=AttemptStatus.EXPIRED, score=Decimal("0.00")
    )
    if changed:
        attempt.status = AttemptStatus.EXPIRED
        attempt.score = Decimal("0.00")
    else:
        attempt.refresh_from_db(fields=["status", "score", "submitted_at"])
    return bool(changed)


# --- Drawing the questions -----------------------------------------------------------------


class NotEnoughQuestions(ValueError):
    """A draw rule asks for more questions than the pool holds."""


def draw_questions(pool, counts, rng=None) -> list:
    """Pick the random questions of one attempt.

    pool:   {difficulty: [question ids]}
    counts: {difficulty: how many to draw}
    rng:    a random.Random; tests inject a seeded one, production uses a fresh one.

    Returns the ids in the order the student will see them: drawn level by level, then mixed.
    """
    rng = rng or random.Random()
    drawn = []
    for difficulty, count in sorted(counts.items()):
        if count == 0:
            continue
        available = sorted(pool.get(difficulty, []))
        if count > len(available):
            raise NotEnoughQuestions(f"{difficulty}: {count} requested, {len(available)} available")
        drawn.extend(rng.sample(available, count))
    rng.shuffle(drawn)
    return drawn


# --- Starting an attempt -------------------------------------------------------------------


def _find_in_progress(student, quiz):
    return Attempt.objects.filter(
        quiz=quiz, student=student, status=AttemptStatus.IN_PROGRESS
    ).first()


def start_attempt(student, quiz_id, now=None, rng=None):
    """Start, or resume, the student's attempt on a quiz. Returns (attempt, created).

    Order of the rules (see the contract): hidden quiz 404, lazy expiry, resume, quiz not open
    409, max attempts 409, then draw and create.
    """
    now = now or timezone.now()

    quiz = Quiz.objects.exclude(status=QuizStatus.DRAFT).filter(pk=quiz_id).first()
    if quiz is None:
        raise NotFound("Quiz not found.")

    open_attempt = _find_in_progress(student, quiz)
    if open_attempt is not None:
        expire_if_overdue(open_attempt, now)
        if open_attempt.status == AttemptStatus.IN_PROGRESS:
            return open_attempt, False  # resume: never a second draw

    if quiz.status != QuizStatus.PUBLISHED:
        raise QuizNotOpen()
    if Attempt.objects.filter(quiz=quiz, student=student).count() >= quiz.max_attempts:
        raise MaxAttemptsReached()

    pool = {}
    for question_id, difficulty in Question.objects.filter(quiz=quiz).values_list(
        "id", "difficulty"
    ):
        pool.setdefault(difficulty, []).append(question_id)
    counts = dict(quiz.draw_rules.values_list("difficulty", "count"))
    question_ids = draw_questions(pool, counts, rng)

    try:
        with transaction.atomic():
            attempt = Attempt.objects.create(
                quiz=quiz,
                student=student,
                started_at=now,
                deadline_at=now + timedelta(seconds=quiz.duration_seconds),
            )
            AttemptQuestion.objects.bulk_create(
                AttemptQuestion(attempt=attempt, question_id=question_id, position=position)
                for position, question_id in enumerate(question_ids, start=1)
            )
    except IntegrityError:
        # A parallel request won the race (the database allows one IN_PROGRESS attempt per
        # student and quiz): hand back that attempt instead of drawing twice.
        existing = _find_in_progress(student, quiz)
        if existing is None:
            raise
        return existing, False
    return attempt, True
