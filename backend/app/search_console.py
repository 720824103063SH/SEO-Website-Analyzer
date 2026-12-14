import asyncio
import json
from datetime import date, timedelta

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

from .config import Settings
from .database import Database

SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]
INTEGRATION_ID = "google_search_console"


def _require_oauth_settings(settings: Settings) -> None:
    missing = [
        name
        for name, value in (
            ("GOOGLE_CLIENT_ID", settings.google_client_id),
            ("GOOGLE_CLIENT_SECRET", settings.google_client_secret),
            ("GOOGLE_REDIRECT_URI", settings.google_redirect_uri),
            ("SESSION_SECRET", settings.session_secret),
            ("TOKEN_ENCRYPTION_KEY", settings.token_encryption_key),
        )
        if not value
    ]
    if missing:
        raise HTTPException(status_code=503, detail=f"Google Search Console is not configured. Missing: {', '.join(missing)}.")


def _flow(settings: Settings, state: str | None = None) -> Flow:
    _require_oauth_settings(settings)
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.google_redirect_uri],
        },
    }
    return Flow.from_client_config(client_config, scopes=SCOPES, state=state, redirect_uri=settings.google_redirect_uri)


def _fernet(settings: Settings) -> Fernet:
    _require_oauth_settings(settings)
    try:
        return Fernet(settings.token_encryption_key.encode())
    except (ValueError, AttributeError) as error:
        raise HTTPException(status_code=503, detail="TOKEN_ENCRYPTION_KEY must be a valid Fernet key.") from error


def _store_credentials(settings: Settings, credentials: Credentials) -> str:
    return _fernet(settings).encrypt(credentials.to_json().encode()).decode()


def _load_credentials(settings: Settings, encrypted: str) -> Credentials:
    try:
        serialized = _fernet(settings).decrypt(encrypted.encode()).decode()
        return Credentials.from_authorized_user_info(json.loads(serialized), SCOPES)
    except (InvalidToken, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=500, detail="Stored Search Console authorization could not be decrypted.") from error


async def connect_search_console(request: Request, settings: Settings, database: Database) -> str:
    _require_oauth_settings(settings)
    if not database.ready:
        raise HTTPException(status_code=503, detail="MongoDB is required to store Search Console authorization. Configure MONGODB_URI and MONGODB_DATABASE.")
    flow = _flow(settings)
    authorization_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    request.session["gsc_oauth_state"] = state
    return authorization_url


async def finish_search_console_auth(request: Request, settings: Settings, database: Database) -> None:
    _require_oauth_settings(settings)
    if not database.ready:
        raise HTTPException(status_code=503, detail="MongoDB is required to store Search Console authorization.")
    expected_state = request.session.pop("gsc_oauth_state", None)
    returned_state = request.query_params.get("state")
    if not expected_state or not returned_state or expected_state != returned_state:
        raise HTTPException(status_code=400, detail="Search Console authorization state did not match. Start the connection flow again.")
    flow = _flow(settings, state=expected_state)
    try:
        await asyncio.to_thread(flow.fetch_token, authorization_response=str(request.url))
    except Exception as error:
        raise HTTPException(status_code=502, detail="Google authorization could not be completed.") from error
    encrypted = _store_credentials(settings, flow.credentials)
    await database.database.integrations.update_one(
        {"_id": INTEGRATION_ID},
        {"$set": {"credentials": encrypted, "connected_at": date.today().isoformat()}},
        upsert=True,
    )


async def connection_status(settings: Settings, database: Database) -> dict:
    configured = all((settings.google_client_id, settings.google_client_secret, settings.google_redirect_uri, settings.session_secret, settings.token_encryption_key))
    connected = False
    if database.ready:
        connected = await database.database.integrations.find_one({"_id": INTEGRATION_ID}, {"_id": 1}) is not None
    return {
        "configured": configured,
        "connected": connected,
        "detail": "Connected" if connected else ("Google OAuth configuration is incomplete." if not configured else "Search Console is not connected."),
    }


