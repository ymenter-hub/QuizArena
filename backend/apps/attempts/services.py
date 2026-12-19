"""Business rules for attempts. Pure functions only: no database, no Django."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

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
