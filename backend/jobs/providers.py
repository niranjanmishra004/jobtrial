"""Job sources: public APIs/feeds (fetched) + deep links to sites that forbid scraping."""
from __future__ import annotations

import hashlib
import html
import json
import logging
import math
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import requests
from defusedxml import ElementTree as SafeET
from django.conf import settings
from django.core.cache import cache

from .matching import SYNONYMS
from .security import safe_http_url

log = logging.getLogger("jobs")
TIMEOUT = 12
MAX_HTTP_BYTES = 5 * 1024 * 1024
MAX_JOBS_PER_PROVIDER = 300
HEADERS = {"User-Agent": "JobTrail/1.0 (personal job-search aggregator)", "Accept": "application/json, text/xml"}
TAG_RE = re.compile(r"<[^>]+>")


class Disabled(Exception):
    """Provider needs configuration (e.g. API keys) that is not present."""


def clean(text: str | None, limit: int = 3000) -> str:
    # Cap the input before html.unescape so a hostile provider cannot make the
    # regex/HTML work arbitrarily expensive.
    text = str(text or "")[:20000]
    text = html.unescape(TAG_RE.sub(" ", text))
    return re.sub(r"\s+", " ", text).strip()[:limit]


def _num(value):
    """Normalise a numeric field from an untrusted provider response."""
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _iso(value) -> str | None:
    try:
        if value in (None, ""):
            return None
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value, tz=timezone.utc).isoformat()
        s = str(value).strip()
        if re.fullmatch(r"\d{9,11}", s):
            return datetime.fromtimestamp(int(s), tz=timezone.utc).isoformat()
        try:
            dt = parsedate_to_datetime(s)  # RFC 2822 (RSS)
        except (TypeError, ValueError):
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except (ValueError, OverflowError, OSError):
        return None


def parse_salary_text(s: str | None):
    """'$50k - $70k' -> (50000, 70000, 'USD'). Best effort; returns Nones when unsure."""
    if not s:
        return None, None, None
    cur = "USD" if "$" in s else "EUR" if "€" in s else "GBP" if "£" in s else "INR" if ("₹" in s or "inr" in s.lower()) else None
    nums = []
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s*([kKmM])?", s):
        v = float(m.group(1).replace(",", ""))
        v *= {"k": 1e3, "m": 1e6}.get((m.group(2) or "").lower(), 1)
        if v >= 1000:
            nums.append(v)
    if not nums:
        return None, None, None
    return min(nums), max(nums), cur or "USD"


def _job(source, ext_id, title, company, location, url, posted, smin, smax, cur, tags, desc, remote=True):
    currency = str(cur or "USD").upper()
    if currency not in settings.RATES_TO_USD:
        currency = "USD"
    safe_tags = [clean(str(tag), 60) for tag in (tags or []) if str(tag).strip()][:15]
    return {
        "id": f"{source}:{clean(str(ext_id or ''), 160)}",
        "source": source,
        "title": clean(title, 200),
        "company": clean(company, 120),
        "location": clean(location, 120),
        # Job links are rendered as clickable hrefs in the browser: allow only
        # http(s), never javascript:/data:/file: URLs from a job feed.
        "url": safe_http_url(url),
        "posted_at": _iso(posted),
        "salary_min": _num(smin),
        "salary_max": _num(smax),
        "currency": currency,
        "tags": safe_tags,
        "description": clean(desc),
        "remote": bool(remote),
    }


def _http_get(url: str, params: dict | None = None) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("Provider URL must be HTTPS.")
    raw = url + "?" + "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
    key = "http:" + hashlib.md5(raw.encode()).hexdigest()
    hit = cache.get(key)
    if hit is not None:
        return hit
    # Redirects are disabled: an allowed provider could otherwise redirect the
    # server to a private/metadata endpoint (SSRF). A redirect simply marks that
    # source unavailable for this search.
    with requests.get(
        url,
        params=params,
        headers=HEADERS,
        timeout=(3.05, TIMEOUT),
        allow_redirects=False,
        stream=True,
    ) as resp:
        if resp.is_redirect:
            raise requests.RequestException("unexpected redirect")
        resp.raise_for_status()
        chunks, total = [], 0
        for chunk in resp.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue
            total += len(chunk)
            if total > MAX_HTTP_BYTES:
                raise requests.RequestException("response too large")
            chunks.append(chunk)
        text = b"".join(chunks).decode(resp.encoding or "utf-8", errors="replace")
    cache.set(key, text, settings.SEARCH_CACHE_SECONDS)
    return text


