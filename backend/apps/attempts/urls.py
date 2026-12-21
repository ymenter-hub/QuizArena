from django.urls import path

from .views import StartAttemptView

urlpatterns = [
    path("quizzes/<int:quiz_id>/attempts/", StartAttemptView.as_view(), name="attempt-start"),
]
