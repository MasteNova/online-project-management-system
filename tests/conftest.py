import pytest
from django.contrib.auth import get_user_model

from apps.core.enums import Role, UserStatus

User = get_user_model()


@pytest.fixture
def student(db):
    return User.objects.create_user(
        username="AMU/2019/001",
        email="s1@example.edu.et",
        full_name="Test Student",
        password="Str0ng-Pass-9!",
        primary_role=Role.STUDENT,
        status=UserStatus.ACTIVE,
        is_active=True,
    )


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        username="ADMIN001",
        email="admin@example.edu.et",
        full_name="System Admin",
        password="Str0ng-Pass-9!",
    )
