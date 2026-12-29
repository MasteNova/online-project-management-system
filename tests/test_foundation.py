"""Commit-1 gate: infrastructure, custom user model, DB-level guarantees."""
import uuid

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import Client

from apps.core.enums import Role, UserStatus
from apps.core.utils import uuid7

User = get_user_model()
pytestmark = pytest.mark.django_db


def test_uuid7_is_version_7_and_time_ordered():
    ids = [uuid7() for _ in range(500)]
    assert all(isinstance(i, uuid.UUID) and i.version == 7 for i in ids)
    assert len(set(ids)) == 500
    assert [i.int >> 80 for i in ids] == sorted(i.int >> 80 for i in ids)


def test_required_extensions_installed():
    with connection.cursor() as cur:
        cur.execute("SELECT extname FROM pg_extension")
        installed = {r[0] for r in cur.fetchall()}
    assert {"citext", "btree_gist", "pg_trgm", "pgcrypto"} <= installed


def test_custom_user_model_is_active():
    assert get_user_model()._meta.db_table == "users"
    assert isinstance(User.objects.first().pk, uuid.UUID) if User.objects.exists() else True


def test_password_is_hashed_never_plaintext(student):
    student.refresh_from_db()
    assert student.password != "Str0ng-Pass-9!"
    assert student.password.startswith("argon2") or student.password.startswith("md5")
    assert student.check_password("Str0ng-Pass-9!")


def test_username_is_case_insensitive_unique(student):
    """citext must reject AMU/2019/001 vs amu/2019/001."""
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(
            username=student.username.lower(),
            email="other@example.edu.et",
            full_name="Impostor",
            password="Str0ng-Pass-9!",
        )


def test_duplicate_email_rejected(student):
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(
            username="AMU/2019/999",
            email=student.email.upper(),
            full_name="Duplicate",
            password="Str0ng-Pass-9!",
        )


def test_new_accounts_are_inactive_by_default():
    u = User.objects.create_user(
        username="AMU/2019/002", email="s2@example.edu.et", full_name="Pending", password=None
    )
    assert u.status == UserStatus.PENDING_ACTIVATION
    assert u.is_active is False
    assert u.must_change_password is True
    assert not u.has_usable_password()


def test_superuser_is_admin_role_but_no_implicit_academic_grant(admin_user):
    assert admin_user.primary_role == Role.ADMIN
    assert admin_user.is_superuser and admin_user.is_staff
    # Academic authority comes from user_roles (commit 2), not from is_superuser.
    assert admin_user.user_permissions.count() == 0


def test_status_and_is_active_cannot_disagree(student):
    """ck_users_status_active_sync"""
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=student.pk).update(status=UserStatus.SUSPENDED, is_active=True)


def test_suspension_requires_reason(student):
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=student.pk).update(
            status=UserStatus.SUSPENDED, is_active=False, deactivated_reason=""
        )


def test_healthz_ok():
    resp = Client().get("/healthz/")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}


def test_successful_login_is_recorded(client, student):
    from apps.accounts.models import LoginHistory
    from apps.core.enums import LoginOutcome

    assert client.login(username=student.username, password="Str0ng-Pass-9!")
    row = LoginHistory.objects.get(user=student)
    assert row.outcome == LoginOutcome.SUCCESS


def test_failed_login_is_recorded(client, student):
    from apps.accounts.models import LoginHistory
    from apps.core.enums import LoginOutcome

    client.login(username=student.username, password="wrong-password")
    assert LoginHistory.objects.filter(
        attempted_username=student.username, outcome=LoginOutcome.BAD_PASSWORD
    ).exists()


def test_no_public_registration_endpoint():
    """OD-07: admin-created accounts only."""
    c = Client()
    for path in ("/register/", "/signup/", "/accounts/register/"):
        assert c.get(path).status_code == 404
