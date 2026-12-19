from decimal import Decimal

import pytest

from apps.attempts.services import compute_score

RIGHT = Decimal("2.00")
WRONG = Decimal("-0.50")


def test_all_correct():
    result = compute_score([True, True, True], RIGHT, WRONG)
    assert result.score == Decimal("6.00")
    assert (result.correct_count, result.wrong_count, result.blank_count) == (3, 0, 0)


def test_all_wrong_is_floored_at_zero():
    result = compute_score([False, False, False], RIGHT, WRONG)
    assert result.score == Decimal("0.00")
    assert result.wrong_count == 3
    # the floor applies to the total, each answer keeps its own negative points
    assert result.answer_points == [Decimal("-0.50")] * 3


def test_blank_counts_for_zero():
    result = compute_score([None, None], RIGHT, WRONG)
    assert result.score == Decimal("0.00")
    assert result.blank_count == 2
    assert result.answer_points == [Decimal("0.00"), Decimal("0.00")]


def test_mixed_answers_example_from_the_contract():
    # 7 right, 2 wrong, 1 blank with +2 / -0.5 gives 13.00
    outcomes = [True] * 7 + [False] * 2 + [None]
    result = compute_score(outcomes, RIGHT, WRONG)
    assert result.score == Decimal("13.00")
    assert (result.correct_count, result.wrong_count, result.blank_count) == (7, 2, 1)


def test_wrong_answers_can_cancel_a_right_one_but_never_go_below_zero():
    # +2 and five times -0.5 would be -0.5 without the floor
    result = compute_score([True] + [False] * 5, RIGHT, WRONG)
    assert result.score == Decimal("0.00")


def test_other_scale_is_respected():
    result = compute_score([True, True, False], Decimal("1"), Decimal("-0.25"))
    assert result.score == Decimal("1.75")


def test_answer_points_keep_the_input_order():
    result = compute_score([False, True, None], RIGHT, WRONG)
    assert result.answer_points == [Decimal("-0.50"), Decimal("2.00"), Decimal("0.00")]


def test_no_questions_gives_zero():
    result = compute_score([], RIGHT, WRONG)
    assert result.score == Decimal("0.00")


def test_float_points_are_refused():
    with pytest.raises(TypeError):
        compute_score([True], 2.0, WRONG)
