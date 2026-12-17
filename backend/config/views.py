from django.http import JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def health(request):
    """Liveness check for Render and for the React "server waking up" banner.

    No authentication and no database access, so it answers even when Neon is asleep.
    """
    return JsonResponse({"status": "ok"})