# ---- providers: fn(query) -> list[job] -------------------------------------------------
def remoteok(q):
    data = json.loads(_http_get("https://remoteok.com/api"))
    return [
        _job("remoteok", j.get("id"), j["position"], j.get("company"), j.get("location") or "Worldwide",
             j.get("url") or j.get("apply_url"), j.get("date"), j.get("salary_min"), j.get("salary_max"),
             "USD", j.get("tags"), j.get("description"))
        for j in data[:MAX_JOBS_PER_PROVIDER] if isinstance(j, dict) and j.get("position")
    ][:MAX_JOBS_PER_PROVIDER]


def remotive(q):
    data = json.loads(_http_get("https://remotive.com/api/remote-jobs", {"search": q, "limit": 100}))
    out = []
    for j in data.get("jobs", [])[:MAX_JOBS_PER_PROVIDER]:
        lo, hi, cur = parse_salary_text(j.get("salary"))
        out.append(_job("remotive", j["id"], j["title"], j.get("company_name"), j.get("candidate_required_location"),
                        j.get("url"), j.get("publication_date"), lo, hi, cur, j.get("tags"), j.get("description")))
    return out


def jobicy(q):
    data = json.loads(_http_get("https://jobicy.com/api/v2/remote-jobs", {"count": 50, "tag": q}))
    return [
        _job("jobicy", j["id"], j["jobTitle"], j.get("companyName"), j.get("jobGeo"), j.get("url"), j.get("pubDate"),
             j.get("annualSalaryMin"), j.get("annualSalaryMax"), j.get("salaryCurrency"),
             j.get("jobIndustry") or [], j.get("jobExcerpt"))
        for j in data.get("jobs", [])[:MAX_JOBS_PER_PROVIDER]
    ]


def arbeitnow(q):
    data = json.loads(_http_get("https://www.arbeitnow.com/api/job-board-api"))
    return [
        _job("arbeitnow", j["slug"], j["title"], j.get("company_name"), j.get("location"), j.get("url"),
             j.get("created_at"), None, None, "EUR", j.get("tags"), j.get("description"), remote=j.get("remote", False))
        for j in data.get("data", [])[:MAX_JOBS_PER_PROVIDER]
    ]


def weworkremotely(q):
    # defusedxml blocks entity-expansion / external-entity attacks in the feed.
    root = SafeET.fromstring(_http_get("https://weworkremotely.com/remote-jobs.rss"))
    out = []
    for item in list(root.iter("item"))[:MAX_JOBS_PER_PROVIDER]:
        raw_title = item.findtext("title") or ""
        company, sep, title = raw_title.partition(": ")
        if not sep:
            company, title = "", raw_title
        link = item.findtext("link") or ""
        out.append(_job("weworkremotely", link.rsplit("/", 1)[-1], title, company, item.findtext("region") or "Worldwide",
                        link, item.findtext("pubDate"), None, None, None, [item.findtext("category") or ""],
                        item.findtext("description")))
    return out


# Public Greenhouse boards of real companies: exact openings with direct apply links.
# Small boards include full descriptions for skill matching; large ones use metadata only.
PREFILTER_STOP = {"engineer", "develop", "developer", "specialist", "manager", "lead",
                  "executive", "associate", "analyst", "consultant", "senior", "junior",
                  "remote", "role", "job", "jobs", "the", "and", "for", "with"}


