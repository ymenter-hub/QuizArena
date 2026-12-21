from django.http import JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def health(request):
    """Liveness check for Render and for the React "server waking up" banner.

    No authentication and no database access, so it answers even when Neon is asleep.
    """
    return JsonResponse({"status": "ok"})


def not_found(request, exception):
    """JSON 404 for URLs that do not exist at all (API errors go through exceptions.py)."""
    return JsonResponse({"code": "not_found", "detail": "Not found."}, status=404)


def server_error(request):
    """JSON 500: no HTML page, no stack trace. The real error is in the server log."""
    return JsonResponse(
        {"code": "server_error", "detail": "Something went wrong on our side."}, status=500
    )
