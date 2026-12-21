from django.db.models import Prefetch, prefetch_related_objects
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response

from apps.accounts.permissions import IsStudent
from apps.quizzes.models import Choice

from .models import AttemptQuestion
from .serializers import (
    AttemptInProgressSerializer,
    AttemptResultSerializer,
    SubmitAnswersSerializer,
)
from .services import prefetch_result_relations, start_attempt, submit_attempt


class StartAttemptView(generics.GenericAPIView):
    permission_classes = [IsStudent]
    serializer_class = AttemptInProgressSerializer

    @extend_schema(
        request=None,
        responses={200: AttemptInProgressSerializer, 201: AttemptInProgressSerializer},
    )
    def post(self, request, quiz_id):
        now = timezone.now()
        attempt, created = start_attempt(request.user, quiz_id, now=now)

        # Load the drawn questions and their choices in 3 queries, whatever their number.
        prefetch_related_objects(
            [attempt],
            Prefetch(
                "attempt_questions",
                queryset=AttemptQuestion.objects.select_related("question").order_by("position"),
            ),
            Prefetch(
                "attempt_questions__question__choices",
                queryset=Choice.objects.order_by("position"),
            ),
        )
        data = self.get_serializer(
            attempt, context={**self.get_serializer_context(), "now": now}
        ).data
        return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class SubmitAttemptView(generics.GenericAPIView):
    permission_classes = [IsStudent]
    serializer_class = AttemptResultSerializer

    @extend_schema(request=SubmitAnswersSerializer, responses={200: AttemptResultSerializer})
    def post(self, request, attempt_id):
        attempt = submit_attempt(request.user, attempt_id, request.data)
        prefetch_result_relations(attempt)
        return Response(self.get_serializer(attempt).data)
