from functools import wraps

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from . import matching, providers, resume_parser, skills as skill_lib
from .security import is_allowed_signup_email
from .validation import (
    ApiError,
    as_bool,
    as_dict,
    as_list,
    as_number,
    as_str,
    read_json,
    require_multipart,
)


def _err(msg, status=400):
    return JsonResponse({"error": msg}, status=status)


def api_view(*methods):
    """Method whitelist + clean JSON errors for every API endpoint."""
    allowed = tuple(methods)

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method not in allowed:
                response = _err("Method not allowed.", 405)
                response["Allow"] = ", ".join(allowed)
                return response
            try:
                return view(request, *args, **kwargs)
            except ApiError as exc:
                return _err(exc.message, exc.status)

        return wrapper

    return decorator


@api_view("GET")
def health(request):
    return JsonResponse({"status": "ok"})


@csrf_exempt
@api_view("POST")
def parse_resume(request):
    require_multipart(request)
    # Reject an oversized declared body before Django's multipart parser spools
    # it to disk. The platform/proxy should also cap request bodies.
    try:
        declared_length = int(request.META.get("CONTENT_LENGTH") or 0)
    except (TypeError, ValueError):
        declared_length = 0
    if declared_length > settings.MAX_RESUME_BYTES + 512 * 1024:
        return _err("File too large (max 4 MB).", 413)
    uploaded = request.FILES.get("file")
    if not uploaded:
        return _err("No file uploaded (field name must be 'file').")
    if len(str(uploaded.name or "")) > 200:
        return _err("File name is too long.", 400)
    if uploaded.size is not None and uploaded.size > settings.MAX_RESUME_BYTES:
        return _err("File too large (max 4 MB).", 413)
    try:
        data = uploaded.read(settings.MAX_RESUME_BYTES + 1)
    except OSError:
        return _err("Could not read the uploaded file.", 400)
    if len(data) > settings.MAX_RESUME_BYTES:
        return _err("File too large (max 4 MB).", 413)
    try:
        text = resume_parser.extract_text(
            uploaded.name, data, max_chars=settings.MAX_EXTRACTED_CHARS
        )
    except ValueError as exc:
        return _err(str(exc), 415)
    except Exception:  # noqa: BLE001 - corrupt files raise assorted library errors
        return _err("Could not read this file. Is it a valid PDF/DOCX?", 422)
    if len(text.strip()) < 30:
        return _err(
            "No readable text found (scanned image PDF?). Upload a text-based PDF or DOCX.",
            422,
        )
    return JsonResponse(resume_parser.parse_text(text))


def _verify_google_token(token: str) -> dict:
    """Verify a Google ID token locally (signature, audience, expiry). Raises ValueError."""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    claims = google_id_token.verify_oauth2_token(
        token, google_requests.Request(), settings.GOOGLE_CLIENT_ID
    )
    if claims.get("email_verified") is not True:
        raise ValueError("Google account email is not verified.")
    if claims.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}:
        raise ValueError("Unexpected Google token issuer.")
    return claims


@csrf_exempt
@api_view("POST")
def google_auth(request):
    """Verify a Google ID token from Google Identity Services; return the profile.

    The backend stays stateless: it only proves identity. The browser creates/logs
    into its local account from the verified email/name it gets back here.
    """
    if not settings.GOOGLE_CLIENT_ID:
        return _err("Google sign-in is not configured on the server (set GOOGLE_CLIENT_ID).", 503)
    payload = read_json(request, max_bytes=8 * 1024)
    token = as_str(payload.get("credential"), "credential", settings.MAX_GOOGLE_TOKEN_CHARS)
    if not token:
        return _err("Missing Google credential.")
    try:
        claims = _verify_google_token(token)
    except Exception:  # noqa: BLE001 - any verification failure is a bad credential
        return _err("Google sign-in could not be verified. Please try again.", 401)

    email = str(claims.get("email") or "").strip().lower()
    if not email or not is_allowed_signup_email(email, settings.ALLOWED_SIGNUP_DOMAINS):
        return _err(
            "Only professional emails are allowed. Please use your @gmail.com or "
            "@zoho.com / @zoho.in / @zoho.eu email.",
            403,
        )
    return JsonResponse({
        "email": email,
        "name": str(claims.get("name") or claims.get("given_name") or "")[:100],
    })


@csrf_exempt
@api_view("POST")
def suggest_roles(request):
    """Turn the user's skills into exact job titles for one-click searches."""
    payload = read_json(request, max_bytes=32 * 1024)
    skills = as_list(
        payload.get("skills"), "skills", settings.SEARCH_MAX_SKILLS,
        settings.SEARCH_MAX_SKILL_CHARS,
    )
    if not skills:
        return _err("Add some skills to your profile first.")
    text = as_str(payload.get("text"), "text", 3000)
    return JsonResponse({"roles": skill_lib.suggest_roles_for_skills(skills, text=text)})


@csrf_exempt
@api_view("POST")
def search(request):
    payload = read_json(request, max_bytes=settings.MAX_JSON_BYTES)
    profile = as_dict(payload.get("profile"), "profile")
    prefs = as_dict(payload.get("prefs"), "prefs")

    role = as_str(prefs.get("role"), "role", settings.SEARCH_MAX_QUERY_CHARS)
    skills = as_list(
        profile.get("skills"), "skills", settings.SEARCH_MAX_SKILLS,
        settings.SEARCH_MAX_SKILL_CHARS,
    )
    if not role and not skills:
        return _err("Enter a desired role, or add skills to your profile.")
    query = role or " ".join(skills[:3])

    clean_prefs = {
        "role": role,
        "min_exp": as_number(prefs.get("min_exp"), "min_exp", 0, 50),
        "max_exp": as_number(prefs.get("max_exp"), "max_exp", 0, 50),
        "min_salary": as_number(
            prefs.get("min_salary"), "min_salary", 0, 1_000_000_000
        ),
        "currency": as_str(prefs.get("currency"), "currency", 8).upper() or "USD",
        "location": as_str(prefs.get("location"), "location", 80),
        "remote_only": as_bool(prefs.get("remote_only"), "remote_only", True),
        "open_to_my_region": as_bool(
            prefs.get("open_to_my_region"), "open_to_my_region", True
        ),
    }
    if clean_prefs["currency"] not in settings.RATES_TO_USD:
        clean_prefs["currency"] = "USD"
    if (
        clean_prefs["min_exp"] is not None
        and clean_prefs["max_exp"] is not None
        and clean_prefs["min_exp"] > clean_prefs["max_exp"]
    ):
        clean_prefs["min_exp"], clean_prefs["max_exp"] = (
            clean_prefs["max_exp"],
            clean_prefs["min_exp"],
        )

    raw, errors, disabled = providers.fetch_all(query)
    jobs = matching.rank(raw, {"skills": skills}, clean_prefs)[
        : settings.SEARCH_MAX_RESULTS
    ]
    counts = {}
    for job in jobs:
        counts[job["source"]] = counts.get(job["source"], 0) + 1
    return JsonResponse({
        "jobs": jobs,
        "meta": {
            "query": query,
            "fetched": len(raw),
            "matched": len(jobs),
            "by_source": counts,
            "errors": errors,
            "disabled": disabled,
        },
    })
