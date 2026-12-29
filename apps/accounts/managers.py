from django.contrib.auth.base_user import BaseUserManager

from apps.core.enums import Role, UserStatus


class UserManager(BaseUserManager):
    """No public self-registration path exists (OD-07).

    These methods are for admin actions, imports and bootstrap only.
    """

    use_in_migrations = True

    def _create_user(self, username, email, full_name, password, **extra):
        if not username:
            raise ValueError("University ID (username) is required")
        if not email:
            raise ValueError("Email is required")
        if not full_name:
            raise ValueError("Full name is required")

        user = self.model(
            username=username.strip(),
            email=self.normalize_email(email),
            full_name=full_name.strip(),
            **extra,
        )
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.full_clean(exclude=["password", "last_login"])
        user.save(using=self._db)
        return user

    def create_user(self, username, email, full_name, password=None, **extra):
        extra.setdefault("primary_role", Role.STUDENT)
        extra.setdefault("status", UserStatus.PENDING_ACTIVATION)
        extra.setdefault("is_active", False)
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(username, email, full_name, password, **extra)

    def create_superuser(self, username, email, full_name, password=None, **extra):
        """Technical superuser. Grants NO academic authority (DD-03)."""
        extra.update(
            primary_role=Role.ADMIN,
            status=UserStatus.ACTIVE,
            is_active=True,
            is_staff=True,
            is_superuser=True,
            must_change_password=False,
        )
        if not password:
            raise ValueError("Superuser requires a password")
        return self._create_user(username, email, full_name, password, **extra)
