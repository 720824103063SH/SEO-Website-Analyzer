import logging
import calendar
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .config import get_settings
from .crawler import AnalysisError, WebsiteCrawler
from .database import database
from .schemas import (
    AnalyzeRequest,
    ContentCalendarRequest,
    PerformanceRequest,
    ResolveIssueRequest,
    TechnicalAuditRequest,
)
from .seo import build_technical_audit_response
from .search_console import (
    connect_search_console,
    connection_status,
    finish_search_console_auth,
    search_console_performance,
)
from .security import UnsafeTargetError

settings = get_settings()
logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[2]


@asynccontextmanager
async def lifespan(_: FastAPI):
    await database.connect(settings)
    yield
    await database.close()


app = FastAPI(title="SEO Analyzer AI API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin] if settings.frontend_origin else [],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "Accept"],
)
if settings.session_secret:
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        same_site="lax",
        https_only=settings.google_redirect_uri.startswith("https://") if settings.google_redirect_uri else False,
    )


@app.get("/", include_in_schema=False)
async def frontend_home() -> FileResponse:
    return FileResponse(PROJECT_ROOT / "index.html")


@app.get("/api/health")
async def health() -> dict:
    return {
        "status": "ok",
        "database": "connected" if database.ready else "not configured",
    }


@app.post("/api/analyze")
async def analyze(request_data: AnalyzeRequest) -> dict:
    try:
        result = await WebsiteCrawler(settings).analyze(request_data)
    except UnsafeTargetError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except AnalysisError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except Exception as error:
        logger.exception("Unexpected website analysis failure")
        raise HTTPException(status_code=502, detail="Website analysis failed.") from error

    if database.ready:
        now = datetime.now(UTC)
        for recommendation in result["recommendations"]:
            key = recommendation["issue_id"]
            previous = await database.database.issues.find_one(
                {"url": result["url"], "issue_id": key},
                {"resolved": 1, "resolved_at": 1},
            )
            recommendation["resolved"] = bool(previous and previous.get("resolved"))
            await database.database.issues.update_one(
                {"url": result["url"], "issue_id": key},
                {
                    "$set": {**recommendation, "url": result["url"], "updated_at": now},
                    "$setOnInsert": {"created_at": now},
                },
                upsert=True,
            )
        await database.database.analyses.insert_one({
            "url": result["url"],
            "created_at": now,
            "scores": result["scores"],
            "checks": result["checks"],
            "crawl": result["crawl"],
            "check_count": len(result["checks"]),
        })
    return {"results": result, "persistence": "MongoDB" if database.ready else "disabled"}


@app.get("/api/analysis-history")
async def analysis_history(url: str, limit: int = Query(default=10, ge=1, le=50)) -> dict:
    if not database.ready:
        raise HTTPException(status_code=503, detail="MongoDB is required to retrieve saved analysis history.")
    records = await (
        database.database.analyses.find(
            {"url": url},
            {"_id": 0, "url": 1, "created_at": 1, "scores": 1, "checks": 1, "crawl": 1},
        )
        .sort("created_at", -1)
        .limit(limit)
        .to_list(length=limit)
    )
    history = []
    for record in records:
        created_at = record.get("created_at")
        history.append({
            "url": record["url"],
            "createdAt": created_at.isoformat() if hasattr(created_at, "isoformat") else str(created_at),
            "scores": record.get("scores"),
            "checks": record.get("checks", []),
            "crawl": record.get("crawl"),
        })
    return {"available": True, "history": history}


@app.post("/api/technical-audit")
async def technical_audit(request_data: TechnicalAuditRequest) -> dict:
    try:
        result = await WebsiteCrawler(settings).analyze(AnalyzeRequest(url=request_data.url))
    except UnsafeTargetError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except AnalysisError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except Exception as error:
        logger.exception("Unexpected technical SEO audit failure")
        raise HTTPException(status_code=502, detail="Technical SEO audit failed.") from error
    return {"audit": build_technical_audit_response(result)}


@app.get("/api/issues")
async def list_issues(url: str) -> dict:
    if not database.ready:
        raise HTTPException(status_code=503, detail="MongoDB is required for issue tracking.")
    documents = await database.database.issues.find({"url": url}).to_list(length=500)
    for item in documents:
        item.pop("_id", None)
    return {"issues": documents}


