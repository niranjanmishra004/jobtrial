"""Strict request validation for the public JSON API.

Every endpoint reads its body through :func:`read_json`, so malformed or
oversized payloads become clean JSON 4xx responses instead of Django debug
pages or 500s.
"""
from __future__ import annotations

import json

from django.conf import settings
from django.core.exceptions import RequestDataTooBig

from .security import clamp_number


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def _reject_constant(value):
    raise ValueError(f"Non-finite number {value!r} is not allowed.")


def read_json(request, max_bytes: int | None = None) -> dict:
    """Read a JSON object from a request, enforcing Content-Type and size limits."""
    limit = max_bytes or settings.MAX_JSON_BYTES
    content_type = (request.content_type or "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise ApiError("Content-Type must be application/json.", 415)

    try:
        declared_length = int(request.META.get("CONTENT_LENGTH") or 0)
    except (TypeError, ValueError):
        declared_length = 0
    if declared_length > limit:
        raise ApiError("Request body is too large.", 413)
    try:
        raw = request.body
    except RequestDataTooBig:
        raise ApiError("Request body is too large.", 413)
    if len(raw) > limit:
        raise ApiError("Request body is too large.", 413)

    try:
        payload = json.loads(raw or b"{}", parse_constant=_reject_constant)
    except (TypeError, ValueError, UnicodeDecodeError, RecursionError):
        raise ApiError("Invalid JSON.")
    if not isinstance(payload, dict):
        raise ApiError("JSON body must be an object.")
    return payload


def require_multipart(request) -> None:
    content_type = (request.content_type or "").split(";", 1)[0].strip().lower()
    if content_type != "multipart/form-data":
        raise ApiError("Content-Type must be multipart/form-data.", 415)


def as_dict(value, field: str) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ApiError(f"'{field}' must be an object.")
    return value


def as_str(value, field: str, max_len: int, default: str = "") -> str:
    if value is None:
        return default
    if not isinstance(value, str):
        raise ApiError(f"'{field}' must be a string.")
    return value.strip()[:max_len]


def as_list(value, field: str, max_items: int, max_item_len: int) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ApiError(f"'{field}' must be a list.")
    out: list[str] = []
    for item in value[:max_items]:
        if not isinstance(item, str):
            continue
        item = item.strip()
        if item:
            out.append(item[:max_item_len])
    return out


def as_bool(value, field: str, default: bool = False) -> bool:
    if value is None:
        return default
    if not isinstance(value, bool):
        raise ApiError(f"'{field}' must be true or false.")
    return value


def as_number(value, field: str, minimum: float, maximum: float, default=None):
    if value in (None, ""):
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ApiError(f"'{field}' must be a number.")
    number = clamp_number(value, minimum, maximum)
    if number is None:
        raise ApiError(f"'{field}' must be a finite number.")
    return number
