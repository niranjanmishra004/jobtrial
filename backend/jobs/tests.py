import io
import json
import zipfile
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, override_settings

from . import matching, providers, resume_parser
from .security import normalize_profile_url, safe_http_url

RESUME = """RAHUL SHARMA
Kolkata, India | rahul.sharma@example.com | +91 98765 43210
github.com/rahul | linkedin.com/in/rahul

SUMMARY
DevOps engineer automating Linux infrastructure.

EXPERIENCE
DevOps Engineer, Acme Tech  Jan 2022 - Present
- Managed Kubernetes clusters on AWS using Terraform and Ansible
Junior System Administrator, Beta Corp  Jun 2020 - Dec 2021
- Maintained Linux servers, Nginx, Bash scripting

EDUCATION
B.Tech in Computer Science, XYZ University, 2016 - 2020

SKILLS
Python, Docker, Kubernetes, Terraform, AWS, Linux, Jenkins, Git, GitHub Actions
"""


def job(title, **kw):
    base = dict(id=f"t:{title}", source="t", title=title, company="Co " + title, location="Worldwide", url="http://x",
                posted_at=(datetime.now(timezone.utc) - timedelta(days=1)).isoformat(), salary_min=None, salary_max=None,
                currency="USD", tags=[], description="", remote=True)
    base.update(kw)
    return base


class ParserTests(SimpleTestCase):
    def setUp(self):
        self.r = resume_parser.parse_text(RESUME, today=date(2024, 1, 1))

    def test_contact(self):
        self.assertEqual(self.r["name"], "Rahul Sharma")
        self.assertEqual(self.r["email"], "rahul.sharma@example.com")
        self.assertIn("98765", self.r["phone"])

    def test_skills_precise(self):
        s = self.r["skills"]
        for want in ("Kubernetes", "Terraform", "AWS", "Python", "GitHub Actions", "Nginx"):
            self.assertIn(want, s)
        self.assertIn("Git", s)
        self.assertNotIn("Java", s)  # no substring false positives
        self.assertNotIn("JavaScript", s)

    def test_experience_years_merged_and_education_excluded(self):
        self.assertTrue(3.4 <= self.r["experience_years"] <= 3.6, self.r["experience_years"])
        self.assertEqual(len(self.r["experience"]), 2)

    def test_education_and_roles(self):
        self.assertIn("B.Tech", self.r["education"][0])
        self.assertIn("DevOps Engineer", self.r["suggested_roles"])

    def test_explicit_years_fallback(self):
        r = resume_parser.parse_text("Jane Doe\nI have 6 years of experience in Python and Django.\n")
        self.assertEqual(r["experience_years"], 6.0)

    def test_autofill_contract(self):
        self.assertEqual(set(self.r), {
            "name", "email", "phone", "links", "skills", "education",
            "experience", "experience_years", "summary", "suggested_roles",
        })

    def test_portfolio_link_and_name_from_email(self):
        r = resume_parser.parse_text(
            "niranjan.mishra@example.com\nhttps://niranjanmishra.dev\nI build Python and Docker tools.\n"
        )
        self.assertEqual(r["name"], "Niranjan Mishra")
        self.assertTrue(any("niranjanmishra.dev" in link for link in r["links"]))

    def test_name_fallback_ignores_action_lines_and_degree_tlds(self):
        r = resume_parser.parse_text(
            "rahul.sharma@example.com | rahulsharma.dev | B.Tech in Computer Science\n"
            "EXPERIENCE\nManaged Kubernetes on AWS\n"
        )
        self.assertEqual(r["name"], "Rahul Sharma")
        self.assertEqual(r["links"], ["https://rahulsharma.dev"])

    def test_design_resume_suggests_design_roles(self):
        r = resume_parser.parse_text(
            "Maya Fernandez\nmaya@example.com\n"
            "SUMMARY\nGraphic designer with 6 years building brand identities.\n"
            "SKILLS\nFigma, Adobe Photoshop, Adobe Illustrator, Visual Design\n"
        )
        self.assertEqual(r["suggested_roles"][0], "Graphic Designer")
        self.assertIn("Figma", r["skills"])

    def test_experience_without_date_ranges(self):
        r = resume_parser.parse_text(
            "Jane Doe\nEXPERIENCE\nBuilt Python services for Acme Corporation\nLed a team of five engineers\n"
        )
        self.assertGreaterEqual(len(r["experience"]), 2)


