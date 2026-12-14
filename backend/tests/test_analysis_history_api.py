from datetime import UTC, datetime

import httpx
import pytest

from backend.app import main


@pytest.mark.asyncio
async def test_analyze_saves_scores_and_checks_when_mongodb_is_configured(monkeypatch):
    class Collection:
        def __init__(self):
            self.inserted = None

        async def insert_one(self, document):
            self.inserted = document

    class FakeDatabase:
        ready = True

        def __init__(self):
            self.analyses = Collection()
            self.issues = None

    fake_database = FakeDatabase()
    result = {
        "url": "https://site.example/",
        "scores": {"overall": 80, "breakdown": {"overall": {"score": 80}}},
        "checks": [{"code": "title_present", "passed": True, "detail": "Present."}],
        "crawl": {"pagesAnalyzed": 1},
        "recommendations": [],
    }

    async def fake_analyze(self, request_data):
        return result

    monkeypatch.setattr(main, "database", fake_database)
    monkeypatch.setattr(main.WebsiteCrawler, "analyze", fake_analyze)
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/analyze", json={"url": "https://site.example/"})

    assert response.status_code == 200
    assert fake_database.analyses.inserted["scores"] == result["scores"]
    assert fake_database.analyses.inserted["checks"] == result["checks"]
    assert fake_database.analyses.inserted["url"] == result["url"]
    assert isinstance(fake_database.analyses.inserted["created_at"], datetime)


@pytest.mark.asyncio
async def test_analysis_history_returns_saved_scores_and_checks(monkeypatch):
    record = {
        "url": "https://site.example/",
        "created_at": datetime(2026, 1, 15, tzinfo=UTC),
        "scores": {"overall": 80, "breakdown": {"overall": {"score": 80}}},
        "checks": [{"code": "title_present", "passed": True, "detail": "Present."}],
        "crawl": {"pagesAnalyzed": 1},
    }

    class Cursor:
        def sort(self, key, direction):
            assert key == "created_at"
            assert direction == -1
            return self

        def limit(self, value):
            assert value == 10
            return self

        async def to_list(self, length):
            assert length == 10
            return [record]

    class Analyses:
        def find(self, query, projection):
            assert query == {"url": "https://site.example/"}
            assert projection["_id"] == 0
            return Cursor()

    class FakeDatabase:
        ready = True
        database = type("DatabaseHandle", (), {"analyses": Analyses()})()

    monkeypatch.setattr(main, "database", FakeDatabase())
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/api/analysis-history",
            params={"url": "https://site.example/"},
        )

    assert response.status_code == 200
    history = response.json()["history"]
    assert history[0]["scores"] == record["scores"]
    assert history[0]["checks"] == record["checks"]
    assert history[0]["createdAt"] == "2026-01-15T00:00:00+00:00"


@pytest.mark.asyncio
async def test_analysis_history_reports_unavailable_without_mongodb(monkeypatch):
    class FakeDatabase:
        ready = False

    monkeypatch.setattr(main, "database", FakeDatabase())
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/api/analysis-history",
            params={"url": "https://site.example/"},
        )

    assert response.status_code == 503
    assert "MongoDB is required" in response.json()["detail"]
