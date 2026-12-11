"""Stateless API: no database, no sessions, no auth. User data lives in the browser."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key")
if not DEBUG and SECRET_KEY == "dev-only-insecure-key":
    raise RuntimeError("Set DJANGO_SECRET_KEY when DJANGO_DEBUG=0")

ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver,.vercel.app").split(",")

INSTALLED_APPS = ["corsheaders", "jobs"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {}  # intentionally empty: nothing is persisted server-side
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True

CORS_ALLOWED_ORIGINS = os.environ.get(
    "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",")
# Vercel preview/production deployments (same-origin in the single-project setup,
# but this keeps a separately deployed frontend working too).
CORS_ALLOWED_ORIGIN_REGEXES = [r"^https://[^/]+\.vercel\.app$"]

MAX_RESUME_BYTES = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_RESUME_BYTES + 512 * 1024

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
SEARCH_CACHE_SECONDS = int(os.environ.get("SEARCH_CACHE_SECONDS", "900"))

# Optional: free keys from https://developer.adzuna.com/ (adds India listings)
ADZUNA_APP_ID = os.environ.get("ADZUNA_APP_ID", "")
ADZUNA_APP_KEY = os.environ.get("ADZUNA_APP_KEY", "")
JOB_COUNTRY = os.environ.get("JOB_COUNTRY", "in")  # in, us, gb, ...

# Google sign-in: OAuth 2.0 Web client ID (same value as frontend VITE_GOOGLE_CLIENT_ID).
# Create one at https://console.cloud.google.com/apis/credentials and add your frontend
# origin (e.g. http://localhost:5173) under "Authorized JavaScript origins".
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")

# Approximate FX for salary filtering only
RATES_TO_USD = {"USD": 1.0, "INR": 0.012, "EUR": 1.08, "GBP": 1.27}
