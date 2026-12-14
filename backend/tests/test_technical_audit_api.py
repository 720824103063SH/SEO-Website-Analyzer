import httpx
import pytest

from backend.app import main
from backend.app.seo import analyze_html, analyze_local_seo


@pytest.mark.asyncio
async def test_frontend_home_static_assets_docs_and_health_routes():
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        home = await client.get("/")
        stylesheet = await client.get("/styles.css")
        script = await client.get("/script.js")
        docs = await client.get("/docs")
        health = await client.get("/api/health")

    assert home.status_code == 200
    assert "SEO Website Analyzer" in home.text
    assert stylesheet.status_code == 200
    assert "text/css" in stylesheet.headers["content-type"]
    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]
    assert docs.status_code == 200
    assert "swagger-ui" in docs.text
    assert health.status_code == 200
    assert health.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_technical_audit_endpoint_returns_live_rule_based_findings(monkeypatch):
    async def fake_analyze(self, request_data):
        assert str(request_data.url) == "https://audit.example/"
        return {
            "url": "https://audit.example/",
            "technicalAudit": {
                "score": 75,
                "checks": [
                    {
                        "code": "title_present",
                        "name": "Title tag",
                        "passed": True,
                        "detail": "A non-empty HTML title is present.",
                    },
                    {
                        "code": "broken_internal_links",
                        "name": "Broken internal links",
                        "passed": True,
                        "detail": "Found 0 internal links returning HTTP 404.",
                    },
                ],
            },
            "recommendations": [],
            "brokenLinks": {"links": []},
            "crawl": {"pagesAnalyzed": 1},
        }

    monkeypatch.setattr(main.WebsiteCrawler, "analyze", fake_analyze)
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/technical-audit",
            json={"url": "https://audit.example/"},
        )

    assert response.status_code == 200
    audit = response.json()["audit"]
    assert audit["score"] == 100
    assert audit["checks"][0]["status"] == "Passed"
    assert audit["checks"][0]["recommendedCorrection"] == "No correction needed."
    assert audit["checks"][1]["status"] == "Passed"


@pytest.mark.asyncio
async def test_technical_audit_endpoint_rejects_invalid_url():
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/technical-audit",
            json={"url": "ftp://audit.example/"},
        )

    assert response.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "business_details",
    [
        {},
        {"business_location": "Example City"},
    ],
)
async def test_analyze_endpoint_handles_optional_local_business_details(monkeypatch, business_details):
    async def fake_analyze(self, request_data):
        page = analyze_html("https://audit.example/", "<html><body></body></html>")
        local_seo = analyze_local_seo(
            [page],
            {
                "business_name": request_data.business_name,
                "business_address": request_data.business_address,
                "business_phone": request_data.business_phone,
                "business_location": request_data.business_location,
            },
        )
        return {
            "url": "https://audit.example/",
            "scores": {"overall": None},
            "checks": [],
            "localSeo": local_seo,
        }

    monkeypatch.setattr(main.WebsiteCrawler, "analyze", fake_analyze)
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/analyze",
            json={"url": "https://audit.example/", **business_details},
        )

    assert response.status_code == 200
    local_seo = response.json()["results"]["localSeo"]
    if "business_location" in business_details:
        assert any("Example City" in item["suggestion"] for item in local_seo["suggestions"])
        assert "business_location" not in local_seo["provided_detail_comparison"]
    else:
        assert local_seo["provided_detail_comparison"] == {}
        assert local_seo["suggestions"] == []
