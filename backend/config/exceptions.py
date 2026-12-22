"""One error format for the whole API (see docs/API_CONTRACT.md, section 1).

Every non-2xx answer is JSON shaped like this:

    {"code": "quiz_not_open", "detail": "This quiz is not open for new attempts."}

A 400 caused by bad input also carries the field errors:

    {"code": "validation_error", "detail": "Invalid input.", "errors": {"email": ["..."]}}
"""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions
from rest_framework.views import exception_handler as drf_exception_handler

# The only 401 codes of the contract. Everything else that DRF or SimpleJWT can raise with a
# 401 (authentication_failed, token_not_valid, user_not_found, ...) is reported as
# "not_authenticated": for the frontend they all mean "refresh the token, or log in again".
CONTRACT_401_CODES = {"not_authenticated", "invalid_credentials", "token_invalid"}


def _code(exc, status_code):
    if isinstance(exc, Http404):
        return "not_found"
    if isinstance(exc, DjangoPermissionDenied):
        return "permission_denied"
    if isinstance(exc, exceptions.ValidationError):
        return "validation_error"

    code = exc.get_codes()
    if not isinstance(code, str):
        # SimpleJWT raises InvalidToken with a dict as detail: fall back to the class default.
        code = exc.default_code
    if status_code == 401 and code not in CONTRACT_401_CODES:
        return "not_authenticated"
    return code


def _detail(exc, data):
    """One human sentence. `data` is what DRF already built for this exception."""
    if isinstance(data, dict) and isinstance(data.get("detail"), str):
        return str(data["detail"])
    return str(exc.default_detail)


def _field_errors(data):
    """{"field": ["message", ...]}. A list (an error on the whole body) is filed under
    "non_field_errors", the name DRF itself uses."""
    return data if isinstance(data, dict) else {"non_field_errors": data}


def api_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        # Not an API error: a real bug. Django answers 500 (see config.views.server_error).
        return None

    code = _code(exc, response.status_code)
    if code == "validation_error":
        body = {
            "code": code,
            "detail": str(exceptions.ValidationError.default_detail),
            "errors": _field_errors(response.data),
        }
    else:
        body = {"code": code, "detail": _detail(exc, response.data)}
        # A custom exception may carry details of its own, for example publish_blocked
        # with {"problems": [...]}. Give it an `errors` attribute and it is sent as is.
        if getattr(exc, "errors", None):
            body["errors"] = exc.errors

    response.data = body
    return response
