import pytest
from rest_framework.test import APIClient

from apps.quizzes import services
from apps.quizzes.exceptions import QuizLocked
from apps.quizzes.models import Choice, Question, Quiz, QuizStatus

from .factories import add_question, api_for, make_quiz, make_user, question_body


def questions_url(quiz):
    return f"/api/quizzes/{quiz.id}/questions/"


def question_url(quiz, question):
    return f"/api/quizzes/{quiz.id}/questions/{question.id}/"


@pytest.fixture
def teacher(db):
    return make_user("teacher")


@pytest.fixture
def quiz(teacher):
    return make_quiz(teacher)


def choice(text, is_correct=False):
    return {"text": text, "is_correct": is_correct}


# --- who may do what ----------------------------------------------------------------------


def test_anonymous_is_401(quiz):
    client = APIClient()
    assert client.get(questions_url(quiz)).status_code == 401
    assert client.post(questions_url(quiz), question_body(), format="json").status_code == 401


def test_a_student_is_403(quiz):
    client = api_for(make_user("sam", "STUDENT"))
    assert client.get(questions_url(quiz)).status_code == 403
    assert client.post(questions_url(quiz), question_body(), format="json").status_code == 403


def test_another_teacher_gets_404_for_every_question_endpoint(quiz):
    question = add_question(quiz)
    client = api_for(make_user("other"))
    assert client.get(questions_url(quiz)).status_code == 404
    assert client.post(questions_url(quiz), question_body(), format="json").status_code == 404
    assert client.get(question_url(quiz, question)).status_code == 404
    assert (
        client.patch(question_url(quiz, question), {"text": "x"}, format="json").status_code == 404
    )
    assert client.delete(question_url(quiz, question)).status_code == 404
    assert Question.objects.filter(pk=question.pk).exists()


def test_an_unknown_quiz_is_404(teacher):
    assert api_for(teacher).get("/api/quizzes/99999/questions/").status_code == 404


def test_a_question_of_another_quiz_is_404_even_for_its_owner(teacher, quiz):
    elsewhere = add_question(make_quiz(teacher, title="Other quiz"))
    assert api_for(teacher).get(question_url(quiz, elsewhere)).status_code == 404


# --- create -------------------------------------------------------------------------------


def test_a_question_is_created_with_its_choices_in_order(teacher, quiz):
    response = api_for(teacher).post(questions_url(quiz), question_body(), format="json")

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "text", "difficulty", "source", "choices"}
    assert (body["difficulty"], body["source"]) == ("EASY", "MANUAL")
    assert [(c["text"], c["is_correct"]) for c in body["choices"]] == [
        ("HyperText Transfer Protocol", True),
        ("High Transfer Text Process", False),
    ]
    assert [c.position for c in Choice.objects.order_by("position")] == [1, 2]
    assert Question.objects.get(pk=body["id"]).quiz == quiz


def test_texts_are_trimmed(teacher, quiz):
    body = question_body(text="  Spaced out?  ", choices=[choice(" A ", True), choice(" B ")])
    data = api_for(teacher).post(questions_url(quiz), body, format="json").json()
    assert data["text"] == "Spaced out?"
    assert [c["text"] for c in data["choices"]] == ["A", "B"]


@pytest.mark.parametrize(
    "bad, field",
    [
        ({"choices": [choice("A", True)]}, "choices"),
        ({"choices": [choice(f"c{i}", i == 0) for i in range(5)]}, "choices"),
        ({"choices": [choice("A"), choice("B")]}, "choices"),
        ({"choices": [choice("A", True), choice("B", True)]}, "choices"),
        ({"choices": [choice("HTTP", True), choice("http")]}, "choices"),
        ({"choices": [choice("", True), choice("B")]}, "choices"),
        ({"choices": [choice("A" * 201, True), choice("B")]}, "choices"),
        ({"choices": "A,B"}, "choices"),
        ({"text": ""}, "text"),
        ({"text": "   "}, "text"),
        ({"text": "x" * 501}, "text"),
        ({"difficulty": "EXPERT"}, "difficulty"),
        ({"difficulty": "easy"}, "difficulty"),
    ],
)
def test_invalid_questions_are_a_400_and_nothing_is_saved(teacher, quiz, bad, field):
    response = api_for(teacher).post(questions_url(quiz), question_body(**bad), format="json")
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "validation_error" and field in body["errors"]
    assert not Question.objects.exists() and not Choice.objects.exists()


@pytest.mark.parametrize("missing", ["text", "difficulty", "choices"])
def test_every_field_is_required_on_create(teacher, quiz, missing):
    body = question_body()
    del body[missing]
    response = api_for(teacher).post(questions_url(quiz), body, format="json")
    assert response.status_code == 400 and missing in response.json()["errors"]


@pytest.mark.parametrize("status", [QuizStatus.PUBLISHED, QuizStatus.CLOSED])
def test_a_question_cannot_be_added_after_the_draft(teacher, status):
    quiz = make_quiz(teacher, status=status)
    response = api_for(teacher).post(questions_url(quiz), question_body(), format="json")
    assert (response.status_code, response.json()["code"]) == (409, "quiz_locked")
    assert not Question.objects.exists()


