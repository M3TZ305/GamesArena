import time
from functools import wraps

from django.core.cache import cache
from django.http import HttpResponse
from django.utils.crypto import salted_hmac


def consume_limit(scope, identifier, limit, window):
    now = int(time.time())
    bucket = now // window

    digest = salted_hmac(
        "gamearena.auth.rate_limit",
        identifier,
        algorithm="sha256",
    ).hexdigest()

    key = f"auth:{scope}:{bucket}:{digest}"

    if cache.add(key, 1, timeout=window + 1):
        return True

    try:
        count = cache.incr(key)
    except ValueError:
        return cache.add(key, 1, timeout=window + 1)

    return count <= limit


def rate_limit(
    scope,
    limit,
    window,
    field=None,
    field_limit=None,
    methods=("POST",),
):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method not in methods:
                return view(request, *args, **kwargs)

            ip = request.META.get("REMOTE_ADDR", "unknown")

            allowed = consume_limit(
                f"{scope}:ip",
                ip,
                limit,
                window,
            )

            if allowed and field and field_limit:
                data = (
                    request.GET
                    if request.method == "GET"
                    else request.POST
                )

                identifier = data.get(
                    field, ""
                ).strip().casefold()

                if identifier:
                    allowed = consume_limit(
                        f"{scope}:identifier",
                        identifier,
                        field_limit,
                        window,
                    )

            if not allowed:
                response = HttpResponse(
                    "Too many requests. Please try again later.",
                    status=429,
                )

                response["Retry-After"] = str(
                    window - int(time.time()) % window
                )

                response["Cache-Control"] = "no-store"

                return response

            return view(request, *args, **kwargs)

        return wrapped

    return decorator