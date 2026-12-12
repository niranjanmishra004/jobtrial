"""JSON error handlers so the API never returns an HTML debug/error page."""
from django.http import JsonResponse


def bad_request(request, exception=None):
    return JsonResponse({"error": "Bad request."}, status=400)


def permission_denied(request, exception=None):
    return JsonResponse({"error": "Forbidden."}, status=403)


def page_not_found(request, exception=None):
    return JsonResponse({"error": "Not found."}, status=404)


def server_error(request):
    return JsonResponse({"error": "Something went wrong. Please try again."}, status=500)


def csrf_failure(request, reason=""):
    """The backend only serves JSON; never return an HTML CSRF failure page."""
    return JsonResponse({"error": "Forbidden."}, status=403)