def test_the_lock_409_comes_before_the_validation_400(teacher):
    quiz = make_quiz(teacher, status=QuizStatus.PUBLISHED)
    response = api_for(teacher).post(questions_url(quiz), {"text": ""}, format="json")
    assert response.status_code == 409


# --- list and retrieve --------------------------------------------------------------------


def test_the_owner_lists_questions_with_is_correct_even_after_the_draft(teacher):
    quiz = make_quiz(teacher, status=QuizStatus.PUBLISHED)
    add_question(quiz, "EASY", "First")
    add_question(quiz, "HARD", "Second")

    body = api_for(teacher).get(questions_url(quiz)).json()

    assert body["count"] == 2
    assert [q["text"] for q in body["results"]] == ["First", "Second"]
    assert [c["is_correct"] for c in body["results"][0]["choices"]] == [True, False, False]


def test_the_list_can_be_filtered_by_difficulty(teacher, quiz):
    add_question(quiz, "EASY", "easy one")
    add_question(quiz, "HARD", "hard one")
    client = api_for(teacher)
    assert [
        q["text"] for q in client.get(questions_url(quiz) + "?difficulty=HARD").json()["results"]
    ] == ["hard one"]
    refused = client.get(questions_url(quiz) + "?difficulty=EXPERT")
    assert refused.status_code == 400 and "difficulty" in refused.json()["errors"]


def test_the_list_needs_a_constant_number_of_queries(teacher, quiz, django_assert_max_num_queries):
    for number in range(20):
        add_question(quiz, text=f"Question {number}")
    with django_assert_max_num_queries(5):
        assert api_for(teacher).get(questions_url(quiz)).json()["count"] == 20


def test_one_question_can_be_read(teacher, quiz):
    question = add_question(quiz)
    body = api_for(teacher).get(question_url(quiz, question)).json()
    assert body["id"] == question.id and len(body["choices"]) == 3


# --- update -------------------------------------------------------------------------------


def test_text_and_difficulty_can_change_without_touching_the_choices(teacher, quiz):
    question = add_question(quiz)
    before = list(question.choices.values_list("id", flat=True))

    response = api_for(teacher).patch(
        question_url(quiz, question), {"text": "New text", "difficulty": "HARD"}, format="json"
    )

    assert response.status_code == 200
    assert (response.json()["text"], response.json()["difficulty"]) == ("New text", "HARD")
    assert list(question.choices.values_list("id", flat=True)) == before


def test_patching_choices_replaces_all_of_them(teacher, quiz):
    question = add_question(quiz)
    old_ids = set(question.choices.values_list("id", flat=True))
    new = [choice("Yes", False), choice("No", True)]

    response = api_for(teacher).patch(question_url(quiz, question), {"choices": new}, format="json")

    assert response.status_code == 200
    assert [(c["text"], c["is_correct"]) for c in response.json()["choices"]] == [
        ("Yes", False),
        ("No", True),
    ]
    assert not Choice.objects.filter(pk__in=old_ids).exists()
    assert list(question.choices.order_by("position").values_list("position", flat=True)) == [1, 2]


def test_invalid_new_choices_are_a_400_and_the_old_ones_stay(teacher, quiz):
    question = add_question(quiz)
    response = api_for(teacher).patch(
        question_url(quiz, question), {"text": "Changed", "choices": [choice("A")]}, format="json"
    )
    assert response.status_code == 400
    question.refresh_from_db()
    assert question.text != "Changed" and question.choices.count() == 3


def test_a_question_cannot_be_edited_or_deleted_after_the_draft(teacher):
    quiz = make_quiz(teacher, status=QuizStatus.PUBLISHED)
    question = add_question(quiz)
    client = api_for(teacher)
    patch = client.patch(question_url(quiz, question), {"text": "x"}, format="json")
    delete = client.delete(question_url(quiz, question))
    assert (patch.status_code, delete.status_code) == (409, 409)
    assert patch.json()["code"] == delete.json()["code"] == "quiz_locked"
    assert Question.objects.filter(pk=question.pk).exists()


# --- delete -------------------------------------------------------------------------------


def test_a_question_is_deleted_with_its_choices(teacher, quiz):
    question = add_question(quiz)
    add_question(quiz, text="Stays")
    assert api_for(teacher).delete(question_url(quiz, question)).status_code == 204
    assert [q.text for q in Question.objects.all()] == ["Stays"]
    assert Choice.objects.count() == 3


# --- the service re-checks the lock itself ------------------------------------------------


def test_the_service_rechecks_the_lock_when_the_quiz_was_published_after_the_view_looked(teacher):
    quiz = make_quiz(teacher)  # the view saw a DRAFT ...
    question = add_question(quiz)
    Quiz.objects.filter(pk=quiz.pk).update(status=QuizStatus.PUBLISHED)  # ... then it was published
    with pytest.raises(QuizLocked):
        services.create_question(
            quiz.pk, question_body() | {"choices": [choice("A", True), choice("B")]}
        )
    with pytest.raises(QuizLocked):
        services.update_question(question, {"text": "x"})
    with pytest.raises(QuizLocked):
        services.delete_question(question)
    assert Question.objects.filter(pk=question.pk).exists()