class MatchingTests(SimpleTestCase):
    profile = {"skills": ["Kubernetes", "Terraform", "Python"]}

    def test_ranks_relevant_first_and_drops_irrelevant(self):
        jobs = [job("Marketing Manager"),
                job("Senior DevOps Engineer", description="Kubernetes and Terraform on AWS"),
                job("Backend Engineer", description="Python APIs")]
        out = matching.rank(jobs, self.profile, {"role": "DevOps Engineer"})
        self.assertEqual(out[0]["title"], "Senior DevOps Engineer")
        self.assertNotIn("Marketing Manager", [j["title"] for j in out])
        self.assertEqual(set(out[0]["matched_skills"]), {"Kubernetes", "Terraform"})

    def test_php_framework_titles_and_exactness(self):
        jobs = [job("Senior Magento Developer", description="Build stores with PHP and MySQL"),
                job("Laravel Developer", description="REST APIs with Eloquent"),
                job("Remote Office Assistant", description="Helps with PHP website updates and bookkeeping")]
        out = matching.rank(jobs, self.profile, {"role": "PHP Developer"})
        titles = [j["title"] for j in out]
        self.assertIn("Laravel Developer", titles)
        self.assertIn("Senior Magento Developer", titles)
        self.assertNotIn("Remote Office Assistant", titles)

    def test_k8s_alias_matches(self):
        out = matching.rank([job("DevOps Engineer", description="we run k8s")], self.profile, {"role": "devops"})
        self.assertIn("Kubernetes", out[0]["matched_skills"])

    def test_experience_filter(self):
        jobs = [job("DevOps Engineer", description="Requires 8+ years"), job("DevOps Trainee", description="1-2 years")]
        out = matching.rank(jobs, self.profile, {"role": "devops", "min_exp": 0, "max_exp": 3})
        self.assertEqual([j["title"] for j in out], ["DevOps Trainee"])

    def test_salary_filter_keeps_unknown(self):
        jobs = [job("DevOps A", salary_max=40000), job("DevOps B", salary_max=120000), job("DevOps C")]
        out = matching.rank(jobs, {}, {"role": "devops", "min_salary": 80000, "currency": "USD"})
        self.assertEqual({j["title"] for j in out}, {"DevOps B", "DevOps C"})

    def test_region_restriction(self):
        jobs = [job("DevOps US", location="USA Only"), job("DevOps World", location="Worldwide")]
        out = matching.rank(jobs, {}, {"role": "devops", "location": "India"})
        self.assertEqual([j["title"] for j in out], ["DevOps World"])
        out = matching.rank(jobs, {}, {"role": "devops", "open_to_my_region": False})
        self.assertEqual(len(out), 2)

    def test_dedupes(self):
        out = matching.rank([job("DevOps X"), job("DevOps X")], {}, {"role": "devops"})
        self.assertEqual(len(out), 1)


