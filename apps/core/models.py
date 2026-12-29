"""Abstract base mixins (Doc 02 §1.3). Concrete core models land in commit 2."""
from django.conf import settings
from django.db import models

from .utils import uuid7


class UUIDModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)

    class Meta:
        abstract = True


class BigIDModel(models.Model):
    """Append-only, high-volume tables never referenced by URL."""

    id = models.BigAutoField(primary_key=True)

    class Meta:
        abstract = True


class TimeStamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    # DB trigger is authoritative (core.db.updated_at_trigger); auto_now is a fallback.
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ActorStamped(models.Model):
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        abstract = True