@app.patch("/api/issues/{issue_id}")
async def set_issue_resolution(issue_id: str, url: str, request_data: ResolveIssueRequest) -> dict:
    if not database.ready:
        raise HTTPException(status_code=503, detail="MongoDB is required to track issue resolution.")
    now = datetime.now(UTC)
    result = await database.database.issues.update_one(
        {"url": url, "issue_id": issue_id},
        {"$set": {"resolved": request_data.resolved, "resolved_at": now if request_data.resolved else None, "updated_at": now}},
    )
    if not result.matched_count:
        raise HTTPException(status_code=404, detail="Issue was not found for this website.")
    return {"issueId": issue_id, "resolved": request_data.resolved}


@app.post("/api/content-calendar")
async def create_content_calendar(request_data: ContentCalendarRequest) -> dict:
    first_date = request_data.first_publish_date
    calendar = [
        {"topic": topic.strip(), "publishDate": (first_date + timedelta(days=index * request_data.interval_days)).isoformat(), "source": "User-provided topic"}
        for index, topic in enumerate(request_data.topics)
        if topic.strip()
    ]
    if not calendar:
        raise HTTPException(status_code=422, detail="Provide at least one non-empty topic.")
    if database.ready:
        await database.database.content_calendars.insert_one({
            "created_at": datetime.now(UTC),
            "calendar": calendar,
        })
    return {"calendar": calendar, "persistence": "MongoDB" if database.ready else "disabled"}


@app.get("/api/search-console/status")
async def search_console_status() -> dict:
    return await connection_status(settings, database)


@app.get("/api/search-console/connect")
async def search_console_connect(request: Request):
    if not settings.session_secret:
        raise HTTPException(status_code=503, detail="Set SESSION_SECRET before starting Google authorization.")
    authorization_url = await connect_search_console(request, settings, database)
    return RedirectResponse(authorization_url, status_code=302)


@app.get("/api/search-console/callback")
async def search_console_callback(request: Request):
    await finish_search_console_auth(request, settings, database)
    frontend = settings.frontend_origin or "/"
    return RedirectResponse(f"{frontend}?search-console=connected#performance")


@app.post("/api/search-console/performance")
async def search_console_data(request_data: PerformanceRequest) -> dict:
    status = await connection_status(settings, database)
    if not status["connected"]:
        raise HTTPException(status_code=503, detail="Connect Google Search Console before requesting performance data.")
    result = await search_console_performance(
        settings,
        database,
        request_data.site_url,
        request_data.start_date,
        request_data.end_date,
    )
    first_of_month = request_data.start_date.replace(day=1)
    last_of_month = request_data.end_date.replace(day=calendar.monthrange(request_data.end_date.year, request_data.end_date.month)[1])
    same_month = (request_data.start_date.year, request_data.start_date.month) == (
        request_data.end_date.year,
        request_data.end_date.month,
    )
    complete_month = same_month and first_of_month == request_data.start_date and last_of_month == request_data.end_date
    monthly_report = {
        "available": complete_month,
        "period": f"{request_data.start_date.isoformat()} through {request_data.end_date.isoformat()}",
        "source": "Google Search Console",
        "summary": {
            "clicks": result["clicks"],
            "impressions": result["impressions"],
            "ctr": result["ctr"],
            "averagePosition": result["averagePosition"],
        } if complete_month else None,
    }
    if complete_month:
        await database.database.monthly_reports.update_one(
            {"site_url": request_data.site_url, "month": request_data.start_date.strftime("%Y-%m")},
            {"$set": {"report": monthly_report, "created_at": datetime.now(UTC)}},
            upsert=True,
        )
    return {
        "performance": result,
        "monthlyReport": monthly_report,
    }


class FrontendStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope: dict):
        if path not in {"", "index.html", "styles.css", "script.js"}:
            raise HTTPException(status_code=404, detail="Not found.")
        return await super().get_response(path, scope)


app.mount("/", FrontendStaticFiles(directory=PROJECT_ROOT, html=True), name="frontend")
