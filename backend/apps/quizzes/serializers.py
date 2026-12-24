from decimal import Decimal

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User

from .models import Choice, Difficulty, Quiz
from .services import LEVELS, check_choices, check_draw


def _money(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01")), "f")


# --- Input: only checks the shape of the data, the rules are in services.py -----------------


@extend_schema_field(
    {
        "type": "object",
        "properties": {level: {"type": "integer", "minimum": 0, "maximum": 50} for level in LEVELS},
        "example": {"EASY": 4, "MEDIUM": 3, "HARD": 3},
    }
)
class DrawField(serializers.Field):
    """How many questions of each difficulty an attempt draws. A missing level means 0."""

    def to_internal_value(self, data):
        clean, errors = check_draw(data)
        if errors:
            raise serializers.ValidationError(errors)
        return clean


class ChoiceInputSerializer(serializers.Serializer):
    """Documentation of one choice in a request. The real checks are in check_choices."""

    text = serializers.CharField(max_length=200)
    is_correct = serializers.BooleanField()


@extend_schema_field(ChoiceInputSerializer(many=True))
class ChoicesField(serializers.Field):
    """2 to 4 choices, exactly one correct."""

    def to_internal_value(self, data):
        clean, errors = check_choices(data)
        if errors:
            raise serializers.ValidationError(errors)
        return clean


class QuizWriteSerializer(serializers.ModelSerializer):
    """The limits (30 to 10800 s, points, 1 to 10 attempts) come from the model's validators."""

    draw = DrawField(required=False)

    class Meta:
        model = Quiz
        fields = (
            "title",
            "description",
            "duration_seconds",
            "points_correct",
            "points_wrong",
            "max_attempts",
            "draw",
        )


class QuestionWriteSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=500)
    difficulty = serializers.ChoiceField(choices=Difficulty.choices)
    choices = ChoicesField()


# --- Output --------------------------------------------------------------------------------


class OwnerSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username")
        read_only_fields = fields


class QuizSerializer(serializers.ModelSerializer):
    """The quiz object. `pool` is for teachers, `my_*` for students (see to_representation)."""

    owner = OwnerSerializer(read_only=True)
    draw = serializers.SerializerMethodField()
    questions_per_attempt = serializers.SerializerMethodField()
    max_score = serializers.SerializerMethodField()
    pool = serializers.SerializerMethodField()
    my_attempts_used = serializers.SerializerMethodField()
    my_best_score = serializers.SerializerMethodField()

    class Meta:
        model = Quiz
        fields = (
            "id",
            "title",
            "description",
            "status",
            "duration_seconds",
            "points_correct",
            "points_wrong",
            "max_attempts",
            "draw",
            "questions_per_attempt",
            "max_score",
            "owner",
            "created_at",
            "pool",
            "my_attempts_used",
            "my_best_score",
        )
        read_only_fields = fields

    def _draw(self, quiz) -> dict:
        counts = {rule.difficulty: rule.count for rule in quiz.draw_rules.all()}
        return {level: counts.get(level, 0) for level in LEVELS}

    def get_draw(self, quiz) -> dict:
        return self._draw(quiz)

    def get_questions_per_attempt(self, quiz) -> int:
        return sum(self._draw(quiz).values())

    def get_max_score(self, quiz) -> str:
        return _money(quiz.points_correct * sum(self._draw(quiz).values()))

    def get_pool(self, quiz) -> dict:
        return {level: getattr(quiz, f"pool_{level.lower()}", 0) for level in LEVELS}

    def get_my_attempts_used(self, quiz) -> int:
        return getattr(quiz, "attempts_used", 0)

    def get_my_best_score(self, quiz) -> str | None:
        best = getattr(quiz, "best_score", None)
        return None if best is None else _money(best)

    def to_representation(self, quiz):
        data = super().to_representation(quiz)
        if self.context["request"].user.role == User.Role.TEACHER:
            del data["my_attempts_used"], data["my_best_score"]
        else:
            del data["pool"]
        return data


class QuestionChoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Choice
        fields = ("id", "text", "is_correct")
        read_only_fields = fields


class QuestionSerializer(serializers.Serializer):
    """A question as its owner sees it: with the correct choice."""

    id = serializers.IntegerField(read_only=True)
    text = serializers.CharField(read_only=True)
    difficulty = serializers.CharField(read_only=True)
    source = serializers.CharField(read_only=True)
    choices = QuestionChoiceSerializer(many=True, read_only=True)
