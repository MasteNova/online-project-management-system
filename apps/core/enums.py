"""Cross-app enums (Doc 02 §1.7). Stored as text + CHECK, not PG enum types."""
from django.db import models


class Role(models.TextChoices):
    ADMIN = "ADMIN", "System Administrator"
    COORDINATOR = "COORDINATOR", "Project Coordinator"
    EXAMINER = "EXAMINER", "Examiner"
    STUDENT = "STUDENT", "Student"


class UserStatus(models.TextChoices):
    PENDING_ACTIVATION = "PENDING_ACTIVATION", "Pending activation"
    ACTIVE = "ACTIVE", "Active"
    INACTIVE = "INACTIVE", "Inactive"
    SUSPENDED = "SUSPENDED", "Suspended"


class AccessLevel(models.TextChoices):
    PUBLIC = "PUBLIC", "Public"
    UNIVERSITY = "UNIVERSITY", "University community"
    RESTRICTED = "RESTRICTED", "Authorized personnel only"


class Decision(models.TextChoices):
    APPROVED = "APPROVED", "Approved"
    MODIFICATION_REQUIRED = "MODIFICATION_REQUIRED", "Modification required"
    REJECTED = "REJECTED", "Rejected"


class FileScanStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    CLEAN = "CLEAN", "Clean"
    INFECTED = "INFECTED", "Infected"
    FAILED = "FAILED", "Scan failed"
    SKIPPED = "SKIPPED", "Skipped"


class LoginOutcome(models.TextChoices):
    SUCCESS = "SUCCESS", "Success"
    BAD_PASSWORD = "BAD_PASSWORD", "Bad password"
    UNKNOWN_USER = "UNKNOWN_USER", "Unknown user"
    LOCKED = "LOCKED", "Locked"
    INACTIVE = "INACTIVE", "Inactive account"
    RATE_LIMITED = "RATE_LIMITED", "Rate limited"
