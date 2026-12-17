import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_new_user_is_a_student_with_an_argon2_password():
    user = User.objects.create_user(username="sam", password="S3cret-pass-123")

    assert user.role == User.Role.STUDENT
    assert user.password.startswith("argon2$")
    assert user.check_password("S3cret-pass-123")
