import httpx
import pytest
from urllib.parse import parse_qs, urlsplit

from backend.app.config import Settings
from backend.app.crawler import WebsiteCrawler


@pytest.mark.asyncio
async def test_broken_link_check_reports_http_404(monkeypatch):
    async def allow_public_target(url):
        return url

    monkeypatch.setattr("backend.app.crawler.require_public_target", allow_public_target)

    async def handler(request):
        return httpx.Response(404, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        crawler = WebsiteCrawler(Settings(), client)
        result = await crawler._check_link(client, "https://example.com/missing")

    assert result == {"url": "https://example.com/missing", "status": 404}


@pytest.mark.asyncio
async def test_pagespeed_uses_separate_mobile_and_desktop_measurements():
    strategies = set()

    async def handler(request):
        strategy = parse_qs(urlsplit(str(request.url)).query)["strategy"][0]
        strategies.add(strategy)
        score = 0.53 if strategy == "mobile" else 0.72
        return httpx.Response(
            200,
            request=request,
            json={
                "lighthouseResult": {
                    "categories": {"performance": {"score": score}},
                    "audits": {"metrics": {"details": {"items": [{"strategy": strategy}]}}},
                },
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        crawler = WebsiteCrawler(Settings(pagespeed_api_key="test-key"), client)
        result = await crawler._pagespeed(client, "https://example.com/")

    assert strategies == {"mobile", "desktop"}
    assert result["mobile_score"] == 53
    assert result["score"] == 72
    assert "mobile Lighthouse" in result["mobile_detail"]
    assert "desktop Lighthouse" in result["desktop_detail"]
    assert result["mobile_lab_data"]["strategy"] == "mobile"
    assert result["desktop_lab_data"]["strategy"] == "desktop"
