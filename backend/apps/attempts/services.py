"""Business rules for attempts.

Pure functions (no database, no clock, no randomness unless injected): compute_score,
is_within_deadline, draw_questions, validate_answers. The rest talks to the database.
"""

import logging
import random
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Prefetch, prefetch_related_objects
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.quizzes.models import Choice, Question, Quiz, QuizStatus

from .exceptions import AttemptClosed, AttemptExpired, MaxAttemptsReached, QuizNotOpen
from .models import Attempt, AttemptAnswer, AttemptQuestion, AttemptStatus

logger = logging.getLogger(__name__)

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
    # A PUBLISHED quiz is checked when it is published (publish_blocked). If its questions are
    # still not drawable here, the data is inconsistent: refuse cleanly, never 500 and never
    # an attempt without questions.
    if sum(counts.values()) == 0:
        logger.error("Quiz %s is PUBLISHED but has no draw rule", quiz.pk)
        raise QuizNotOpen("This quiz has no questions to draw yet.")
    try:
        question_ids = draw_questions(pool, counts, rng)
    except NotEnoughQuestions as exc:
        logger.error("Quiz %s is PUBLISHED but cannot be drawn: %s", quiz.pk, exc)
        raise QuizNotOpen("This quiz does not have enough questions yet.") from exc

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


# --- Submitting an attempt -----------------------------------------------------------------


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_answers(raw, drawn_choices) -> dict:
    """Check the body of a submission and return {question_id: choice_id or None}.

    raw:           the request body, expected to look like
                   {"answers": [{"question_id": 5, "choice_id": 9}, ...]}
    drawn_choices: {question_id: {choice ids}} for the questions drawn for this attempt.

    A question that is not listed is blank, and so is `"choice_id": null`. Raises a 400
    that lists every problem found, not only the first.
    """
    answers = raw.get("answers") if isinstance(raw, Mapping) else None
    if not isinstance(answers, list):
        raise ValidationError({"answers": ["A list of answers is required."]})

    chosen, errors = {}, []
    for index, item in enumerate(answers):
        where = f"answers[{index}]"
        if not isinstance(item, Mapping):
            errors.append(f"{where}: must be an object with question_id and choice_id.")
            continue
        question_id, choice_id = item.get("question_id"), item.get("choice_id")
        if not _is_int(question_id):
            errors.append(f"{where}: question_id must be an integer.")
        elif choice_id is not None and not _is_int(choice_id):
            errors.append(f"{where}: choice_id must be an integer or null.")
        elif question_id not in drawn_choices:
            errors.append(f"{where}: question {question_id} is not part of this attempt.")
        elif question_id in chosen:
            errors.append(f"{where}: question {question_id} appears more than once.")
        elif choice_id is not None and choice_id not in drawn_choices[question_id]:
            errors.append(f"{where}: choice {choice_id} does not belong to question {question_id}.")
        else:
            chosen[question_id] = choice_id
    if errors:
        raise ValidationError({"answers": errors})
    return chosen


def _grade_and_close(attempt, body, now) -> None:
    """Validate, score and save a submission. The caller holds the lock on the attempt."""
    drawn_ids = list(
        attempt.attempt_questions.order_by("position").values_list("question_id", flat=True)
    )
    correctness = {question_id: {} for question_id in drawn_ids}  # {question: {choice: is_correct}}
    for choice_id, question_id, is_correct in Choice.objects.filter(
        question_id__in=drawn_ids
    ).values_list("id", "question_id", "is_correct"):
        correctness[question_id][choice_id] = is_correct

    chosen = validate_answers(body, {q: set(choices) for q, choices in correctness.items()})

    outcomes = [None if chosen.get(q) is None else correctness[q][chosen[q]] for q in drawn_ids]
    result = compute_score(outcomes, attempt.quiz.points_correct, attempt.quiz.points_wrong)

    AttemptAnswer.objects.bulk_create(
        AttemptAnswer(
            attempt=attempt,
            question_id=question_id,
            choice_id=chosen.get(question_id),
            is_correct=outcome is True,
            points=points,
        )
        for question_id, outcome, points in zip(
            drawn_ids, outcomes, result.answer_points, strict=True
        )
    )
    attempt.status = AttemptStatus.SUBMITTED
    attempt.submitted_at = now
    attempt.score = result.score
    attempt.save(update_fields=["status", "submitted_at", "score"])


def submit_attempt(student, attempt_id, body, now=None):
    """Grade the student's attempt. Returns the SUBMITTED attempt.

    Order of the rules: not yours 404, already finished 409 attempt_closed, too late 409
    attempt_expired, bad body 400, then score and save.
    """
    now = now or timezone.now()

    with transaction.atomic():
        # The row lock makes a second, simultaneous submit wait here, then find it SUBMITTED.
        # of=("self",) locks only the attempt, not the quiz row that select_related joins.
        attempt = (
            Attempt.objects.select_for_update(of=("self",))
            .select_related("quiz")
            .filter(pk=attempt_id, student=student)
            .first()
        )
        if attempt is None:
            raise NotFound("Attempt not found.")
        if attempt.status != AttemptStatus.IN_PROGRESS:
            raise AttemptClosed()

        expired = expire_if_overdue(attempt, now)
        if not expired:
            _grade_and_close(attempt, body, now)

    # Raised after the block on purpose: inside it, the rollback would undo the EXPIRED status.
    if expired:
        raise AttemptExpired()
    return attempt


def prefetch_result_relations(attempt) -> None:
    """Load everything the result shape needs in a fixed number of queries."""
    prefetch_related_objects(
        [attempt],
        "attempt_questions",
        Prefetch("answers", queryset=AttemptAnswer.objects.select_related("question")),
        Prefetch("answers__question__choices", queryset=Choice.objects.order_by("position")),
    )
