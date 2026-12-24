import pytest

from apps.quizzes.services import check_choices, check_draw, locked_fields

# --- check_draw ---------------------------------------------------------------------------


def test_a_full_draw_map_is_accepted():
    clean, errors = check_draw({"EASY": 4, "MEDIUM": 3, "HARD": 3})
    assert errors == [] and clean == {"EASY": 4, "MEDIUM": 3, "HARD": 3}


def test_a_missing_level_means_zero_and_an_empty_map_is_all_zero():
    assert check_draw({"HARD": 2})[0] == {"EASY": 0, "MEDIUM": 0, "HARD": 2}
    assert check_draw({})[0] == {"EASY": 0, "MEDIUM": 0, "HARD": 0}


def test_the_limits_of_a_draw_count_are_allowed():
    assert check_draw({"EASY": 0, "HARD": 50})[1] == []


@pytest.mark.parametrize(
    "bad",
    [
        {"EASY": -1},
        {"EASY": 51},
        {"EASY": 1.5},
        {"EASY": "3"},
        {"EASY": True},
        {"EASY": None},
        {"EXPERT": 1},
        {"easy": 1},
    ],
)
def test_a_bad_draw_entry_is_refused(bad):
    clean, errors = check_draw(bad)
    assert clean is None and len(errors) == 1


@pytest.mark.parametrize("bad", [None, [], "EASY", 5, [("EASY", 1)]])
def test_a_draw_that_is_not_an_object_is_refused(bad):
    assert check_draw(bad)[0] is None


def test_every_bad_draw_entry_is_reported():
    assert len(check_draw({"EASY": -1, "HARD": 99, "X": 1})[1]) == 3


# --- check_choices ------------------------------------------------------------------------


def choice(text, is_correct=False):
    return {"text": text, "is_correct": is_correct}


def test_two_choices_with_one_correct_are_accepted():
    clean, errors = check_choices([choice("A", True), choice("B")])
    assert errors == [] and clean == [choice("A", True), choice("B")]


def test_four_choices_are_accepted_and_texts_are_trimmed():
    clean, errors = check_choices([choice("  A ", True), choice("B"), choice("C"), choice("D")])
    assert errors == [] and clean[0]["text"] == "A"


@pytest.mark.parametrize("count", [0, 1, 5])
def test_the_number_of_choices_must_be_2_to_4(count):
    raw = [choice(f"c{i}", i == 0) for i in range(count)]
    assert "between 2 and 4" in check_choices(raw)[1][0]


@pytest.mark.parametrize("correct", [0, 2, 3])
def test_exactly_one_choice_must_be_correct(correct):
    raw = [choice(f"c{i}", i < correct) for i in range(3)]
    assert check_choices(raw)[1] == ["Exactly one choice must be correct."]


def test_texts_equal_ignoring_capitals_are_refused():
    errors = check_choices([choice("HTTP", True), choice("http")])[1]
    assert errors == ["Choice texts must be different (capital letters do not count)."]


def test_texts_equal_only_after_trimming_are_refused():
    assert check_choices([choice("HTTP", True), choice(" HTTP ")])[0] is None


@pytest.mark.parametrize(
    "bad_item",
    [
        "x",
        {"is_correct": True},
        {"text": "", "is_correct": True},
        {"text": "   ", "is_correct": True},
        {"text": 5, "is_correct": True},
        {"text": "A" * 201, "is_correct": True},
        {"text": "A"},
        {"text": "A", "is_correct": "true"},
        {"text": "A", "is_correct": 1},
    ],
)
def test_a_malformed_choice_is_refused(bad_item):
    assert check_choices([bad_item, choice("B")])[0] is None


def test_a_text_of_200_characters_is_the_longest_allowed():
    assert check_choices([choice("A" * 200, True), choice("B")])[1] == []


@pytest.mark.parametrize("bad", [None, {}, "A", 3])
def test_choices_that_are_not_a_list_are_refused(bad):
    assert check_choices(bad)[0] is None


def test_every_bad_choice_is_reported_not_only_the_first():
    errors = check_choices([{"text": ""}, "x", choice("C"), choice("D"), choice("E")])[1]
    assert len(errors) == 3  # wrong count, choice 1, choice 2


# --- locked_fields ------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["PUBLISHED", "CLOSED"])
def test_after_the_draft_only_title_and_description_may_change(status):
    body = {"title": "x", "description": "y", "duration_seconds": 1, "draw": {}, "nonsense": 1}
    assert locked_fields(status, body) == ["draw", "duration_seconds"]


def test_a_draft_may_change_everything():
    assert locked_fields("DRAFT", {"duration_seconds": 1, "draw": {}, "max_attempts": 3}) == []


def test_title_and_description_are_never_locked():
    assert locked_fields("CLOSED", {"title": "x", "description": "y"}) == []


@pytest.mark.parametrize("body", [None, [], "x", 5])
def test_a_body_that_is_not_an_object_locks_nothing(body):
    assert locked_fields("PUBLISHED", body) == []
