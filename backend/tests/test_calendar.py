from datetime import date

import pytest

from backend.app.main import create_content_calendar
from backend.app.schemas import ContentCalendarRequest


@pytest.mark.asyncio
async def test_calendar_uses_only_submitted_topics_and_does_not_require_mongodb(monkeypatch):
    class UnavailableDatabase:
        ready = False

    monkeypatch.setattr("backend.app.main.database", UnavailableDatabase())
    request = ContentCalendarRequest(
        topics=["Garden design", "Native plants"],
        first_publish_date=date(2026, 1, 1),
        interval_days=14,
    )

    result = await create_content_calendar(request)

    assert [item["topic"] for item in result["calendar"]] == ["Garden design", "Native plants"]
    assert [item["publishDate"] for item in result["calendar"]] == ["2026-01-01", "2026-01-15"]
    assert result["persistence"] == "disabled"
