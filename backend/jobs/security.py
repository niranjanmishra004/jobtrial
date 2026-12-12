"""Small security primitives shared by the API, providers and resume parser."""
from __future__ import annotations

import ipaddress
import math
from urllib.parse import urlsplit, urlunsplit

ALLOWED_URL_SCHEMES = {"http", "https"}
MAX_URL_LENGTH = 2048
_BLOCKED_HOSTS = {"localhost", "localhost.localdomain", "metadata.google.internal"}


def safe_http_url(value) -> str:
    """Return a normalised http(s) URL, or "" for anything unsafe.

    This is the single choke point for URLs that originate outside the app
    (job boards, parsed resumes, imported backups). It blocks javascript:,
    data:, file:, vbscript:, credentials in URLs, control characters and
    loopback/private/link-local hosts.
    """
    if not isinstance(value, str):
        return ""
    raw = value.strip()
    if not raw or len(raw) > MAX_URL_LENGTH:
        return ""
    if any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in raw):
        return ""
    # Browsers treat backslashes as slashes in special URLs, which can make a
    # URL's real host differ from Python's parser; reject rather than guess.
    if "\\" in raw:
        return ""
    try:
        parts = urlsplit(raw)
    except ValueError:
        return ""
    if parts.scheme.lower() not in ALLOWED_URL_SCHEMES or not parts.hostname:
        return ""

    host = parts.hostname.lower().rstrip(".")
    if host in _BLOCKED_HOSTS or host.endswith(".local"):
        return ""
    try:
        ip = ipaddress.ip_address(host)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return ""
    except ValueError:
        pass  # normal DNS hostname

    # Never carry embedded credentials (https://user:pass@host/...).
    if "@" in parts.netloc:
        return ""
    netloc = parts.netloc
    if not netloc:
        return ""
    try:
        parts.port  # noqa: B018 - raises ValueError on an invalid port
    except ValueError:
        return ""
    return urlunsplit(
        (parts.scheme.lower(), netloc, parts.path or "", parts.query, parts.fragment)
    )


def normalize_profile_url(value) -> str:
    """Normalise a portfolio URL parsed from a resume ("github.com/x" -> https://...)."""
    if not isinstance(value, str):
        return ""
    raw = value.strip().rstrip(".,;")
    if not raw:
        return ""
    if raw.startswith("//"):
        raw = "https:" + raw
    elif "://" not in raw:
        raw = "https://" + raw.lstrip("/")
    return safe_http_url(raw)


def clamp_number(value, minimum: float, maximum: float):
    """Parse a finite number from JSON (numbers or numeric strings) and clamp it."""
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return max(minimum, min(maximum, number))


def is_allowed_signup_email(email: str, allowed_domains: set[str]) -> bool:
    domain = (email or "").strip().lower().rsplit("@", 1)[-1]
    return "@" in (email or "") and domain in allowed_domains
