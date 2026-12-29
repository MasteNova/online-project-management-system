from django.db import connection
from django.http import JsonResponse


def healthz(request):
    """Liveness + DB readiness probe for Docker/Nginx/CI."""
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
    except Exception:  # noqa: BLE001 - probe must never raise
        return JsonResponse({"status": "error", "database": "unreachable"}, status=503)
    return JsonResponse({"status": "ok", "database": "ok"})