class ProviderTests(SimpleTestCase):
    def test_salary_text(self):
        self.assertEqual(providers.parse_salary_text("$50k - $70k"), (50000, 70000, "USD"))
        self.assertEqual(providers.parse_salary_text(""), (None, None, None))

    def test_greenhouse_maps_exact_openings(self):
        payload = {"jobs": [{
            "id": 1, "title": "Senior DevOps Engineer",
            "absolute_url": "https://job-boards.greenhouse.io/gitlab/jobs/1",
            "updated_at": "2026-12-01T00:00:00Z", "location": {"name": "Remote"},
            "metadata": [{"type": "department", "value": "Engineering"}],
            "content": "<p>Kubernetes and Terraform</p>",
        }]}
        with patch.dict(providers.GREENHOUSE_BOARDS, {"gitlab": ("GitLab", True)}, clear=True), \
             patch("jobs.providers._http_get", return_value=json.dumps(payload)):
            jobs = providers.greenhouse("DevOps Engineer")
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["company"], "GitLab")
        self.assertTrue(jobs[0]["remote"])
        self.assertIn("Kubernetes", jobs[0]["description"])
        self.assertTrue(jobs[0]["url"].endswith("/jobs/1"))

    def test_ashby_maps_exact_openings(self):
        payload = {"jobs": [{
            "id": "abc", "title": " Backend Engineer ", "department": "Engineering", "team": "Platform",
            "location": "Remote (Worldwide)", "isListed": True, "isRemote": True,
            "jobUrl": "https://jobs.ashbyhq.com/ramp/abc", "publishedAt": "2026-12-01T00:00:00Z",
            "descriptionPlain": "Build backend services with Kubernetes and Terraform.",
        }]}
        with patch.dict(providers.ASHBY_BOARDS, {"ramp": "Ramp"}, clear=True), \
             patch("jobs.providers._http_get", return_value=json.dumps(payload)):
            jobs = providers.ashby("Backend Developer")
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["company"], "Ramp")
        self.assertEqual(jobs[0]["title"], "Backend Engineer")
        self.assertTrue(jobs[0]["remote"])
        self.assertTrue(jobs[0]["url"].endswith("/ramp/abc"))

    def test_himalayas_maps_remote_jobs(self):
        payload = {"jobs": [{
            "guid": "https://himalayas.app/jobs/1", "applicationLink": "https://himalayas.app/jobs/1",
            "title": "Remote SRE", "companyName": "Acme", "locationRestrictions": [],
            "pubDate": 1700000000, "categories": ["SRE"], "parentCategories": ["Engineering"],
            "description": "Kubernetes role", "minSalary": 100000, "maxSalary": 120000,
            "currency": "USD", "salaryPeriod": "annual",
        }]}
        with patch("jobs.providers._http_get", return_value=json.dumps(payload)):
            jobs = providers.himalayas("SRE")
        self.assertEqual(jobs[0]["title"], "Remote SRE")
        self.assertEqual(jobs[0]["salary_min"], 100000)
        self.assertTrue(jobs[0]["remote"])


class SecurityHelperTests(SimpleTestCase):
    def test_safe_http_url_rejects_dangerous_values(self):
        for bad in (
            "javascript:alert(1)",
            "JavaScript:alert(1)",
            " javascript:alert(1) ",
            "data:text/html,<script>alert(1)</script>",
            "file:///etc/passwd",
            "vbscript:msgbox(1)",
            "//example.com/path",  # protocol-relative needs an explicit scheme
            "https://user:pass@example.com/x",
            "http://127.0.0.1/admin",
            "http://[::1]/admin",
            "http://169.254.169.254/latest/meta-data/",
            "http://metadata.google.internal/",
            "https://example.com/\nSet-Cookie: x=1",
            "https://example.com:bad/",
            "https://" + "a" * 3000 + ".com/",
            "",
            None,
            123,
        ):
            self.assertEqual(safe_http_url(bad), "", repr(bad))

    def test_safe_http_url_keeps_normal_links(self):
        self.assertEqual(
            safe_http_url("https://example.com/jobs/1?q=x#top"),
            "https://example.com/jobs/1?q=x#top",
        )
        self.assertEqual(safe_http_url("http://example.com/"), "http://example.com/")

    def test_profile_url_normalisation(self):
        self.assertEqual(normalize_profile_url("github.com/me"), "https://github.com/me")
        self.assertEqual(normalize_profile_url("//example.com/x"), "https://example.com/x")
        self.assertEqual(normalize_profile_url("javascript:alert(1)"), "")
        self.assertEqual(normalize_profile_url("data:text/html,x"), "")

    def test_provider_job_fields_are_sanitized(self):
        j = providers._job(
            "test", "<img src=x>", "<b>DevOps</b>", "ACME",
            "Remote", "javascript:alert(1)", float("nan"),
            float("inf"), -5, "XXX", ["ok", "<script>x</script>"],
            "<script>alert(1)</script>Kubernetes", remote="yes",
        )
        self.assertEqual(j["url"], "")
        self.assertEqual(j["salary_min"], None)  # inf is rejected
        self.assertEqual(j["salary_max"], None)  # negative is rejected
        self.assertEqual(j["currency"], "USD")  # unknown currency rejected
        self.assertNotIn("<script>", j["description"])
        self.assertNotIn("<img", j["title"])
        self.assertTrue(j["remote"])

    def test_provider_http_get_requires_https(self):
        with self.assertRaises(ValueError):
            providers._http_get("http://api.example.com/jobs")


