import json

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import matching, providers, resume_parser, skills as skill_lib


def _err(msg, status=400):
    return JsonResponse({"error": msg}, status=status)


@require_GET
def health(request):
    return JsonResponse({"status": "ok", "adzuna_enabled": bool(settings.ADZUNA_APP_ID)})


@csrf_exempt
@require_POST
def parse_resume(request):
    f = request.FILES.get("file")
    if not f:
        return _err("No file uploaded (field name must be 'file').")
    if f.size > settings.MAX_RESUME_BYTES:
        return _err("File too large (max 5 MB).", 413)
    try:
        text = resume_parser.extract_text(f.name, f.read())
    except ValueError as e:
        return _err(str(e), 415)
    except Exception:  # noqa: BLE001 - corrupt files raise assorted library errors
        return _err("Could not read this file. Is it a valid PDF/DOCX?", 422)
    if len(text.strip()) < 30:
        return _err("No readable text found (scanned image PDF?). Upload a text-based PDF or DOCX.", 422)
    return JsonResponse(resume_parser.parse_text(text))


def _verify_google_token(token: str) -> dict:
    """Verify a Google ID token locally (signature, audience, expiry). Raises ValueError."""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    claims = google_id_token.verify_oauth2_token(token, google_requests.Request(), settings.GOOGLE_CLIENT_ID)
    if not claims.get("email") or claims.get("email_verified") is False:
        raise ValueError("Google account email is not verified.")
    return claims


@csrf_exempt
@require_POST
def google_auth(request):
    """Verify a Google ID token from Google Identity Services; return the profile.

    The backend stays stateless: it only proves identity. The browser creates/logs
    into its local account from the verified email/name it gets back here.
    """
    if not settings.GOOGLE_CLIENT_ID:
        return _err("Google sign-in is not configured on the server (set GOOGLE_CLIENT_ID).", 503)
    try:
        payload = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return _err("Invalid JSON.")
    token = payload.get("credential") or ""
    if not token:
        return _err("Missing Google credential.")
    try:
        claims = _verify_google_token(token)
    except Exception:  # noqa: BLE001 - any verification failure is a bad credential
        return _err("Google sign-in could not be verified. Please try again.", 401)
    return JsonResponse({
        "email": claims.get("email", "").lower(),
        "name": claims.get("name") or claims.get("given_name") or "",
    })


@csrf_exempt
@require_POST
def suggest_roles(request):
    """Turn the user's skills into exact job titles for one-click searches."""
    try:
        payload = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return _err("Invalid JSON.")
    skills = [s for s in (payload.get("skills") or []) if isinstance(s, str)][:60]
    if not skills:
        return _err("Add some skills to your profile first.")
    text = payload.get("text") or ""
    text = text[:3000] if isinstance(text, str) else ""
    return JsonResponse({"roles": skill_lib.suggest_roles_for_skills(skills, text=text)})


@csrf_exempt
@require_POST
def search(request):
    try:
        payload = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return _err("Invalid JSON.")
    profile, prefs = payload.get("profile") or {}, payload.get("prefs") or {}
    role = (prefs.get("role") or "").strip()[:100]
    skills = [s for s in (profile.get("skills") or []) if isinstance(s, str)]
    if not role and not skills:
        return _err("Enter a desired role, or add skills to your profile.")
    query = role or " ".join(skills[:3])

    raw, errors, disabled = providers.fetch_all(query)
    jobs = matching.rank(raw, profile, prefs)[:150]
    counts = {}
    for j in jobs:
        counts[j["source"]] = counts.get(j["source"], 0) + 1
    return JsonResponse({
        "jobs": jobs,
        "meta": {"query": query, "fetched": len(raw), "matched": len(jobs), "by_source": counts,
                 "errors": errors, "disabled": disabled},
    })
