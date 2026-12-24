from django.db.models import Prefetch
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsTeacher

from .exceptions import QuizLocked
from .models import Choice, Difficulty, Question, Quiz, QuizStatus
from .serializers import (
    QuestionSerializer,
    QuestionWriteSerializer,
    QuizSerializer,
    QuizWriteSerializer,
)
from .services import (
    create_question,
    create_quiz,
    delete_question,
    delete_quiz,
    ensure_draft,
    locked_fields,
    owned_quiz,
    update_question,
    update_quiz,
    visible_quizzes,
)


def _filter_value(request, name, allowed):
    """The optional ?name=VALUE filter, refused with a 400 when the value is unknown."""
    value = request.query_params.get(name)
    if value is not None and value not in allowed:
        raise ValidationError({name: [f"Use one of: {', '.join(allowed)}."]})
    return value


class QuizViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = QuizSerializer
    lookup_value_regex = "[0-9]+"
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [IsTeacher()]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation has no user
            return Quiz.objects.none()
        queryset = visible_quizzes(self.request.user)
        if self.action == "list":
            wanted = _filter_value(self.request, "status", QuizStatus.values)
            if wanted:
                queryset = queryset.filter(status=wanted)
        return queryset.order_by("-id")

    def _show(self, quiz_id):
        quiz = self.get_queryset().get(pk=quiz_id)
        return QuizSerializer(quiz, context=self.get_serializer_context()).data

    @extend_schema(
        parameters=[OpenApiParameter("status", enum=QuizStatus.values, required=False)],
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=QuizWriteSerializer, responses={201: QuizSerializer})
    def create(self, request):
        serializer = QuizWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quiz = create_quiz(request.user, serializer.validated_data)
        return Response(self._show(quiz.pk), status=status.HTTP_201_CREATED)

    @extend_schema(request=QuizWriteSerializer, responses={200: QuizSerializer})
    def partial_update(self, request, *args, **kwargs):
        quiz = self.get_object()  # 404: not yours
        if locked_fields(quiz.status, request.data):  # 409 comes before 400
            raise QuizLocked(
                "Only the title and description can change once the quiz is no longer a draft."
            )
        serializer = QuizWriteSerializer(quiz, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        update_quiz(quiz.pk, serializer.validated_data)
        return Response(self._show(quiz.pk))

    @extend_schema(responses={204: None})
    def destroy(self, request, *args, **kwargs):
        delete_quiz(self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)


class QuestionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Questions of one quiz. Teachers only, and only the owner (anyone else gets 404)."""

    permission_classes = [IsTeacher]
    serializer_class = QuestionSerializer
    lookup_url_kwarg = "question_id"
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def _quiz(self):
        return owned_quiz(self.request.user, self.kwargs["quiz_id"])

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Question.objects.none()
        queryset = Question.objects.filter(quiz=self._quiz()).prefetch_related(
            Prefetch("choices", queryset=Choice.objects.order_by("position"))
        )
        if self.action == "list":
            wanted = _filter_value(self.request, "difficulty", Difficulty.values)
            if wanted:
                queryset = queryset.filter(difficulty=wanted)
        return queryset.order_by("id")

    def _show(self, question):
        question = self.get_queryset().get(pk=question.pk)
        return QuestionSerializer(question, context=self.get_serializer_context()).data

    @extend_schema(
        parameters=[OpenApiParameter("difficulty", enum=Difficulty.values, required=False)],
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=QuestionWriteSerializer, responses={201: QuestionSerializer})
    def create(self, request, quiz_id):
        quiz = self._quiz()  # 404
        ensure_draft(quiz)  # 409
        serializer = QuestionWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)  # 400
        question = create_question(quiz.pk, serializer.validated_data)
        return Response(self._show(question), status=status.HTTP_201_CREATED)

    @extend_schema(request=QuestionWriteSerializer, responses={200: QuestionSerializer})
    def partial_update(self, request, *args, **kwargs):
        question = self.get_object()  # 404
        ensure_draft(question.quiz)  # 409
        serializer = QuestionWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)  # 400
        update_question(question, serializer.validated_data)
        return Response(self._show(question))

    @extend_schema(responses={204: None})
    def destroy(self, request, *args, **kwargs):
        question = self.get_object()
        ensure_draft(question.quiz)
        delete_question(question)
        return Response(status=status.HTTP_204_NO_CONTENT)
