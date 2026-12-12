"""Heuristic resume parser. Stateless: bytes in, dict out, nothing is stored."""
from __future__ import annotations

import io
import re
import zipfile
from datetime import date

from .security import normalize_profile_url
from .skills import ROLE_SKILLS, SKILL_PATTERNS, suggest_roles_for_skills

# Hard caps so a tiny compressed file (zip bomb / huge PDF) cannot pin a worker.
MAX_TEXT_CHARS = 200_000
MAX_PDF_PAGES = 40
MAX_DOCX_UNCOMPRESSED_BYTES = 20 * 1024 * 1024

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s,;|)]+"
    r"|(?:github|linkedin|gitlab|behance|medium)\.com/[^\s,;|)]+"
    r"|(?<![@\w-])(?:[a-z0-9-]{2,}\.)+(?:com|dev|io|me|app|online|co|in|ai|net|org|xyz)(?:/[^\s,;|)]*)?",
    re.I,
)
GO_LIST_RE = re.compile(r"(?:[,|;•·/]\s*)Go(?:\s*[,|;•·/)]|\s*$)", re.M)

MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
_MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|\d{1,2})"
DATE_RANGE_RE = re.compile(
    rf"(?:(?P<sm>{_MON})[\s/.,]+)?(?P<sy>(?:19|20)\d{{2}})\s*(?:-|–|—|to|until|till)\s*"
    rf"(?:(?:(?P<em>{_MON})[\s/.,]+)?(?P<ey>(?:19|20)\d{{2}})|(?P<pres>present|current|now|till date|ongoing))",
    re.I,
)

SECTION_ALIASES = {
    "experience": {"experience", "work experience", "professional experience", "employment", "employment history", "work history", "career history", "internship", "internships"},
    "education": {"education", "academic", "academics", "qualifications", "education & training", "academic qualifications"},
    "skills": {"skills", "technical skills", "core competencies", "key skills", "tech stack", "technologies"},
    "summary": {"summary", "profile", "objective", "about me", "professional summary", "career objective"},
    "projects": {"projects", "personal projects", "academic projects"},
    "other": {"certifications", "achievements", "awards", "languages", "interests", "hobbies", "references", "publications"},
}
HEADING_TO_SECTION = {h: s for s, hs in SECTION_ALIASES.items() for h in hs}

DEGREE_ABBR_RE = re.compile(r"\b(?:B\.?Tech|B\.?E\.?|B\.?Sc|BCA|MCA|M\.?Tech|M\.?Sc|MBA|BBA|B\.?Com|M\.?Com|Ph\.?D)(?=[\s,.\-–(]|$)")
DEGREE_WORD_RE = re.compile(r"\b(?:bachelor|master|doctorate|diploma|associate degree)", re.I)
EXPLICIT_YEARS_RE = re.compile(r"(\d{1,2}(?:\.\d)?)\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:professional\s+|relevant\s+|total\s+|industry\s+)?experience", re.I)
NOT_NAMES = {"resume", "curriculum", "vitae", "cv", "profile", "summary", "contact", "address", "portfolio"}
NAME_STOP = {"managed", "built", "led", "developed", "maintained", "designed", "created", "worked",
             "responsible", "experience", "skills", "education", "using", "deployed", "automated",
             "configured", "implemented"}