def query_tokens(q: str) -> list[str]:
    """Role-specific words only, so broad words like 'engineer' don't flood the feed."""
    base = [t for t in re.split(r"\W+", q.lower()) if len(t) > 2 and t not in PREFILTER_STOP]
    tokens = set(base)
    for t in base:
        tokens.update(SYNONYMS.get(t, []))
    if "sre" in tokens:
        tokens.update({"site", "reliability"})
    return [t for t in tokens if len(t) > 2 and t not in PREFILTER_STOP]



GREENHOUSE_BOARDS = {
    "gitlab": ("GitLab", False), "grafanalabs": ("Grafana Labs", True),
    "datadog": ("Datadog", False), "mongodb": ("MongoDB", False),
    "elastic": ("Elastic", False), "cloudflare": ("Cloudflare", False),
    "canonical": ("Canonical", False), "databricks": ("Databricks", False),
    "newrelic": ("New Relic", True), "pagerduty": ("PagerDuty", True),
    "launchdarkly": ("LaunchDarkly", True), "circleci": ("CircleCI", True),
    "asana": ("Asana", True), "airtable": ("Airtable", True),
}


def _greenhouse_board(item, tokens):
    token, (company, with_content) = item
    data = json.loads(_http_get(
        f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
        {"content": "true" if with_content else "false"},
    ))
    out = []
    for j in data.get("jobs", [])[:300]:
        title = j.get("title") or ""
        meta = j.get("metadata") or []
        dept = next((m.get("value", "") for m in meta if m.get("type") == "department"), "")
        office = next((m.get("value", "") for m in meta if m.get("type") == "office"), "")
        if tokens and not any(t in f"{title} {dept} {company}".lower() for t in tokens):
            continue
        loc = (j.get("location") or {}).get("name") or "Remote"
        content = j.get("content") or ""
        tags = [t for t in (dept, office, company) if t]
        out.append(_job(
            "greenhouse", f"{token}-{j.get('id')}", title, company, loc,
            j.get("absolute_url"), j.get("updated_at"), None, None, "USD", tags,
            content or f"{title} at {company} — {dept} ({loc})",
            remote=any(w in f"{loc} {office}".lower()
                       for w in ("remote", "anywhere", "worldwide", "home based", "global")),
        ))
    return out


def greenhouse(q):
    """Exact current openings on real company job boards (public API, no key)."""
    tokens = query_tokens(q)
    out = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(_greenhouse_board, item, tokens) for item in GREENHOUSE_BOARDS.items()]
        for fut in as_completed(futures):
            try:
                out.extend(fut.result())
            except Exception as exc:  # noqa: BLE001 - one board never breaks the search
                log.warning("greenhouse board failed (%s)", type(exc).__name__)
    return out[:MAX_JOBS_PER_PROVIDER]


# Public Ashby boards of real companies: exact openings with direct apply links.
ASHBY_BOARDS = {
    "ramp": "Ramp", "linear": "Linear", "notion": "Notion", "supabase": "Supabase",
    "mercor": "Mercor", "attio": "Attio", "posthog": "PostHog",
}


def _ashby_board(item, tokens):
    slug, company = item
    data = json.loads(_http_get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}"))
    out = []
    for j in data.get("jobs", [])[:250]:
        if not j.get("isListed", True):
            continue
        title = (j.get("title") or "").strip()
        dept, team = j.get("department") or "", j.get("team") or ""
        if tokens and not any(t in f"{title} {dept} {team}".lower() for t in tokens):
            continue
        locations = [j.get("location") or ""]
        locations += [s.get("location") or "" for s in (j.get("secondaryLocations") or [])]
        loc = "; ".join(x for x in locations if x) or "Remote"
        out.append(_job(
            "ashby", j.get("id"), title, company, loc,
            j.get("jobUrl") or j.get("applyUrl"), j.get("publishedAt"), None, None, "USD",
            [t for t in (dept, team, company) if t],
            j.get("descriptionPlain") or f"{title} at {company} — {dept} ({loc})",
            remote=bool(j.get("isRemote")) or "remote" in loc.lower(),
        ))
    return out


