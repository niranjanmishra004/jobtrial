"""API security middleware: headers, origin checks and per-IP rate limiting."""
from __future__ import annotations

import hashlib
import ipaddress
import time

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse

API_PREFIX = "/api/"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}


def _json_error(message: str, status: int, headers: dict | None = None) -> JsonResponse:
    response = JsonResponse({"error": message}, status=status)
    for key, value in (headers or {}).items():
        response[key] = value
    return response


def _set_header(response, name: str, value: str) -> None:
    if name not in response:
        response[name] = value


class ApiSecurityHeadersMiddleware:
    """Defence-in-depth headers on every API response (including errors and 429s)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith(API_PREFIX):
            _set_header(response, "Cache-Control", "no-store")
            _set_header(response, "Pragma", "no-cache")
            _set_header(response, "X-Content-Type-Options", "nosniff")
            _set_header(response, "X-Frame-Options", "DENY")
            _set_header(response, "X-Permitted-Cross-Domain-Policies", "none")
            _set_header(response, "Referrer-Policy", "strict-origin-when-cross-origin")
            _set_header(
                response,
                "Permissions-Policy",
                "camera=(), microphone=(), geolocation=(), payment=()",
            )
            _set_header(
                response, "Cross-Origin-Opener-Policy", "same-origin-allow-popups"
            )
            _set_header(response, "Cross-Origin-Resource-Policy", "same-origin")
            _set_header(
                response, "Content-Security-Policy", settings.API_CONTENT_SECURITY_POLICY
            )
        return response


class OriginGuardMiddleware:
    """Reject cross-site browser writes unless the origin is explicitly trusted.

    The API has no cookies or server-side accounts, so this is not classic CSRF:
    it stops random websites from making a visitor's browser trigger expensive
    searches/uploads (burning the backend's quota). Requests without an Origin
    header (curl, server-to-server health checks) remain allowed.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(API_PREFIX) and request.method not in SAFE_METHODS:
            origin = (request.headers.get("Origin") or "").strip()
            fetch_site = (request.headers.get("Sec-Fetch-Site") or "").strip().lower()
            if origin:
                if origin.lower() == "null" or not self._origin_allowed(request, origin):
                    return _json_error("Origin not allowed.", 403)
            elif fetch_site == "cross-site":
                return _json_error("Cross-site request blocked.", 403)
        return self.get_response(request)

    @staticmethod
    def _origin_allowed(request, origin: str) -> bool:
        allowed = {o.rstrip("/").lower() for o in settings.CORS_ALLOWED_ORIGINS}
        try:
            host = request.get_host()
        except Exception:  # noqa: BLE001 - DisallowedHost is handled by Django
            host = ""
        if host:
            allowed.add(f"{request.scheme}://{host}".rstrip("/").lower())
        return origin.rstrip("/").lower() in allowed


class RateLimitMiddleware:
    """Fixed-window per-IP limits for expensive public endpoints.

    The default cache is per-process (LocMem). On serverless/multi-instance
    deployments this still blunts single-instance floods; pair it with Vercel
    WAF / a shared cache for hard global limits (see README).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            not settings.RATE_LIMIT_ENABLED
            or not request.path.startswith(API_PREFIX)
            or request.method == "OPTIONS"
        ):
            return self.get_response(request)

        bucket = self._bucket(request.path)
        limit = settings.RATE_LIMITS.get(bucket, settings.RATE_LIMITS["default"])
        window = max(1, settings.RATE_LIMIT_WINDOW_SECONDS)
        client = self._client_ip(request)
        digest = hashlib.sha256(client.encode("utf-8", "ignore")).hexdigest()[:32]
        slot = int(time.time() // window)
        key = f"jobtrail:rl:{bucket}:{digest}:{slot}"

        try:
            count = 1 if cache.add(key, 1, timeout=window + 1) else cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=window + 1)
            count = 1
        except Exception:  # noqa: BLE001 - a cache outage must not take the API down
            return self.get_response(request)

        remaining = max(0, limit - count)
        if count > limit:
            return _json_error(
                "Too many requests. Please slow down and try again shortly.",
                429,
                {
                    "Retry-After": str(window),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                },
            )

        response = self.get_response(request)
        _set_header(response, "X-RateLimit-Limit", str(limit))
        _set_header(response, "X-RateLimit-Remaining", str(remaining))
        return response

    @staticmethod
    def _bucket(path: str) -> str:
        parts = [p for p in path.strip("/").split("/") if p]
        if len(parts) < 2:
            return "default"
        if len(parts) >= 3 and parts[1] == "auth":
            return f"{parts[1]}-{parts[2]}"
        return parts[1]

    @staticmethod
    def _client_ip(request) -> str:
        if settings.TRUST_PROXY_HEADERS:
            forwarded = (request.META.get("HTTP_X_FORWARDED_FOR") or "").split(",")[0].strip()
            if forwarded:
                try:
                    ipaddress.ip_address(forwarded)
                    return forwarded
                except ValueError:
                    pass
        return request.META.get("REMOTE_ADDR") or "0.0.0.0"
