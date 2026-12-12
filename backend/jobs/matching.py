"""Filtering + ranking of normalized jobs against a profile and the user's preferences."""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone

from django.conf import settings

from .skills import aliases_for

STOP = {"a", "an", "the", "and", "or", "of", "for", "in", "at", "to", "with", "senior", "junior", "jr", "sr", "remote", "ii", "iii"}
GENERIC = {"engineer", "developer", "specialist", "manager", "lead", "executive", "associate", "analyst", "consultant", "officer", "intern"}
SYNONYMS = {
    "sysadmin": ["system", "administrator"], "sre": ["site", "reliability"], "devops": ["sre"],
    "swe": ["software"], "fullstack": ["full", "stack"],
    "graphic": ["visual", "creative"], "ux": ["ui", "user", "experience"], "ui": ["ux"],
    "php": ["laravel", "symfony", "magento", "wordpress", "woocommerce"],
}
RESTRICT_RE = re.compile(
    r"\b(us|usa|u\.s\.|united states|canada|uk|united kingdom|europe|eu|emea|latam|north america|germany|france|spain|"
    r"netherlands|australia|brazil|mexico|berlin|munich|hamburg|frankfurt|cologne)\b", re.I)
ALLOW_RE = re.compile(r"\b(worldwide|anywhere|global|international|apac|asia|india)\b", re.I)
TOKEN_RE = re.compile(r"[a-z0-9+#]+")


def _norm(t: str) -> str:
    return t[:-1] if len(t) > 4 and t.endswith("s") and not t.endswith("ss") else t


def _toks(text: str) -> set[str]:
    return {_norm(t) for t in TOKEN_RE.findall(text.lower())}


def _num(v):
    if v in (None, "") or isinstance(v, bool):
        return None
    try:
        number = float(v)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def to_usd(amount, currency):
    number = _num(amount)
    if number is None or number < 0:
        return None
    rate = settings.RATES_TO_USD.get(str(currency or "USD").upper(), 1.0)
    return number * rate


def required_years(text: str):
    """Returns (lo, hi) where hi=None means open-ended ('5+ years'); None if not stated."""
    text = str(text or "")
    m = re.search(r"(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\s*\+?\s*(?:years|yrs|yr)", text, re.I)
    if m:
        return int(m[1]), int(m[2])
    m = re.search(r"(\d{1,2})\s*(\+|plus)?\s*(?:years|yrs)", text, re.I)
    if m and int(m[1]) <= 25:
        return (int(m[1]), None) if m[2] else (int(m[1]), int(m[1]))
    return None


def region_restricted(location: str, user_location: str) -> bool:
    location = str(location or "")
    user_location = str(user_location or "")
    if not location:
        return False
    allow = ALLOW_RE.search(location) or (user_location and user_location.lower() in location.lower())
    return bool(RESTRICT_RE.search(location)) and not allow


def _days_old(iso: str | None):
    if not iso:
        return None
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(str(iso))).days
    except (TypeError, ValueError):
        return None


def rank(jobs: list[dict], profile: dict, prefs: dict) -> list[dict]:
    jobs = jobs if isinstance(jobs, list) else []
    profile = profile if isinstance(profile, dict) else {}
    prefs = prefs if isinstance(prefs, dict) else {}
    skills = [
        s[:50] for s in (profile.get("skills") or [])
        if isinstance(s, str) and s.strip()
    ][:60]
    skill_aliases = {s: aliases_for(s) for s in skills}
    raw_base = [
        t for t in TOKEN_RE.findall(str(prefs.get("role") or "").lower()) if t not in STOP
    ]
    base = [_norm(t) for t in raw_base]
    extra = set()
    for t in raw_base:  # look up before normalising ("devops" -> "devop" loses the key)
        for syn in SYNONYMS.get(t, []):
            extra.add(_norm(syn))
            extra.update(_norm(s) for s in SYNONYMS.get(syn, []))
    specific = {t for t in base if t not in GENERIC} or set(base)
    wanted = specific | extra
    min_exp, max_exp = _num(prefs.get("min_exp")), _num(prefs.get("max_exp"))
    min_sal = to_usd(_num(prefs.get("min_salary")), prefs.get("currency"))
    user_loc = str(prefs.get("location") or "").strip()[:80]
    remote_only = prefs.get("remote_only", True) is not False
    open_region = prefs.get("open_to_my_region", True) is not False

    seen, out = set(), []
    for job in jobs:
        key = (job["title"].lower(), job["company"].lower())
        if key in seen or not job["title"]:
            continue
        seen.add(key)

        title_t, tag_t = _toks(job["title"]), _toks(" ".join(job["tags"]))
        text = f"{job['title']} {' '.join(job['tags'])} {job['description']}"
        lower = text.lower()
        if wanted:
            # Exact openings only: the role (or a synonym) must appear in the title,
            # or in tags on a title that already looks like that kind of role.
            # Otherwise description mentions leak junk in (e.g. an "Office Assistant"
            # whose description mentions PHP showing up for PHP Developer).
            if wanted & title_t:
                role_score = 40 * len(set(base) & title_t | (extra & title_t and specific)) / max(len(base), 1)
                role_score = min(40, max(role_score, 20))
            elif wanted & tag_t and (title_t & set(base)):
                role_score = 15
            else:
                continue
        else:
            role_score = 0

        remote = job["remote"] or "remote" in lower[:600]
        if remote_only and not remote:
            continue
        restricted = region_restricted(job["location"], user_loc)
        if restricted and open_region:
            continue

        req = required_years(text)
        if req and (min_exp is not None or max_exp is not None):
            lo, hi = req
            want_lo, want_hi = min_exp if min_exp is not None else 0, max_exp if max_exp is not None else 99
            if (hi is not None and hi < want_lo) or lo > want_hi:
                continue

        usd_max = to_usd(job["salary_max"] or job["salary_min"], job["currency"])
        if min_sal and usd_max is not None and usd_max < min_sal:
            continue

        matched = [s for s, al in skill_aliases.items()
                   if any(re.search(r"(?<![a-z0-9+#])" + re.escape(a) + r"(?![a-z0-9+#])", lower) for a in al)]
        skill_score = 40 * min(len(matched) / max(min(len(skills), 8), 1), 1) if skills else 0
        age = _days_old(job["posted_at"])
        recency = 0 if age is None else 10 if age <= 3 else 7 if age <= 7 else 5 if age <= 14 else 3 if age <= 30 else 0
        score = role_score + skill_score + recency + (5 if remote else 0) - (25 if restricted else 0)

        out.append({
            "id": job["id"], "source": job["source"], "title": job["title"], "company": job["company"],
            "location": job["location"], "remote": remote, "url": job["url"], "posted_at": job["posted_at"],
            "salary_min": job["salary_min"], "salary_max": job["salary_max"], "currency": job["currency"],
            "salary_known": bool(job["salary_min"] or job["salary_max"]), "tags": job["tags"][:8],
            "snippet": job["description"][:320], "matched_skills": matched,
            "exp_required": list(req) if req else None, "region_restricted": restricted,
            "score": max(0, min(100, round(score))),
        })
    out.sort(key=lambda j: (j["score"], j["posted_at"] or ""), reverse=True)
    return out
