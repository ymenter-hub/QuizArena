from django.utils import timezone
from rest_framework import serializers

from apps.quizzes.models import Choice

from .models import Attempt, AttemptQuestion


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
