"""Render failures without relying on user data or database context processors."""
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.vary import vary_on_headers


@never_cache
@vary_on_headers("X-Requested-With", "Accept")
def failure(request, status, title, message):
    if (request.headers.get("X-Requested-With") == "XMLHttpRequest"
            or request.headers.get("Accept", "").startswith("application/json")):
        return JsonResponse({"success": False, "error": message, "message": message}, status=status)
    return render(None, "error.html", {"status": status, "title": title, "message": message}, status=status)


def bad_request(request, exception):
    return failure(request, 400, "Invalid request", "Check the information you entered and try again.")


def forbidden(request, exception):
    return failure(request, 403, "Access denied", "Your account does not have permission for this action.")


def csrf_failure(request, reason=""):
    return failure(request, 403, "Refresh required", "Reload the original page and submit the form again.")


def missing(request, exception):
    return failure(request, 404, "Page unavailable", "Check the link or return home to find the latest information.")


def server_error(request):
    return failure(request, 500, "Something went wrong", "Check your latest changes before trying again. If this continues, contact support.")
