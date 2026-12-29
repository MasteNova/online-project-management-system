from django.contrib.auth.base_user import AbstractBaseUser
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone

from apps.core.db import CIText
from apps.core.enums import LoginOutcome, Role, UserStatus
from apps.core.models import BigIDModel, TimeStamped, UUIDModel


class User(UUIDModel, TimeStamped, AbstractBaseUser, PermissionsMixin):
    """University-issued account. Created by administrators only.

    Deviation from Doc 02 (noted for the record): Django's built-in
    `last_login` is used instead of a duplicate `last_login_at` column.
    `home_department` arrives in commit 2 (FK to academic.departments).
    """

    username = CIText(max_length=64, unique=True, help_text="University-issued ID")
    email = CIText(max_length=254, unique=True)
    full_name = models.CharField(max_length=180)
    first_name = models.CharField(max_length=80, blank=True)
    last_name = models.CharField(max_length=80, blank=True)
    phone = models.CharField(max_length=20, blank=True)

    status = models.CharField(
        max_length=24, choices=UserStatus.choices, default=UserStatus.PENDING_ACTIVATION
    )
    primary_role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)

    must_change_password = models.BooleanField(default=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    failed_login_count = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    is_active = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)

    activated_at = models.DateTimeField(null=True, blank=True)
    deactivated_reason = models.TextField(blank=True)

    objects = UserManagerProxy = None  # replaced below

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["email", "full_name"]
    EMAIL_FIELD = "email"

    class Meta:
        db_table = "users"
        ordering = ["username"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    status__in=[
                        UserStatus.PENDING_ACTIVATION,
                        UserStatus.ACTIVE,
                        UserStatus.INACTIVE,
                        UserStatus.SUSPENDED,
                    ]
                ),
                name="ck_users_status",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    primary_role__in=[Role.ADMIN, Role.COORDINATOR, Role.EXAMINER, Role.STUDENT]
                ),
                name="ck_users_primary_role",
            ),
            # status and Django's is_active gate must never disagree
            models.CheckConstraint(
                condition=(
                    models.Q(status=UserStatus.ACTIVE, is_active=True)
                    | (models.Q(is_active=False) & ~models.Q(status=UserStatus.ACTIVE))
                ),
                name="ck_users_status_active_sync",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status__in=[UserStatus.INACTIVE, UserStatus.SUSPENDED])
                    & ~models.Q(deactivated_reason="")
                )
                | ~models.Q(status__in=[UserStatus.INACTIVE, UserStatus.SUSPENDED]),
                name="ck_users_deactivated_reason",
            ),
        ]
        indexes = [
            models.Index(fields=["status"], name="ix_users_status"),
            models.Index(fields=["primary_role", "status"], name="ix_users_role_status"),
        ]

    def __str__(self) -> str:
        return f"{self.username} — {self.full_name}"

    def get_full_name(self) -> str:
        return self.full_name

    def get_short_name(self) -> str:
        return self.first_name or self.full_name.split(" ")[0]

    @property
    def is_locked(self) -> bool:
        return bool(self.locked_until and self.locked_until > timezone.now())


from .managers import UserManager  # noqa: E402  (avoids circular import at class build)

User.objects = UserManager()
User.objects.model = User


class Role_(UUIDModel, TimeStamped):
    """Seeded lookup: exactly four rows. Named `Role_` to avoid clashing
    with the Role TextChoices; exposed as accounts.Role model via db_table."""

    code = models.CharField(max_length=20, unique=True, choices=Role.choices)
    name = models.CharField(max_length=60)
    description = models.TextField(blank=True)
    is_system = models.BooleanField(default=True)

    class Meta:
        db_table = "roles"
        ordering = ["code"]

    def __str__(self) -> str:
        return self.name


class LoginHistory(BigIDModel):
    """Append-only authentication log (FR-01.11, §20.1)."""

    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    attempted_username = CIText(max_length=64)
    outcome = models.CharField(max_length=20, choices=LoginOutcome.choices)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "login_history"
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(fields=["user", "-occurred_at"], name="ix_login_hist_user_time"),
            models.Index(fields=["ip_address", "-occurred_at"], name="ix_login_hist_ip_time"),
        ]

    def __str__(self) -> str:
        return f"{self.attempted_username} {self.outcome} @ {self.occurred_at:%Y-%m-%d %H:%M}"
