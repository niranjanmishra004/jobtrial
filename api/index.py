"""Vercel serverless entrypoint: exposes the Django WSGI app at /api/*.

vercel.json rewrites every /api/* request to this function. The wrapper restores
the original PATH_INFO (the rewrite would otherwise point at /api/index.py),
so Django's `api/` URLconf matches exactly as it does under gunicorn.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from django.core.wsgi import get_wsgi_application  # noqa: E402

_django_app = get_wsgi_application()


def app(environ, start_response):
    path = environ.get("PATH_INFO", "")
    if path.startswith("/api/index"):
        uri = environ.get("REQUEST_URI") or environ.get("RAW_URI") or ""
        uri = uri.split("?", 1)[0]
        if uri == "/api" or uri.startswith("/api/"):
            environ["PATH_INFO"] = uri
    return _django_app(environ, start_response)
