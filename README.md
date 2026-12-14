# SEO Analyzer AI

The project includes a static dashboard and a FastAPI backend. Serve the dashboard through FastAPI so its requests use the same origin; opening `index.html` directly does not provide API functionality.

## Setup and run locally (Windows PowerShell)

The backend interpreter selected in VS Code for this workspace is
`C:\Python314\python.exe`. Create a project-local virtual environment with that
interpreter so installs and server commands use the same Python:

```powershell
C:\Python314\python.exe -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (-not (Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

The server command stays in the foreground. Open `http://127.0.0.1:8000`.
In a second PowerShell window, verify health and dependency imports with:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
.\.venv\Scripts\python.exe -c "import bs4, fastapi, playwright, pymongo, requests, uvicorn, pytest; print('Required imports OK')"
```

`backend\requirements.txt` includes the API dependencies and the explicitly
requested `beautifulsoup4`, `requests`, `fastapi`, `uvicorn`, `playwright`,
`pytest`, and `pymongo` packages. To install Playwright's Chromium browser for
browser-based tests, run:

```powershell
.\.venv\Scripts\python.exe -m playwright install chromium
```

To run the backend test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

To exercise the analysis API against a real public website while the server is
running:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/analyze -ContentType "application/json" -Body (@{ url = "https://example.com/" } | ConvertTo-Json)
```

This performs a live HTTP crawl and returns an error if the site cannot be
reached; it does not substitute sample analysis data.

The Technical SEO page submits audits to `POST /api/technical-audit` with
`{"url":"https://your-site.example"}`. The endpoint returns the live crawl's
rule-based score and check findings; a root-page timeout or inaccessible site
returns an HTTP error rather than a fabricated audit.

The Overview page uses the same crawl through `POST /api/analyze` to show the
overall score, category calculations, and individual audit findings. Technical,
content, and on-page categories use weighted measured checks; the overall score
is the arithmetic mean of categories that have measured values. Warning checks
and unavailable PageSpeed metrics are excluded, not treated as passing or as
zero. Google PageSpeed Insights is requested separately for mobile and desktop;
the mobile result supplies Mobile Performance and the desktop result supplies
Website Speed. The refresh button reruns the most recently analyzed URL.

When MongoDB is connected, each analysis saves its date, URL, scores, checks,
and crawl summary. The Overview retrieves up to ten matching records from
`GET /api/analysis-history?url=https%3A%2F%2Fyour-site.example%2F`. Without
MongoDB, the live analysis still works, while history is explicitly unavailable.

## Tests

After installing dependencies, run the focused backend tests from the project root:

```powershell
pytest backend\tests
```

## Configuration

Edit `backend/.env` as needed. Keep credentials private; do not commit `.env`.

- `MONGODB_URI` and `MONGODB_DATABASE`: MongoDB connection and database. Website crawls work without MongoDB, but analysis history, issue resolution, saved calendars, monthly reports, and Search Console authorization need it.
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `SESSION_SECRET`, and `TOKEN_ENCRYPTION_KEY`: Google Search Console OAuth. For local setup, register `http://127.0.0.1:8000/api/search-console/callback` as the redirect URI in the Google OAuth client. Generate a Fernet key for `TOKEN_ENCRYPTION_KEY`; authorized tokens are encrypted before being saved.
- `PAGESPEED_API_KEY`: optional Google PageSpeed Insights key. Until configured, mobile performance and website speed scores remain unavailable.
- `MAX_CRAWL_PAGES` and `CRAWL_TIMEOUT_SECONDS`: optional crawl controls. The crawler stays within its configured page and request-time limits and obeys the site's `robots.txt`.
- `FRONTEND_ORIGIN`: optional public dashboard origin for OAuth callback redirects when not using the local same-origin setup.

## What is implemented

- **SEO scoring and technical audit:** live page crawling, HTML checks, internal-link status checks, sitemap/robots checks, and transparent rule-based component scores. Speed and mobile performance are measured only when PageSpeed Insights returns data.
- **Search performance:** Google Search Console OAuth and API queries for clicks, impressions, query positions, page comparisons, and complete-calendar-month reports. No traffic or ranking data is fabricated.
- **Content gaps and topic ideas:** topics are extracted from crawled titles/headings and compared with user-submitted competitor URLs. They are observations/suggestions, not search-volume or ranking metrics.
- **Recommendations:** severity and next steps are derived from failed audit rules. Effort is labeled as an estimate; resolved-state tracking requires MongoDB.
- **Local SEO:** detected LocalBusiness/Organization JSON-LD is checked for name, address, and telephone fields and can be compared with details entered by the user. External business-directory consistency is not connected.
- **Content calendar:** schedules only user-entered topics and saves them when MongoDB is configured.

## Not included / external setup

There is no LLM provider configured; recommendations and topic extraction are deterministic, rule-based functionality rather than generated AI advice. Backlink metrics and third-party directory listings require separate data providers and therefore remain unavailable. Search Console metrics remain unavailable until Google OAuth is configured and the user authorizes a verified property.
