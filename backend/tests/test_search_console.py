from datetime import date

import pytest

from backend.app.search_console import search_console_performance


@pytest.mark.asyncio
async def test_search_console_comparison_includes_pages_that_lost_all_clicks(monkeypatch):
    async def credentials(*args, **kwargs):
        return object()

    def query(_credentials, _site_url, start_date, _end_date, dimensions):
        if dimensions == ["date"]:
            return [{"keys": [start_date.isoformat()], "clicks": 3, "impressions": 30, "position": 4}]
        if dimensions == ["query"]:
            return [{"keys": ["garden design"], "clicks": 2, "impressions": 20, "position": 3}]
        if start_date == date(2020, 1, 7):
            return [{"keys": ["https://example.com/old-page"], "clicks": 5}]
        return []

    monkeypatch.setattr("backend.app.search_console._credentials", credentials)
    monkeypatch.setattr("backend.app.search_console._query_search_console", query)

    result = await search_console_performance(
        None,
        None,
        "https://example.com/",
        date(2020, 1, 9),
        date(2020, 1, 10),
    )

    assert result["clicks"] == 3
    assert result["queries"][0]["keys"] == ["garden design"]
    assert result["pagesLosingClicks"][0]["clickChange"] == -5
