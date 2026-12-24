from rest_framework import status
from rest_framework.exceptions import APIException


class QuizLocked(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "quiz_locked"
    default_detail = "Questions can only be edited while the quiz is a draft."


class QuizHasAttempts(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "quiz_has_attempts"
    default_detail = "This quiz already has attempts, so it cannot be deleted."
