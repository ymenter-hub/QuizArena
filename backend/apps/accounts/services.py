"""Business rules for accounts."""

import hmac

from django.conf import settings
from rest_framework.exceptions import PermissionDenied

from .models import User


def is_invite_code_valid(provided, expected) -> bool:
    """Pure rule: the provided code must equal a non-empty expected code.

    An empty expected code means "no code configured": nobody can become a teacher.
    hmac.compare_digest compares in constant time, so timing leaks nothing about the code.
    """
    if not expected or not isinstance(provided, str) or not provided:
        return False
    return hmac.compare_digest(provided.encode(), expected.encode())


def ensure_teacher_invite(role, invite_code) -> None:
    """Raise 403 invalid_invite_code when someone asks for the TEACHER role without the code."""
    if role != User.Role.TEACHER:
        return
    if not is_invite_code_valid(invite_code, settings.TEACHER_INVITE_CODE):
        raise PermissionDenied(
            "Invalid or missing teacher invite code.", code="invalid_invite_code"
        )