def _checked_docx(data: bytes) -> None:
    """Reject DOCX zip bombs before python-docx decompresses them."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if "word/document.xml" not in archive.namelist():
            raise ValueError("This file is not a valid DOCX document.")
        infos = archive.infolist()
        if len(infos) > 5000:
            raise ValueError("This DOCX contains too many parts to be a resume.")
        expanded = sum(info.file_size for info in infos)
        if expanded > MAX_DOCX_UNCOMPRESSED_BYTES:
            raise ValueError("This DOCX expands too much to be a resume.")


def extract_text(filename: str, data: bytes, max_chars: int = MAX_TEXT_CHARS) -> str:
    name = (filename or "").lower()
    limit = max(1000, min(int(max_chars or MAX_TEXT_CHARS), MAX_TEXT_CHARS))
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        if b"%PDF-" not in data[:1024]:
            raise ValueError("This file is not a valid PDF.")
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("This PDF is password-protected.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError(f"This PDF has too many pages (max {MAX_PDF_PAGES}).")
        parts, total = [], 0
        for page in reader.pages:
            chunk = page.extract_text() or ""
            parts.append(chunk)
            total += len(chunk)
            if total >= limit:
                break
        return "\n".join(parts)[:limit]
    if name.endswith(".docx"):
        if not data.startswith(b"PK\x03\x04"):
            raise ValueError("This file is not a valid DOCX document.")
        _checked_docx(data)
        from docx import Document

        doc = Document(io.BytesIO(data))
        parts, total = [], 0
        for paragraph in doc.paragraphs:
            parts.append(paragraph.text)
            total += len(paragraph.text)
            if total >= limit:
                break
        if total < limit:
            for table in doc.tables:
                row_text = " | ".join(cell.text for cell in row.cells)
                parts.append(row_text)
                total += len(row_text)
                if total >= limit:
                    break
        return "\n".join(parts)[:limit]
    if name.endswith((".txt", ".md")):
        # Decode at most 4 bytes per character, then apply the same hard cap.
        return data[: limit * 4].decode("utf-8", errors="ignore")[:limit]
    raise ValueError("Unsupported file type. Upload a PDF, DOCX, TXT or MD file.")


def _lines(text: str) -> list[str]:
    return [re.sub(r"\s+", " ", ln).strip() for ln in text.replace("\r", "\n").split("\n") if ln.strip()]


def _split_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for ln in lines:
        key = re.sub(r"[^a-z& ]", "", ln.lower()).strip()
        if len(ln) <= 40 and key in HEADING_TO_SECTION:
            current = HEADING_TO_SECTION[key]
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(ln)
    return sections


def _name(lines: list[str], limit: int = 6) -> str:
    for ln in lines[:limit]:
        words = ln.split()
        if not 2 <= len(words) <= 4 or any(c.isdigit() or c in "@/:" for c in ln):
            continue
        if any(w.lower().strip(".,") in NOT_NAMES | NAME_STOP for w in words):
            continue
        if all(re.fullmatch(r"[A-Za-z.'-]+", w) for w in words):
            return ln.title() if ln.isupper() else ln
    return ""


def _name_from_email(email: str) -> str:
    """Fallback for CVs whose name line is missing: derive it from the email local part."""
    local = email.split("@", 1)[0] if email else ""
    words = [w.title() for w in re.split(r"[._+\-\d]+", local) if len(w) > 1 and w.isalpha()]
    return " ".join(words[:3])


def _phone(text: str) -> str:
    for m in re.finditer(r"\+?\d[\d\s().-]{8,16}\d", text):
        digits = re.sub(r"\D", "", m.group(0))
        if 10 <= len(digits) <= 13 and not DATE_RANGE_RE.search(m.group(0)):
            return m.group(0).strip()
    return ""


def _month(token: str | None, default: int) -> int:
    if not token:
        return default
    if token.isdigit():
        n = int(token)
        return n if 1 <= n <= 12 else default
    return MONTHS.get(token[:3].lower(), default)


def _ranges(lines: list[str], today: date):
    """Yield (start_idx, end_idx, line, matched_text) for each date range in the lines."""
    for ln in lines:
        for m in DATE_RANGE_RE.finditer(ln):
            start = int(m["sy"]) * 12 + _month(m["sm"], 6) - 1
            if m["pres"]:
                end = today.year * 12 + today.month - 1
            else:
                end = int(m["ey"]) * 12 + _month(m["em"], 6) - 1
            if end >= start and end - start <= 12 * 45:
                yield start, end, ln, m.group(0)


def _merged_years(spans: list[tuple[int, int]]) -> float:
    total, cur_s, cur_e = 0, None, None
    for s, e in sorted(spans):
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return round(total / 12, 1)


def _experience(sections: dict, lines: list[str], today: date):
    exp_lines = sections.get("experience")
    if not exp_lines:  # fall back to everything that isn't education/header
        edu = set(sections.get("education", []))
        exp_lines = [ln for ln in lines if ln not in edu]
    entries, spans = [], []
    for s, e, ln, matched in _ranges(exp_lines, today):
        spans.append((s, e))
        context = ln.replace(matched, "").strip(" -–—|,()")
        if len(context) < 4:
            idx = exp_lines.index(ln)
            context = exp_lines[idx - 1] if idx > 0 else ""
        entries.append(f"{context} ({matched.strip()})".strip() if context else matched.strip())
    if not entries:  # CVs without date ranges still get their experience lines autofilled
        entries = [ln for ln in exp_lines if len(ln) > 12]
    return entries[:10], _merged_years(spans)


def _education(sections: dict, lines: list[str]) -> list[str]:
    block = sections.get("education")
    if block:
        return block[:8]
    return [ln for ln in lines if DEGREE_ABBR_RE.search(ln) or DEGREE_WORD_RE.search(ln)][:5]


def _skills(text: str) -> list[str]:
    found: list[tuple[int, str]] = []
    for canon, pat in SKILL_PATTERNS:
        m = pat.search(text)
        if m:
            found.append((m.start(), canon))
    if "Golang" not in {c for _, c in found} and GO_LIST_RE.search(text):
        found.append((GO_LIST_RE.search(text).start(), "Golang"))
    return [c for _, c in sorted(found)][:40]


def _suggest_roles(text: str, skills: list[str]) -> list[str]:
    """Suggest exact roles from skills plus role words found in the CV text."""
    return suggest_roles_for_skills(skills, limit=3, text=text)


def parse_text(text: str, today: date | None = None, max_chars: int = MAX_TEXT_CHARS) -> dict:
    today = today or date.today()
    text = str(text or "")[: max(1000, min(int(max_chars or MAX_TEXT_CHARS), MAX_TEXT_CHARS))]
    lines = _lines(text)
    sections = _split_sections(lines)
    skills = _skills(text)
    exp_entries, years = _experience(sections, lines, today)
    if years == 0:
        explicit = [float(x) for x in EXPLICIT_YEARS_RE.findall(text)]
        years = max(explicit, default=0.0)
    emails = EMAIL_RE.findall(text)
    email = emails[0][:254] if emails else ""
    email_name = _name_from_email(email)
    links = []
    for candidate in URL_RE.findall(text):
        if "@" in candidate:
            continue
        safe = normalize_profile_url(candidate.rstrip("."))
        if safe and safe not in links:
            links.append(safe)
        if len(links) >= 6:
            break
    # A real name in the top lines wins; otherwise derive it from the email rather
    # than mistaking a later sentence (e.g. "Managed Kubernetes on AWS") for a name.
    name = _name(lines, 3) or email_name or _name(lines)
    return {
        "name": name[:120],
        "email": email,
        "phone": _phone(text)[:40],
        "links": links,
        "skills": skills,
        "education": [line[:300] for line in _education(sections, lines)][:8],
        "experience": [entry[:300] for entry in exp_entries][:10],
        "experience_years": max(0.0, min(60.0, years)),
        "summary": " ".join(sections.get("summary", [])[:3])[:400],
        "suggested_roles": _suggest_roles(text, skills),
    }