def ashby(q):
    """Exact current openings on company Ashby boards (public API, no key)."""
    tokens = query_tokens(q)
    out = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(_ashby_board, item, tokens) for item in ASHBY_BOARDS.items()]
        for fut in as_completed(futures):
            try:
                out.extend(fut.result())
            except Exception as exc:  # noqa: BLE001 - one board never breaks the search
                log.warning("ashby board failed (%s)", type(exc).__name__)
    return out[:MAX_JOBS_PER_PROVIDER]


def himalayas(q):
    """Public remote-job feed (no key). Matching/filtering happens in matching.rank."""
    data = json.loads(_http_get("https://himalayas.app/jobs/api", {"limit": 100}))
    out = []
    for j in data.get("jobs", [])[:MAX_JOBS_PER_PROVIDER]:
        restrictions = j.get("locationRestrictions") or []
        loc = ", ".join(restrictions[:3]) or "Remote"
        period = (j.get("salaryPeriod") or "annual").lower()
        mult = 12 if period == "monthly" else 2080 if period == "hourly" else 1
        symbol = {"USD": "$", "INR": "₹", "EUR": "€", "GBP": "£"}.get(j.get("currency"), "")
        lo, hi, cur = parse_salary_text(f"{symbol}{j.get('minSalary') or ''} - {symbol}{j.get('maxSalary') or ''}")
        tags = list(j.get("categories") or []) + list(j.get("parentCategories") or [])
        desc = j.get("description") or j.get("excerpt") or ""
        out.append(_job(
            "himalayas", j.get("guid") or j.get("applicationLink"), j.get("title"),
            j.get("companyName"), loc, j.get("applicationLink") or j.get("guid"),
            j.get("pubDate"), lo * mult if lo else None, hi * mult if hi else None,
            cur, tags, desc, remote=(not restrictions or "remote" in desc.lower()),
        ))
    return out


def adzuna(q):
    if not (settings.ADZUNA_APP_ID and settings.ADZUNA_APP_KEY):
        raise Disabled
    cc = settings.JOB_COUNTRY
    params = {"app_id": settings.ADZUNA_APP_ID, "app_key": settings.ADZUNA_APP_KEY, "what": q,
              "results_per_page": 50, "content-type": "application/json"}
    data = json.loads(_http_get(f"https://api.adzuna.com/v1/api/jobs/{cc}/search/1", params))
    cur = {"in": "INR", "us": "USD", "gb": "GBP"}.get(cc, "USD")
    out = []
    for j in data.get("results", [])[:MAX_JOBS_PER_PROVIDER]:
        text = f"{j.get('title', '')} {j.get('description', '')}".lower()
        out.append(_job("adzuna", j["id"], j["title"], (j.get("company") or {}).get("display_name"),
                        (j.get("location") or {}).get("display_name"), j.get("redirect_url"), j.get("created"),
                        j.get("salary_min"), j.get("salary_max"), cur, [j.get("category", {}).get("label", "")],
                        j.get("description"), remote="remote" in text or "work from home" in text))
    return out


PROVIDERS = {
    "remoteok": remoteok, "remotive": remotive, "jobicy": jobicy,
    "arbeitnow": arbeitnow, "weworkremotely": weworkremotely,
    "greenhouse": greenhouse, "ashby": ashby, "himalayas": himalayas, "adzuna": adzuna,
}


def fetch_all(query: str):
    """Run all providers concurrently. One failing source never breaks the search."""
    query = str(query or "")[: settings.SEARCH_MAX_QUERY_CHARS]
    jobs, errors, disabled = [], {}, []
    with ThreadPoolExecutor(max_workers=len(PROVIDERS)) as pool:
        futures = {pool.submit(fn, query): name for name, fn in PROVIDERS.items()}
        for fut in as_completed(futures):
            name = futures[fut]
            try:
                jobs.extend(fut.result())
            except Disabled:
                disabled.append(name)
            except Exception as exc:  # noqa: BLE001 - isolate provider failures
                # Never echo raw exception text: requests/HTTPError messages can
                # contain provider URLs and (for Adzuna) the API key in query params.
                errors[name] = "unavailable"
                log.warning("provider %s failed (%s)", name, type(exc).__name__)
    return jobs, errors, disabled



