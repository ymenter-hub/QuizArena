from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import QuestionViewSet, QuizViewSet

router = SimpleRouter()  # not DefaultRouter: no API root page and no ".json" suffix routes
router.register("quizzes", QuizViewSet, basename="quiz")

urlpatterns = [
    *router.urls,
    path(
        "quizzes/<int:quiz_id>/questions/",
        QuestionViewSet.as_view({"get": "list", "post": "create"}),
        name="question-list",
    ),
    path(
        "quizzes/<int:quiz_id>/questions/<int:question_id>/",
        QuestionViewSet.as_view(
            {"get": "retrieve", "patch": "partial_update", "delete": "destroy"}
        ),
        name="question-detail",
    ),
]
