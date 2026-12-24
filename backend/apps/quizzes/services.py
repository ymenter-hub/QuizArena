"""Business rules for quizzes and questions.

Pure functions (no database): check_draw, check_choices, locked_fields.
The rest talks to the database. Each write re-reads the quiz row with a lock, so a quiz that
changes status at the same moment cannot be edited through a stale check.
"""

from collections.abc import Mapping

from django.db import transaction
from django.db.models import Count, Max, ProtectedError, Q
from rest_framework.exceptions import NotFound

from apps.accounts.models import User

from .exceptions import QuizHasAttempts, QuizLocked
from .models import Choice, Difficulty, Question, Quiz, QuizDrawRule, QuizStatus

LEVELS = [level.value for level in Difficulty]
LOCKED_AFTER_DRAFT = {"duration_seconds", "points_correct", "points_wrong", "max_attempts", "draw"}


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# --- Pure rules ----------------------------------------------------------------------------


def check_draw(raw):
    """Check a draw map. Returns (clean, errors); clean always has the 3 levels, missing = 0."""
    if not isinstance(raw, Mapping):
        return None, ['draw must be an object like {"EASY": 4, "MEDIUM": 3, "HARD": 3}.']
    clean, errors = dict.fromkeys(LEVELS, 0), []
    for level, count in raw.items():
        if level not in clean:
            errors.append(f"{level}: unknown difficulty (use EASY, MEDIUM or HARD).")
        elif not _is_int(count) or not 0 <= count <= 50:
            errors.append(f"{level}: must be a whole number from 0 to 50.")
        else:
            clean[level] = count
    return (None if errors else clean), errors


def check_choices(raw):
    """Check the choices of a question. Returns (clean, errors).

    2 to 4 choices, texts of 1 to 200 characters, exactly one correct, and no two texts equal
    when capital letters are ignored.
    """
    if not isinstance(raw, list):
        return None, ["choices must be a list."]
    errors, clean = [], []
    if not 2 <= len(raw) <= 4:
        errors.append("A question needs between 2 and 4 choices.")
    for number, item in enumerate(raw, start=1):
        where = f"choice {number}"
        if not isinstance(item, Mapping):
            errors.append(f"{where}: must be an object with text and is_correct.")
            continue
        text, is_correct = item.get("text"), item.get("is_correct")
        if not isinstance(text, str) or not text.strip():
            errors.append(f"{where}: text is required.")
        elif len(text.strip()) > 200:
            errors.append(f"{where}: text is longer than 200 characters.")
        elif not isinstance(is_correct, bool):
            errors.append(f"{where}: is_correct must be true or false.")
        else:
            clean.append({"text": text.strip(), "is_correct": is_correct})
    if len(clean) == len(raw):  # judge the set only when every choice is well formed
        if sum(choice["is_correct"] for choice in clean) != 1:
            errors.append("Exactly one choice must be correct.")
        texts = [choice["text"].casefold() for choice in clean]
        if len(set(texts)) != len(texts):
            errors.append("Choice texts must be different (capital letters do not count).")
    return (None if errors else clean), errors


def locked_fields(status, payload) -> list:
    """The fields of a PATCH body that a quiz in this status may not change."""
    if status == QuizStatus.DRAFT or not isinstance(payload, Mapping):
        return []
    return sorted(set(payload) & LOCKED_AFTER_DRAFT)


# --- Reading -------------------------------------------------------------------------------


def visible_quizzes(user):
    """The quizzes this user may see, with the numbers the quiz object needs, in few queries."""
    quizzes = Quiz.objects.select_related("owner").prefetch_related("draw_rules")
    if user.role == User.Role.TEACHER:
        pool = {
            f"pool_{level.lower()}": Count("questions", filter=Q(questions__difficulty=level))
            for level in LEVELS
        }
        return quizzes.filter(owner=user).annotate(**pool)
    mine = Q(attempts__student=user)
    return quizzes.filter(status__in=[QuizStatus.PUBLISHED, QuizStatus.CLOSED]).annotate(
        attempts_used=Count("attempts", filter=mine),
        best_score=Max("attempts__score", filter=mine & Q(attempts__status="SUBMITTED")),
    )


def owned_quiz(user, quiz_id):
    quiz = Quiz.objects.filter(pk=quiz_id, owner=user).first()
    if quiz is None:
        raise NotFound("Quiz not found.")
    return quiz


# --- Quiz writes ---------------------------------------------------------------------------


def _set_draw(quiz, draw) -> None:
    quiz.draw_rules.all().delete()
    QuizDrawRule.objects.bulk_create(
        QuizDrawRule(quiz=quiz, difficulty=level, count=count)
        for level, count in draw.items()
        if count > 0
    )


def create_quiz(owner, data):
    data = dict(data)
    draw = data.pop("draw", None)
    with transaction.atomic():
        quiz = Quiz.objects.create(owner=owner, **data)
        if draw:
            _set_draw(quiz, draw)
    return quiz


def update_quiz(quiz_id, data):
    data = dict(data)
    draw = data.pop("draw", None)
    with transaction.atomic():
        quiz = Quiz.objects.select_for_update().get(pk=quiz_id)
        payload = dict(data) if draw is None else {**data, "draw": draw}
        if locked_fields(quiz.status, payload):
            raise QuizLocked(
                "Only the title and description can change once the quiz is no longer a draft."
            )
        for field, value in data.items():
            setattr(quiz, field, value)
        if data:
            quiz.save(update_fields=list(data))
        if draw is not None:
            _set_draw(quiz, draw)
    return quiz


def delete_quiz(quiz) -> None:
    try:
        with transaction.atomic():
            locked = Quiz.objects.select_for_update().get(pk=quiz.pk)
            if locked.attempts.exists():
                raise QuizHasAttempts()
            locked.delete()
    except ProtectedError as exc:  # an attempt appeared at the very last moment
        raise QuizHasAttempts() from exc


# --- Question writes -----------------------------------------------------------------------


def ensure_draft(quiz) -> None:
    if quiz.status != QuizStatus.DRAFT:
        raise QuizLocked()


def _lock_draft_quiz(quiz_id):
    quiz = Quiz.objects.select_for_update().get(pk=quiz_id)
    ensure_draft(quiz)
    return quiz


def _set_choices(question, choices) -> None:
    question.choices.all().delete()
    Choice.objects.bulk_create(
        Choice(question=question, text=c["text"], is_correct=c["is_correct"], position=position)
        for position, c in enumerate(choices, start=1)
    )


def create_question(quiz_id, data):
    with transaction.atomic():
        quiz = _lock_draft_quiz(quiz_id)
        question = Question.objects.create(
            quiz=quiz, text=data["text"], difficulty=data["difficulty"]
        )
        _set_choices(question, data["choices"])
    return question


def update_question(question, data):
    with transaction.atomic():
        _lock_draft_quiz(question.quiz_id)
        changed = [field for field in ("text", "difficulty") if field in data]
        for field in changed:
            setattr(question, field, data[field])
        if changed:
            question.save(update_fields=changed)
        if "choices" in data:
            _set_choices(question, data["choices"])
    return question


def delete_question(question) -> None:
    with transaction.atomic():
        _lock_draft_quiz(question.quiz_id)
        question.delete()
