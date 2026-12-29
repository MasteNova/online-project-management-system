"""Authentication audit trail. Writes login_history for every attempt."""
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from apps.core.enums import LoginOutcome

from .models import LoginHistory


def _meta(request) -> tuple[str | None, str]:
    if request is None:
        return None, ""
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = (xff.split(",")[0].strip() if xff else request.META.get("REMOTE_ADDR")) or None
    return ip, request.META.get("HTTP_USER_AGENT", "")[:300]


@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs):
    ip, ua = _meta(request)
    LoginHistory.objects.create(
        user=user,
        attempted_username=user.get_username(),
        outcome=LoginOutcome.SUCCESS,
        ip_address=ip,
        user_agent=ua,
    )
    if user.failed_login_count:
        user.failed_login_count = 0
        user.save(update_fields=["failed_login_count", "updated_at"])


@receiver(user_login_failed)
def on_login_failed(sender, credentials, request, **kwargs):
    ip, ua = _meta(request)
    LoginHistory.objects.create(
        user=None,
        attempted_username=(credentials.get("username") or "")[:64],
        outcome=LoginOutcome.BAD_PASSWORD,
        ip_address=ip,
        user_agent=ua,
    )


@receiver(user_logged_out)
def on_logout(sender, request, user, **kwargs):
    if user is not None:
        ip, ua = _meta(request)
        LoginHistory.objects.create(
            user=user,
            attempted_username=user.get_username(),
            outcome=LoginOutcome.SUCCESS,
            ip_address=ip,
            user_agent=ua,
        )
