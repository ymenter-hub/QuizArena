from rest_framework import status
from rest_framework.exceptions import APIException


class QuizNotOpen(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "quiz_not_open"
    default_detail = "This quiz is not open for new attempts."


class MaxAttemptsReached(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "max_attempts_reached"
    default_detail = "You have used all your attempts on this quiz."
