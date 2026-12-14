import asyncio
import json
import time
import xml.etree.ElementTree as ET
from collections import deque
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx

from .config import Settings
from .schemas import AnalyzeRequest
from .security import UnsafeTargetError, normalize_http_url, require_public_target
from .seo import analyze_html, analyze_local_seo, build_scores, build_seo_checks, extract_topics, utc_now


USER_AGENT = "SEOAnalyzerAI/1.0 (+website audit; respects robots.txt)"
REDIRECT_CODES = {301, 302, 303, 307, 308}
HTML_TYPES = {"text/html", "application/xhtml+xml"}


class AnalysisError(RuntimeError):
    pass


class WebsiteCrawler:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        self.settings = settings
        self.client = client

    async def _fetch(self, client: httpx.AsyncClient, value: str, *, max_bytes: int = 1_000_000) -> tuple[httpx.Response, bytes, float]:
        current_url = await require_public_target(value)
        started = time.perf_counter()
        for _ in range(6):
            try:
                async with client.stream("GET", current_url, headers={"User-Agent": USER_AGENT}) as response:
                    if response.status_code in REDIRECT_CODES:
                        location = response.headers.get("location")
                        if not location:
                            raise AnalysisError("The website returned a redirect without a destination.")
                        current_url = await require_public_target(urljoin(current_url, location))
                        continue
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > max_bytes:
                            raise AnalysisError("A website response exceeded the configured size limit.")
                    return response, bytes(body), (time.perf_counter() - started) * 1000
            except httpx.TimeoutException as error:
                raise AnalysisError("The website request timed out.") from error
            except httpx.RequestError as error:
                raise AnalysisError("The website could not be reached.") from error
        raise AnalysisError("The website exceeded the redirect limit.")

    async def _safe_fetch(self, client: httpx.AsyncClient, value: str, *, max_bytes: int = 1_000_000) -> tuple[httpx.Response, bytes, float]:
        try:
            return await self._fetch(client, value, max_bytes=max_bytes)
        except UnsafeTargetError:
            raise

    async def _page(self, client: httpx.AsyncClient, url: str) -> tuple[dict, float]:
        response, body, duration_ms = await self._safe_fetch(client, url)
        content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if response.status_code >= 400:
            raise AnalysisError(f"The website returned HTTP {response.status_code}.")
        if content_type not in HTML_TYPES:
            raise AnalysisError("The website URL did not return an HTML page.")
        encoding = response.encoding or "utf-8"
        html = body.decode(encoding, errors="replace")
        return analyze_html(str(response.url), html), duration_ms

    async def _robots_and_sitemap(self, client: httpx.AsyncClient, base_url: str) -> tuple[dict, dict, RobotFileParser, list[str]]:
        origin = urlsplit(base_url)
        root = urlunsplit((origin.scheme, origin.netloc, "/", "", ""))
        robots_url = urljoin(root, "robots.txt")
        sitemap_url = urljoin(root, "sitemap.xml")
        parser = RobotFileParser()
        robots_result: dict = {"valid": None, "detail": "No data available"}
        discovered_sitemaps: list[str] = []

        try:
            response, body, _ = await self._safe_fetch(client, robots_url, max_bytes=200_000)
            if response.status_code == 404:
                robots_result = {"valid": False, "detail": "robots.txt was not found (HTTP 404)."}
            elif response.status_code < 400:
                text = body.decode(response.encoding or "utf-8", errors="replace")
                parser.set_url(robots_url)
                parser.parse(text.splitlines())
                discovered_sitemaps = [line.split(":", 1)[1].strip() for line in text.splitlines() if line.lower().startswith("sitemap:") and ":" in line]
                robots_result = {"valid": True, "detail": "robots.txt was reachable and parsed."}
            else:
                robots_result = {"valid": False, "detail": f"robots.txt returned HTTP {response.status_code}."}
        except (AnalysisError, UnsafeTargetError):
            robots_result = {"valid": False, "detail": "robots.txt could not be fetched safely."}

        candidates = [sitemap_url, *discovered_sitemaps]
        sitemap_result: dict = {"valid": None, "detail": "No sitemap URL was found.", "url_count": None}
        for candidate in dict.fromkeys(candidates):
            try:
                response, body, _ = await self._safe_fetch(client, candidate, max_bytes=1_000_000)
            except (AnalysisError, UnsafeTargetError):
                sitemap_result = {"valid": False, "detail": "Sitemap could not be fetched safely.", "url_count": None}
                continue
            if response.status_code == 404:
                sitemap_result = {"valid": False, "detail": f"Sitemap was not found at {candidate} (HTTP 404).", "url_count": None}
                continue
            if response.status_code >= 400:
                sitemap_result = {"valid": False, "detail": f"Sitemap returned HTTP {response.status_code}.", "url_count": None}
                continue
            try:
                root_element = ET.fromstring(body)
            except ET.ParseError:
                sitemap_result = {"valid": False, "detail": "Sitemap response was not valid XML.", "url_count": None}
                continue
            root_name = root_element.tag.rsplit("}", 1)[-1].lower()
            if root_name not in {"urlset", "sitemapindex"}:
                sitemap_result = {"valid": False, "detail": "Sitemap XML root element is not urlset or sitemapindex.", "url_count": None}
                continue
            sitemap_result = {
                "valid": True,
                "detail": "Sitemap XML is well-formed.",
                "url_count": sum(1 for element in root_element if element.tag.rsplit("}", 1)[-1].lower() in {"url", "sitemap"}),
                "url": candidate,
            }
            break
        return robots_result, sitemap_result, parser, discovered_sitemaps

    async def _check_link(self, client: httpx.AsyncClient, link_url: str) -> dict | None:
        try:
            current_url = await require_public_target(link_url)
            for _ in range(6):
                async with client.stream(
                    "GET",
                    current_url,
                    headers={"User-Agent": USER_AGENT, "Range": "bytes=0-0"},
                ) as response:
                    if response.status_code in REDIRECT_CODES:
                        location = response.headers.get("location")
                        if not location:
                            return {"url": link_url, "status": "unreachable"}
                        current_url = await require_public_target(urljoin(current_url, location))
                        continue
                    if response.status_code >= 400:
                        return {"url": link_url, "status": response.status_code}
                    return None
            return {"url": link_url, "status": "redirect limit"}
        except (AnalysisError, UnsafeTargetError, httpx.RequestError):
            return {"url": link_url, "status": "unreachable"}

    async def _pagespeed(self, client: httpx.AsyncClient, url: str) -> dict:
        if not self.settings.pagespeed_api_key:
            unavailable = "Data unavailable: PageSpeed Insights API key is not configured."
            return {
                "score": None,
                "mobile_score": None,
                "detail": unavailable,
                "desktop_detail": unavailable,
                "mobile_detail": unavailable,
                "estimated": False,
            }

        async def measure(strategy: str) -> tuple[int | None, str, dict | None]:
            try:
                response = await client.get(
                    "https://www.googleapis.com/pagespeedonline/v5/runPagespeed",
                    params={
                        "url": url,
                        "strategy": strategy,
                        "category": "PERFORMANCE",
                        "key": self.settings.pagespeed_api_key,
                    },
                    headers={"User-Agent": USER_AGENT},
                )
            except httpx.RequestError:
                return None, f"Data unavailable: PageSpeed Insights {strategy} measurement could not be reached.", None
            if response.status_code >= 400:
                return None, f"Data unavailable: PageSpeed Insights {strategy} measurement returned HTTP {response.status_code}.", None
            try:
                lighthouse = response.json()["lighthouseResult"]
                raw_score = lighthouse["categories"]["performance"]["score"]
                if not isinstance(raw_score, (float, int)) or not 0 <= raw_score <= 1:
                    raise ValueError("Performance score is outside the expected 0–1 range.")
            except (KeyError, TypeError, ValueError):
                return None, f"Data unavailable: PageSpeed Insights returned no valid {strategy} performance score.", None
            metrics = lighthouse.get("audits", {}).get("metrics", {}).get("details", {}).get("items", [{}])[0]
            return round(raw_score * 100), f"Measured by Google PageSpeed Insights using {strategy} Lighthouse analysis.", metrics

        (mobile_score, mobile_detail, mobile_metrics), (desktop_score, desktop_detail, desktop_metrics) = await asyncio.gather(
            measure("mobile"),
            measure("desktop"),
        )
        return {
            "score": desktop_score,
            "mobile_score": mobile_score,
            "detail": desktop_detail,
            "desktop_detail": desktop_detail,
            "mobile_detail": mobile_detail,
            "estimated": False,
            "desktop_lab_data": desktop_metrics,
            "mobile_lab_data": mobile_metrics,
        }

    async def _competitor_analysis(self, client: httpx.AsyncClient, site_pages: list[dict], urls: list[str]) -> dict:
        site_topics = {item["topic"] for item in extract_topics(site_pages)}
        competitors = []
        for url in urls:
            try:
                page, _ = await self._page(client, url)
                competitor_topics = extract_topics([page])
                gaps = [topic for topic in competitor_topics if topic["topic"] not in site_topics]
                competitors.append({
                    "domain": urlsplit(page["url"]).hostname,
                    "url": page["url"],
                    "title": page["title"],
                    "observed_topics": competitor_topics,
                    "keyword_gaps": gaps,
                    "source": "User-provided competitor URL; topic phrases extracted from crawled titles and headings. No search volume or ranking data.",
                })
            except (AnalysisError, UnsafeTargetError):
                competitors.append({
                    "domain": urlsplit(url).hostname,
                    "url": url,
                    "error": "Competitor page could not be fetched.",
                    "source": "User-provided competitor URL.",
                })
        gap_topics = sorted({item["topic"] for competitor in competitors for item in competitor.get("keyword_gaps", [])})
        return {
            "competitors": competitors,
            "topic_clusters": extract_topics(site_pages),
            "content_gaps": gap_topics,
            "blog_topic_suggestions": [{"topic": topic, "source": "Observed on a user-provided competitor page; suggestion only."} for topic in gap_topics],
            "calendar": {"available": False, "detail": "Provide topics and a publication start date to create a content calendar."},
        }

    async def analyze(self, request: AnalyzeRequest) -> dict:
        url = await require_public_target(str(request.url))
        origin = urlsplit(url)
        timeout = httpx.Timeout(self.settings.crawl_timeout_seconds)
        limits = httpx.Limits(max_connections=8, max_keepalive_connections=4)
        async with httpx.AsyncClient(timeout=timeout, limits=limits, follow_redirects=False, trust_env=False) as client:
            root_page, response_time_ms = await self._page(client, url)
            robots, sitemap, robot_parser, _ = await self._robots_and_sitemap(client, root_page["url"])
            queue = deque([root_page["url"]])
            pages = []
            seen = set()
            max_pages = max(1, min(self.settings.max_crawl_pages, 50))
            while queue and len(pages) < max_pages:
                page_url = queue.popleft()
                normalized = normalize_http_url(page_url)
                if normalized in seen:
                    continue
                seen.add(normalized)
                if page_url != root_page["url"] and not robot_parser.can_fetch(USER_AGENT, page_url):
                    continue
                if page_url == root_page["url"]:
                    page = root_page
                else:
                    try:
                        page, _ = await self._page(client, page_url)
                    except (AnalysisError, UnsafeTargetError):
                        continue
                pages.append(page)
                for link in page["links"]:
                    parsed = urlsplit(link["url"])
                    if parsed.hostname == origin.hostname and link["url"] not in seen and len(queue) < max_pages * 4:
                        queue.append(link["url"])

            internal_links = {
                link["url"]
                for page in pages
                for link in page["links"]
                if urlsplit(link["url"]).hostname == origin.hostname
                and robot_parser.can_fetch(USER_AGENT, link["url"])
            }
            link_limit = asyncio.Semaphore(8)

            async def check_link(link: str) -> dict | None:
                async with link_limit:
                    return await self._check_link(client, link)

            checked_links = await asyncio.gather(
                *(check_link(link) for link in list(internal_links)[:max_pages * 4])
            )
            broken = [result for result in checked_links if result is not None]
            page_speed = await self._pagespeed(client, root_page["url"])
            mobile_score = page_speed["mobile_score"]
            if mobile_score is None and root_page["viewport_present"]:
                mobile_score = None
            checks = build_seo_checks(pages, robots, sitemap, broken, root_page["url"])
            recommendations = self._recommendations(checks)
            competitor_data = await self._competitor_analysis(client, pages, [str(item) for item in request.competitor_urls])
            local = analyze_local_seo(pages, {
                "business_name": request.business_name,
                "business_address": request.business_address,
                "business_phone": request.business_phone,
                "business_location": request.business_location,
            })
            if request.business_location:
                local["suggestions"] = [
                    *local["suggestions"],
                    *[
                        {"suggestion": f"{topic['topic']} in {request.business_location}", "type": "Local keyword idea", "source": "Derived from crawled page topics and user-provided location; not search-volume data."}
                        for topic in extract_topics(pages)[:10]
                    ],
                ]
            scores = build_scores(checks, page_speed["score"], mobile_score, page_speed)
            confirmed_404s = [item for item in broken if item["status"] == 404]
            return {
                "url": root_page["url"],
                "createdAt": utc_now().isoformat(),
                "crawl": {"pagesAnalyzed": len(pages), "pagesLimit": max_pages, "responseTimeMs": round(response_time_ms), "responseTimeMeaning": "Observed backend fetch latency, not a browser page-speed score.", "partial": bool(queue)},
                "pages": pages,
                "scores": scores,
                "checks": checks,
                "technicalAudit": {"score": scores["technical"], "checks": checks, "robots": robots, "sitemap": sitemap, "pageSpeed": page_speed},
                "brokenLinks": {
                    "total": len(confirmed_404s),
                    "critical": len(confirmed_404s),
                    "unverified": len(broken) - len(confirmed_404s),
                    "links": broken,
                },
                "keywordRankings": None,
                "organicTraffic": None,
                "backlinks": None,
                "content": {
                    "topicClusters": competitor_data["topic_clusters"],
                    "contentGaps": competitor_data["content_gaps"],
                    "blogTopicSuggestions": competitor_data["blog_topic_suggestions"],
                    "competitors": competitor_data["competitors"],
                    "calendar": competitor_data["calendar"],
                    "sourceNote": "Topics and gaps are extracted from crawled page titles/headings. They are suggestions, not keyword-volume or ranking data.",
                },
                "competitors": competitor_data["competitors"],
                "localSeo": local,
                "recommendations": recommendations,
                "meta": {"dataSource": "Live HTTP crawl and rule-based checks", "estimatedMetrics": ["Response latency is not a browser performance score."]},
            }

    def _recommendations(self, checks: list[dict]) -> list[dict]:
        return self._build_recommendations(checks)

    @staticmethod
    def _build_recommendations(checks: list[dict]) -> list[dict]:
        from .seo import _recommendations

        return _recommendations(checks)
