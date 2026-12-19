"""Role checks (RBAC). Anonymous callers get 401 from DRF before these answer 403."""

from rest_framework.permissions import BasePermission

from .models import User


class HasRole(BasePermission):
    """Base class: allow only authenticated users whose role equals `role`."""

    role = None
    message = "You do not have the role required for this action."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == self.role)


class IsTeacher(HasRole):
    role = User.Role.TEACHER
    message = "Only teachers can do this."


class IsStudent(HasRole):
    role = User.Role.STUDENT
    message = "Only students can do this."