class ParserHardeningTests(SimpleTestCase):
    def test_rejects_zip_bomb_docx_before_decompressing(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", "<document/>")
            archive.writestr("word/media/big.bin", b"\0" * (21 * 1024 * 1024))
        with self.assertRaises(ValueError):
            resume_parser.extract_text("bomb.docx", buffer.getvalue())

    def test_rejects_invalid_magic_bytes(self):
        with self.assertRaises(ValueError):
            resume_parser.extract_text("fake.pdf", b"not a pdf")
        with self.assertRaises(ValueError):
            resume_parser.extract_text("fake.docx", b"not a docx")

    def test_text_output_is_capped(self):
        out = resume_parser.parse_text("Python Kubernetes " * 50000)
        contract = {
            "name", "email", "phone", "links", "skills", "education",
            "experience", "experience_years", "summary", "suggested_roles",
        }
        self.assertEqual(set(out), contract)
        self.assertLessEqual(len(out["summary"]), 400)
        self.assertLessEqual(len(out["skills"]), 60)


class ApiHardeningTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def post(self, path, body, content_type="application/json", **extra):
        data = body if isinstance(body, str) else json.dumps(body)
        return self.client.post(path, data=data, content_type=content_type, **extra)

    def test_search_rejects_non_object_json(self):
        r = self.post("/api/search/", "[]")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json(), {"error": "JSON body must be an object."})

    def test_search_rejects_wrong_field_types(self):
        r = self.post("/api/search/", {"prefs": {"role": 123}})
        self.assertEqual(r.status_code, 400)
        r = self.post("/api/search/", {"profile": {"skills": "Python"}})
        self.assertEqual(r.status_code, 400)

    def test_search_rejects_nan_and_infinity(self):
        for value in ("NaN", "Infinity", "-Infinity"):
            body = '{"profile": {"skills": ["Python"]}, "prefs": {"role": "devops", "min_exp": %s}}' % value
            r = self.post("/api/search/", body)
            self.assertEqual(r.status_code, 400, value)

    def test_search_requires_json_content_type(self):
        r = self.post("/api/search/", '{"prefs":{"role":"devops"}}', content_type="text/plain")
        self.assertEqual(r.status_code, 415)

    def test_search_rejects_oversized_body(self):
        r = self.post("/api/search/", '{"prefs":{"role":"' + "a" * 70000 + '"}}')
        self.assertEqual(r.status_code, 413)

    def test_search_rejects_invalid_json(self):
        r = self.post("/api/search/", "{not json")
        self.assertEqual(r.status_code, 400)

    def test_method_not_allowed_is_json_with_allow(self):
        r = self.client.get("/api/search/")
        self.assertEqual(r.status_code, 405)
        self.assertIn("POST", r["Allow"])
        self.assertEqual(r.json()["error"], "Method not allowed.")

    def test_cross_site_origin_is_blocked(self):
        r = self.post(
            "/api/search/", {}, HTTP_ORIGIN="https://evil.example",
            HTTP_SEC_FETCH_SITE="cross-site",
        )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "Origin not allowed.")

    def test_null_origin_is_blocked(self):
        r = self.post("/api/search/", {}, HTTP_ORIGIN="null")
        self.assertEqual(r.status_code, 403)

    def test_cross_site_fetch_metadata_is_blocked_without_origin(self):
        r = self.post("/api/search/", {}, HTTP_SEC_FETCH_SITE="cross-site")
        self.assertEqual(r.status_code, 403)

    def test_same_origin_request_is_allowed(self):
        r = self.post(
            "/api/search/", {}, HTTP_ORIGIN="http://testserver",
            HTTP_SEC_FETCH_SITE="same-origin",
        )
        # Origin passes; the empty payload is then rejected by validation.
        self.assertEqual(r.status_code, 400)

    @override_settings(RATE_LIMIT_ENABLED=True, RATE_LIMITS={"search": 1, "default": 1})
    def test_rate_limit_returns_json_429_with_retry_after(self):
        cache.clear()
        first = self.post("/api/search/", {})
        self.assertEqual(first.status_code, 400)
        second = self.post("/api/search/", {})
        self.assertEqual(second.status_code, 429)
        self.assertEqual(second.json()["error"], "Too many requests. Please slow down and try again shortly.")
        self.assertTrue(int(second["Retry-After"]) >= 1)
        self.assertEqual(second["X-RateLimit-Remaining"], "0")

    def test_rate_limit_buckets(self):
        from .middleware import RateLimitMiddleware

        self.assertEqual(RateLimitMiddleware._bucket("/api/search/"), "search")
        self.assertEqual(RateLimitMiddleware._bucket("/api/parse-resume/"), "parse-resume")
        self.assertEqual(RateLimitMiddleware._bucket("/api/auth/google/"), "auth-google")
        self.assertEqual(RateLimitMiddleware._bucket("/api/unknown/"), "unknown")
        self.assertEqual(RateLimitMiddleware._bucket("/"), "default")

    def test_api_security_headers(self):
        r = self.client.get("/api/health/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Cache-Control"], "no-store")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
        self.assertEqual(r["X-Frame-Options"], "DENY")
        self.assertEqual(r["Referrer-Policy"], "strict-origin-when-cross-origin")
        self.assertIn("frame-ancestors 'none'", r["Content-Security-Policy"])
        self.assertIn("camera=()", r["Permissions-Policy"])

    def test_csrf_failure_is_json_not_html(self):
        client = Client(enforce_csrf_checks=True)
        r = client.post("/api/health/")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json(), {"error": "Forbidden."})

    def test_parse_resume_requires_multipart(self):
        r = self.post("/api/parse-resume/", '{}')
        self.assertEqual(r.status_code, 415)

    def test_parse_resume_rejects_oversized_declared_body(self):
        r = self.client.post(
            "/api/parse-resume/",
            data=b"x" * (6 * 1024 * 1024),
            content_type="multipart/form-data; boundary=test",
        )
        self.assertEqual(r.status_code, 413)

    def test_parse_resume_handles_malformed_multipart(self):
        r = self.client.post(
            "/api/parse-resume/", data="x", content_type="multipart/form-data"
        )
        self.assertEqual(r.status_code, 400)

    def test_suggest_roles_rejects_wrong_types(self):
        r = self.post("/api/suggest-roles/", {"skills": {"a": 1}})
        self.assertEqual(r.status_code, 400)

    def test_fetch_all_does_not_leak_provider_exception_details(self):
        def boom(_query):
            raise RuntimeError("https://api.adzuna.com?app_key=SECRET")

        with patch.dict(providers.PROVIDERS, {"bad": boom}, clear=True):
            jobs, errors, disabled = providers.fetch_all("devops")
        self.assertEqual(jobs, [])
        self.assertEqual(errors, {"bad": "unavailable"})
        self.assertEqual(disabled, [])

    @override_settings(GOOGLE_CLIENT_ID="test-client-id")
    def test_google_auth_rejects_unverified_email(self):
        claims = {
            "email": "person@gmail.com",
            "email_verified": False,
            "iss": "accounts.google.com",
        }
        with patch("google.oauth2.id_token.verify_oauth2_token", return_value=claims), \
             patch("google.auth.transport.requests.Request"):
            r = self.post("/api/auth/google/", {"credential": "tok"})
        self.assertEqual(r.status_code, 401)

    @override_settings(GOOGLE_CLIENT_ID="test-client-id")
    def test_google_auth_rejects_wrong_issuer(self):
        claims = {
            "email": "person@gmail.com",
            "email_verified": True,
            "iss": "https://evil.example",
        }
        with patch("google.oauth2.id_token.verify_oauth2_token", return_value=claims), \
             patch("google.auth.transport.requests.Request"):
            r = self.post("/api/auth/google/", {"credential": "tok"})
        self.assertEqual(r.status_code, 401)


class ApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_parse_resume_txt(self):
        f = SimpleUploadedFile("cv.txt", RESUME.encode())
        r = self.client.post("/api/parse-resume/", {"file": f})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("Kubernetes", body["skills"])
        self.assertIn("name", body)  # backend autofills the profile fields
        self.assertIn("experience_years", body)

    def test_parse_resume_rejects_bad_type(self):
        r = self.client.post("/api/parse-resume/", {"file": SimpleUploadedFile("a.exe", b"x" * 100)})
        self.assertEqual(r.status_code, 415)

    def test_suggest_roles_from_skills(self):
        r = self.client.post("/api/suggest-roles/", data=json.dumps(
            {"skills": ["Docker", "Kubernetes", "Terraform", "React"]}), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("DevOps Engineer", r.json()["roles"])

    def test_suggest_roles_for_designer(self):
        r = self.client.post("/api/suggest-roles/", data=json.dumps(
            {"skills": ["Figma", "Adobe Photoshop", "Brand Identity"]}), content_type="application/json")
        self.assertEqual(r.json()["roles"][0], "Graphic Designer")

    def test_suggest_roles_for_php_developer(self):
        skills = ["PHP", "Laravel", "MySQL", "PostgreSQL", "Redis", "REST API",
                  "Elasticsearch", "Nginx", "Docker", "GitHub Actions", "CI/CD", "Git"]
        r = self.client.post("/api/suggest-roles/", data=json.dumps(
            {"skills": skills, "text": "Backend-focused PHP developer. Senior PHP Developer at Acme."}),
            content_type="application/json")
        self.assertEqual(r.json()["roles"][0], "PHP Developer")

    def test_suggest_roles_requires_skills(self):
        r = self.client.post("/api/suggest-roles/", data="{}", content_type="application/json")
        self.assertEqual(r.status_code, 400)

    @override_settings(GOOGLE_CLIENT_ID="")
    def test_google_auth_not_configured(self):
        r = self.client.post("/api/auth/google/", data=json.dumps({"credential": "x"}), content_type="application/json")
        self.assertEqual(r.status_code, 503)

    @override_settings(GOOGLE_CLIENT_ID="test-client-id")
    def test_google_auth_returns_verified_profile(self):
        claims = {"email": "Person@Gmail.com", "name": "Test Person", "email_verified": True}
        with patch("jobs.views._verify_google_token", return_value=claims):
            r = self.client.post("/api/auth/google/", data=json.dumps({"credential": "tok"}), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"email": "person@gmail.com", "name": "Test Person"})

    @override_settings(GOOGLE_CLIENT_ID="test-client-id")
    def test_google_auth_rejects_non_professional_domain(self):
        claims = {"email": "person@example.com", "name": "Test Person", "email_verified": True}
        with patch("jobs.views._verify_google_token", return_value=claims):
            r = self.client.post("/api/auth/google/", data=json.dumps({"credential": "tok"}), content_type="application/json")
        self.assertEqual(r.status_code, 403)

    @override_settings(GOOGLE_CLIENT_ID="test-client-id")
    def test_google_auth_rejects_bad_token(self):
        with patch("jobs.views._verify_google_token", side_effect=ValueError("bad")):
            r = self.client.post("/api/auth/google/", data=json.dumps({"credential": "tok"}), content_type="application/json")
        self.assertEqual(r.status_code, 401)

    def test_search_requires_input(self):
        r = self.client.post("/api/search/", data="{}", content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_search_survives_provider_failure(self):
        fake = ([job("DevOps Engineer", description="Kubernetes")], {"remotive": "timeout"}, ["adzuna"])
        with patch("jobs.providers.fetch_all", return_value=fake):
            r = self.client.post("/api/search/", data=json.dumps(
                {"profile": {"skills": ["Kubernetes"]}, "prefs": {"role": "devops"}}), content_type="application/json")
        body = r.json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(body["meta"]["errors"], {"remotive": "timeout"})
        self.assertEqual(body["jobs"][0]["title"], "DevOps Engineer")
