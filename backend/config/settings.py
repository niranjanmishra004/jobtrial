"""Stateless API: no database, no sessions, no auth. User data lives in the browser.

Security defaults are production-safe: DEBUG is off unless explicitly enabled, the
secret key is mandatory in production, CORS is restricted to the frontend origins,
and public endpoints are rate-limited. Local development: ``DJANGO_DEBUG=1``.
"""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_list(name: str, default: str = "") -> list[str]:
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        # No sessions or signed cookies are used, so a random per-process key is
        # fine locally and avoids a known default key ever being deployed.
        SECRET_KEY = secrets.token_urlsafe(50)
    else:
        raise RuntimeError("Set DJANGO_SECRET_KEY when DJANGO_DEBUG=0")
if not DEBUG and len(SECRET_KEY) < 32:
    raise RuntimeError("DJANGO_SECRET_KEY must be at least 32 characters.")


def _host(value: str) -> str:
    value = (value or "").strip()
    for prefix in ("https://", "http://"):
        if value.startswith(prefix):
            value = value[len(prefix):]
    return value.split("/", 1)[0].strip()


_hosts = ["localhost", "127.0.0.1", "[::1]", "testserver"]
_hosts += [_host(h) for h in _env_list("DJANGO_ALLOWED_HOSTS")]
# Vercel exposes the deployment host. Adding it explicitly avoids a wildcard
# ALLOWED_HOSTS (which makes Host-header validation meaningless).
for _var in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL"):
    if os.environ.get(_var):
        _hosts.append(_host(os.environ[_var]))
ALLOWED_HOSTS = [h for h in dict.fromkeys(_hosts) if h]

INSTALLED_APPS = ["corsheaders", "jobs"]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "jobs.middleware.ApiSecurityHeadersMiddleware",
    "jobs.middleware.OriginGuardMiddleware",
    "jobs.middleware.RateLimitMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {}  # intentionally empty: nothing is persisted server-side
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True

# ---------------------------------------------------------------------------
# CORS / CSRF
# ---------------------------------------------------------------------------
# The single-project Vercel deployment is same-origin, so CORS is only needed
# for local development or a separately hosted frontend. Do not allow arbitrary
# *.vercel.app preview domains in production: preview URLs are attacker-creatable.
_CORS_DEFAULT = (
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:4173,http://127.0.0.1:4173"
    if DEBUG
    else ""
)
CORS_ALLOWED_ORIGINS = _env_list("CORS_ALLOWED_ORIGINS", _CORS_DEFAULT)
CORS_ALLOWED_ORIGIN_REGEXES = _env_list("CORS_ALLOWED_ORIGIN_REGEXES")
CORS_URLS_REGEX = r"^/api/.*$"
CORS_ALLOW_CREDENTIALS = False
CORS_ALLOW_METHODS = ["GET", "POST", "OPTIONS"]
CORS_ALLOW_HEADERS = ["content-type"]
CORS_PREFLIGHT_MAX_AGE = 600

_csrf_origins = [o for o in CORS_ALLOWED_ORIGINS if "://" in o]
for _h in ALLOWED_HOSTS:
    if _h not in {"localhost", "127.0.0.1", "[::1]", "testserver"}:
        _csrf_origins.append(f"https://{_h}")
CSRF_TRUSTED_ORIGINS = list(dict.fromkeys(_csrf_origins))
CSRF_FAILURE_VIEW = "jobs.errors.csrf_failure"

# ---------------------------------------------------------------------------
# Transport / browser hardening
# ---------------------------------------------------------------------------
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
# Allows Google Identity Services' One Tap/popup to keep its opener.
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin-allow-popups"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = int(
    os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "0" if DEBUG else "31536000")
)
SECURE_HSTS_INCLUDE_SUBDOMAINS = os.environ.get(
    "DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", "0" if DEBUG else "1"
) == "1"
SECURE_HSTS_PRELOAD = os.environ.get(
    "DJANGO_SECURE_HSTS_PRELOAD", "0" if DEBUG else "1"
) == "1"
# Vercel terminates TLS at the edge and forwards X-Forwarded-Proto. Redirecting
# when a proxy runs plain HTTP is harmless (request.is_secure() stays True);
# disable explicitly for a non-TLS local production run.
SECURE_SSL_REDIRECT = os.environ.get(
    "DJANGO_SECURE_SSL_REDIRECT", "0" if DEBUG else "1"
) == "1"

SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SAMESITE = "Lax"

# CSP applied to API responses. The static frontend gets its own (fuller) policy
# from vercel.json; this one protects direct API/Gunicorn deployments too.
API_CONTENT_SECURITY_POLICY = (
    "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)

# ---------------------------------------------------------------------------
# Request limits (DoS / zip bombs / oversized payloads)
# ---------------------------------------------------------------------------
MAX_RESUME_BYTES = 4 * 1024 * 1024
MAX_EXTRACTED_CHARS = 200_000
MAX_PDF_PAGES = 40
MAX_DOCX_UNCOMPRESSED_BYTES = 20 * 1024 * 1024
MAX_JSON_BYTES = 64 * 1024
MAX_GOOGLE_TOKEN_CHARS = 4096

DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_RESUME_BYTES + 512 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 50
DATA_UPLOAD_MAX_NUMBER_FILES = 2
FILE_UPLOAD_MAX_MEMORY_SIZE = MAX_RESUME_BYTES

# ---------------------------------------------------------------------------
# Rate limiting (per client IP, fixed window)
# ---------------------------------------------------------------------------
RATE_LIMIT_ENABLED = os.environ.get("RATE_LIMIT_ENABLED", "1") == "1"
RATE_LIMIT_WINDOW_SECONDS = int(os.environ.get("RATE_LIMIT_WINDOW_SECONDS", "60"))
RATE_LIMITS = {
    "search": int(os.environ.get("RATE_LIMIT_SEARCH", "30")),
    "parse-resume": int(os.environ.get("RATE_LIMIT_PARSE_RESUME", "6")),
    "suggest-roles": int(os.environ.get("RATE_LIMIT_SUGGEST_ROLES", "60")),
    "auth-google": int(os.environ.get("RATE_LIMIT_GOOGLE_AUTH", "20")),
    "default": int(os.environ.get("RATE_LIMIT_DEFAULT", "120")),
}
# Vercel sets X-Forwarded-For at the edge. For a bare Gunicorn deployment, leave
# this off unless a trusted reverse proxy in front of it overwrites the header.
TRUST_PROXY_HEADERS = os.environ.get(
    "TRUST_PROXY_HEADERS", "1" if os.environ.get("VERCEL") else "0"
) == "1"

# ---------------------------------------------------------------------------
# Search / providers
# ---------------------------------------------------------------------------
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 5000},
    }
}
SEARCH_CACHE_SECONDS = int(os.environ.get("SEARCH_CACHE_SECONDS", "900"))
SEARCH_MAX_RESULTS = 150
SEARCH_MAX_SKILLS = 60
SEARCH_MAX_SKILL_CHARS = 50
SEARCH_MAX_QUERY_CHARS = 100

# Optional: free keys from https://developer.adzuna.com/ (adds India listings)
ADZUNA_APP_ID = os.environ.get("ADZUNA_APP_ID", "")
ADZUNA_APP_KEY = os.environ.get("ADZUNA_APP_KEY", "")
JOB_COUNTRY = os.environ.get("JOB_COUNTRY", "in")  # in, us, gb, ...

# Google sign-in: OAuth 2.0 Web client ID (same value as frontend VITE_GOOGLE_CLIENT_ID).
# Create one at https://console.cloud.google.com/apis/credentials and add your frontend
# origin (e.g. http://localhost:5173) under "Authorized JavaScript origins".
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
ALLOWED_SIGNUP_DOMAINS = {
    "gmail.com", "googlemail.com", "zoho.com", "zoho.in", "zoho.eu", "zohomail.com",
}

# Approximate FX for salary filtering only
RATES_TO_USD = {"USD": 1.0, "INR": 0.012, "EUR": 1.08, "GBP": 1.27}
