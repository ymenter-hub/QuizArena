from django.urls import path

from .views import StartAttemptView, SubmitAttemptView

urlpatterns = [
    path("quizzes/<int:quiz_id>/attempts/", StartAttemptView.as_view(), name="attempt-start"),
    path("attempts/<int:attempt_id>/submit/", SubmitAttemptView.as_view(), name="attempt-submit"),
]
