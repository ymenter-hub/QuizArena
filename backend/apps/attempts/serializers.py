from decimal import Decimal

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.quizzes.models import Choice

from .models import Attempt, AttemptAnswer, AttemptQuestion


class DrawnChoiceSerializer(serializers.ModelSerializer):
    """A choice as a student sees it: no `is_correct`, ever, while the attempt is open."""

    class Meta:
        model = Choice
        fields = ("id", "text")
        read_only_fields = fields


class DrawnQuestionSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="question_id", read_only=True)
    text = serializers.CharField(source="question.text", read_only=True)
    difficulty = serializers.CharField(source="question.difficulty", read_only=True)
    choices = DrawnChoiceSerializer(source="question.choices", many=True, read_only=True)

    class Meta:
        model = AttemptQuestion
        fields = ("id", "position", "text", "difficulty", "choices")
        read_only_fields = fields


class AttemptInProgressSerializer(serializers.ModelSerializer):
    """The in-progress shape: the questions without answers and the server's clock."""

    quiz_id = serializers.IntegerField(read_only=True)
    server_time = serializers.SerializerMethodField()
    remaining_seconds = serializers.SerializerMethodField()
    questions = DrawnQuestionSerializer(source="attempt_questions", many=True, read_only=True)

    class Meta:
        model = Attempt
        fields = (
            "id",
            "quiz_id",
            "status",
            "started_at",
            "deadline_at",
            "server_time",
            "remaining_seconds",
            "questions",
        )
        read_only_fields = fields

    def _now(self):
        # The view passes one `now` so server_time and remaining_seconds agree exactly.
        return self.context.get("now") or timezone.now()

    def get_server_time(self, attempt) -> str:
        return serializers.DateTimeField().to_representation(self._now())

    def get_remaining_seconds(self, attempt) -> int:
        return max(0, int((attempt.deadline_at - self._now()).total_seconds()))


# --- Submit: body (documentation only) and result ------------------------------------------


class AnswerItemSerializer(serializers.Serializer):
    question_id = serializers.IntegerField()
    choice_id = serializers.IntegerField(allow_null=True, required=False)


class SubmitAnswersSerializer(serializers.Serializer):
    """Describes the body in Swagger. The real checks are in services.validate_answers,
    because they must run after the 409 checks (a late submit with a bad body is a 409)."""

    answers = AnswerItemSerializer(many=True)


class CorrectionChoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Choice
        fields = ("id", "text", "is_correct")
        read_only_fields = fields


class CorrectionSerializer(serializers.ModelSerializer):
    question_id = serializers.IntegerField(read_only=True)
    text = serializers.CharField(source="question.text", read_only=True)
    selected_choice_id = serializers.IntegerField(source="choice_id", read_only=True)
    choices = CorrectionChoiceSerializer(source="question.choices", many=True, read_only=True)

    class Meta:
        model = AttemptAnswer
        fields = ("question_id", "text", "selected_choice_id", "is_correct", "points", "choices")
        read_only_fields = fields


def _money(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01")), "f")


class AttemptResultSerializer(serializers.ModelSerializer):
    """The result shape of a SUBMITTED attempt. Corrections are shown at once."""

    quiz_id = serializers.IntegerField(read_only=True)
    max_score = serializers.SerializerMethodField()
    correct_count = serializers.SerializerMethodField()
    wrong_count = serializers.SerializerMethodField()
    blank_count = serializers.SerializerMethodField()
    time_taken_seconds = serializers.SerializerMethodField()
    corrections = serializers.SerializerMethodField()

    class Meta:
        model = Attempt
        fields = (
            "id",
            "quiz_id",
            "status",
            "score",
            "max_score",
            "correct_count",
            "wrong_count",
            "blank_count",
            "started_at",
            "submitted_at",
            "time_taken_seconds",
            "corrections",
        )
        read_only_fields = fields

    def get_max_score(self, attempt) -> str:
        return _money(attempt.quiz.points_correct * len(attempt.attempt_questions.all()))

    def get_correct_count(self, attempt) -> int:
        return sum(1 for answer in attempt.answers.all() if answer.is_correct)

    def get_wrong_count(self, attempt) -> int:
        return sum(1 for a in attempt.answers.all() if a.choice_id is not None and not a.is_correct)

    def get_blank_count(self, attempt) -> int:
        return sum(1 for answer in attempt.answers.all() if answer.choice_id is None)

    def get_time_taken_seconds(self, attempt) -> int:
        return int((attempt.submitted_at - attempt.started_at).total_seconds())

    @extend_schema_field(CorrectionSerializer(many=True))
    def get_corrections(self, attempt):
        position = {aq.question_id: aq.position for aq in attempt.attempt_questions.all()}
        answers = sorted(attempt.answers.all(), key=lambda answer: position[answer.question_id])
        return CorrectionSerializer(answers, many=True, context=self.context).data