async def _credentials(settings: Settings, database: Database) -> Credentials:
    if not database.ready:
        raise HTTPException(status_code=503, detail="MongoDB is not configured.")
    record = await database.database.integrations.find_one({"_id": INTEGRATION_ID})
    if not record:
        raise HTTPException(status_code=401, detail="Connect Google Search Console before requesting performance data.")
    credentials = _load_credentials(settings, record["credentials"])
    if credentials.expired and credentials.refresh_token:
        try:
            await asyncio.to_thread(credentials.refresh, GoogleAuthRequest())
        except Exception as error:
            raise HTTPException(status_code=502, detail="Search Console authorization expired and could not be refreshed.") from error
        await database.database.integrations.update_one(
            {"_id": INTEGRATION_ID},
            {"$set": {"credentials": _store_credentials(settings, credentials)}},
        )
    return credentials


def _query_search_console(credentials: Credentials, site_url: str, start_date: date, end_date: date, dimensions: list[str]) -> list[dict]:
    service = build("searchconsole", "v1", credentials=credentials, cache_discovery=False)
    result = service.searchanalytics().query(
        siteUrl=site_url,
        body={
            "startDate": start_date.isoformat(),
            "endDate": end_date.isoformat(),
            "dimensions": dimensions,
            "rowLimit": 25000,
        },
    ).execute()
    return result.get("rows", [])


async def search_console_performance(
    settings: Settings,
    database: Database,
    site_url: str,
    start_date: date,
    end_date: date,
) -> dict:
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="End date must be on or after start date.")
    if end_date >= date.today():
        raise HTTPException(status_code=422, detail="Search Console data is delayed; choose an end date before today.")
    credentials = await _credentials(settings, database)
    period = (end_date - start_date).days + 1
    previous_end = start_date - timedelta(days=1)
    previous_start = previous_end - timedelta(days=period - 1)

    def query_all() -> tuple[list[dict], list[dict], list[dict]]:
        return (
            _query_search_console(credentials, site_url, start_date, end_date, ["date"]),
            _query_search_console(credentials, site_url, start_date, end_date, ["query"]),
            _query_search_console(credentials, site_url, start_date, end_date, ["page"]),
        )

    try:
        current_dates, queries, pages = await asyncio.to_thread(query_all)
        previous_pages = await asyncio.to_thread(
            _query_search_console, credentials, site_url, previous_start, previous_end, ["page"]
        )
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"Search Console query failed: {error}") from error

    previous_clicks = {row["keys"][0]: row.get("clicks", 0) for row in previous_pages if row.get("keys")}
    current_clicks = {row["keys"][0]: row.get("clicks", 0) for row in pages if row.get("keys")}
    losing_pages = []
    for page, before in previous_clicks.items():
        current = current_clicks.get(page, 0)
        if current < before:
            losing_pages.append({
                "page": page,
                "currentClicks": current,
                "previousClicks": before,
                "clickChange": current - before,
                "source": "Google Search Console",
            })

    click_total = sum(row.get("clicks", 0) for row in current_dates)
    impression_total = sum(row.get("impressions", 0) for row in current_dates)
    return {
        "source": "Google Search Console",
        "siteUrl": site_url,
        "startDate": start_date.isoformat(),
        "endDate": end_date.isoformat(),
        "clicks": click_total,
        "impressions": impression_total,
        "ctr": click_total / impression_total if impression_total else None,
        "averagePosition": (
            sum(row.get("position", 0) * row.get("impressions", 0) for row in current_dates) / impression_total
            if impression_total else None
        ),
        "daily": current_dates,
        "queries": queries,
        "pages": pages,
        "pagesLosingClicks": losing_pages,
        "comparison": {"startDate": previous_start.isoformat(), "endDate": previous_end.isoformat(), "source": "Google Search Console"},
    }
