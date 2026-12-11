# JobTrail

Upload your resume, say what role you want, and JobTrail finds matching **remote jobs** from many sources, ranks them by how well they fit *your* skills, and tracks every application until you get an offer.

**Privacy by design:** your account, parsed resume, preferences and applications are stored **only in your browser** (localStorage). The Django backend is stateless: it parses an uploaded resume in memory and searches job boards, and keeps nothing.

## Features
- Dashboard workspace for every screen (Profile, Find jobs, Tracker) with one colour system and Lucide icons
- Signup / login in the browser (PBKDF2-SHA256 hashed passwords via Web Crypto)
- Server-side resume parser (PDF, DOCX, TXT, MD): name, contact, portfolio links, skills (~130 recognised + aliases like `k8s`), education, experience, total years (overlapping jobs merged, education dates ignored), suggested roles — nothing is stored
- Editable profile with CV autofill: backend-extracted fields are marked; always review and correct them
- Preferences: role, min/max experience, min salary (USD/INR/EUR/GBP), location, remote-only
- Live jobs from **Greenhouse company boards** (GitLab, Datadog, MongoDB, Elastic, Cloudflare, Grafana Labs, Canonical, Databricks…), **Ashby boards** (Ramp, Notion, Linear, Supabase, Mercor, Attio, PostHog), Himalayas, RemoteOK, Remotive, Jobicy, WeWorkRemotely and Arbeitnow (+ Adzuna for India with a free key)
- Find jobs follows the uploaded resume: target role and skills are re-derived on save, and stale role/experience/salary filters from an older profile are reset automatically; results auto-load and refresh as you edit role/filters; skill-derived role chips run exact-role searches in one click. Matching requires the role (or a synonym like Laravel/Magento for PHP) in the job title or tags — description-only mentions are not shown
- Role vocabulary covers engineering, Linux/cloud, data/QA and creative roles (Graphic Designer, UI/UX, Product Designer, Visual/Web Designer)
- Smart ranking (role fit + skill overlap + recency) and filters, including **region-restriction detection** ("USA only" jobs are hidden for non-US users)
- Application tracker: Saved → Applied → Interviewing → Offer / Rejected, with notes, history timeline, manual entries, and JSON export/import backup

## Why not scrape LinkedIn / Indeed / Glassdoor?
They prohibit automated scraping in their terms and actively block it, so a scraper would be fragile and risky. JobTrail uses official/public APIs and feeds where they exist, and generates pre-filtered search links for the rest. Adding a new source = one function in `backend/jobs/providers.py`.

## Run locally
```bash
# 1) backend  (Python 3.10+)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py test            # 17 tests
python manage.py runserver 8000

# 2) frontend (Node 18+), in a second terminal
cd frontend
npm install
npm run dev                      # http://localhost:5173 (proxies /api to :8000)
```

### Optional: India listings via Adzuna
Get a free key at https://developer.adzuna.com/ then:
```bash
export ADZUNA_APP_ID=...  ADZUNA_APP_KEY=...  JOB_COUNTRY=in
```

## Architecture
```
React (Vite)  ── localStorage: users, profile, prefs, applications
     │  POST /api/parse-resume/   (file in → JSON out, nothing stored)
     │  POST /api/suggest-roles/  (skills → exact role titles for one-click search)
     │  POST /api/search/         (profile + prefs → ranked jobs + external links)
Django (no DB)
     ├─ resume_parser.py   heuristics: sections, date-range merging, skill regex
     ├─ skills.py          skill aliases + role suggestions from skills
     ├─ providers.py       concurrent fetch, 15-min cache, per-provider error isolation
     └─ matching.py        filtering + scoring
```

## Google sign-in (optional)
The "Continue with Google" button uses Google Identity Services. To enable it:
1. In [Google Cloud Console](https://console.cloud.google.com/apis/credentials), create an **OAuth client ID (Web application)** and add your frontend origin (e.g. `http://localhost:5173`) under *Authorized JavaScript origins*.
2. Frontend: set `VITE_GOOGLE_CLIENT_ID=<client-id>` (see `frontend/.env.example`), then rebuild.
3. Backend: set the same value as `GOOGLE_CLIENT_ID`. The browser sends the Google ID token to `POST /api/auth/google/`, which verifies it server-side (signature/audience/expiry) and returns the email/name; the local account is then created or matched in the browser. Without the env vars the button explains that Google sign-in is not configured.

## Deploy on Vercel (single project: frontend + API)
The repo is pre-configured for a one-click Vercel deployment — the Vite frontend is built as static output and Django runs as a serverless function under `/api/*` (stateless, no database needed).

1. Push this repo to GitHub and import it in [Vercel](https://vercel.com/new). Leave **Root Directory** as the repo root — `vercel.json` already sets the build/output commands (`frontend/`) and rewrites (`/api/*` → Django, everything else → the SPA).
2. In **Settings → Environment Variables**, set:
   - `DJANGO_SECRET_KEY` — any long random string (required).
   - `DJANGO_DEBUG` — `0`
   - `VITE_GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_ID` — the same Google OAuth Web client ID (see *Google sign-in* above; both optional if you don't use it).
   - Optional: `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` for India listings.
3. Deploy. Frontend and API share one domain, so no `VITE_API_URL` or CORS changes are needed (`*.vercel.app` hosts are allowed by default in settings).

Notes: the search endpoint fans out to ~8 providers in parallel and is cached per-instance for 15 minutes; on a free (Hobby) plan function duration can make first searches slower — the frontend degrades gracefully if a provider times out. For a long-lived backend instead, deploy `backend/` on Render/Railway (gunicorn) and set `VITE_API_URL` + `CORS_ALLOWED_ORIGINS` accordingly.

## Production notes
- Set `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`; run with `gunicorn config.wsgi`.
- Build the frontend with `VITE_API_URL=https://your-api/api npm run build`.
- Browser-side auth separates profiles on one browser; it is not server-grade security. Don't reuse an important password.

## Ideas to extend
- Reminders ("follow up after 7 days"), kanban drag-and-drop, calendar export (.ics)
- Cover-letter generator per job using the Claude API
- More sources: Hacker News "Who is hiring", Lever public board APIs for chosen companies
- Playwright end-to-end tests; Dockerfile + docker-compose
