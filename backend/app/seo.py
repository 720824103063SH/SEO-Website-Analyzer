import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup


STOP_WORDS = {
    "about", "after", "also", "and", "are", "for", "from", "how", "into",
    "more", "our", "the", "their", "this", "that", "there", "these", "with",
    "your", "you", "what", "when", "where", "which", "who", "will", "www",
}


def analyze_html(url: str, html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else None
    description_tag = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    description = description_tag.get("content", "").strip() if description_tag else None
    h1_values = [tag.get_text(" ", strip=True) for tag in soup.find_all("h1")]
    headings = {
        f"h{level}": [tag.get_text(" ", strip=True) for tag in soup.find_all(f"h{level}")]
        for level in range(1, 7)
    }
    heading_order = [int(tag.name[1]) for tag in soup.find_all(re.compile(r"^h[1-6]$"))]
    image_count = len(soup.find_all("img"))
    images_with_alt = sum(1 for image in soup.find_all("img") if image.has_attr("alt"))
    canonical_tag = soup.find("link", rel=lambda value: value and "canonical" in value)
    canonical = urljoin(url, canonical_tag.get("href", "").strip()) if canonical_tag else None
    viewport = soup.find("meta", attrs={"name": re.compile("^viewport$", re.I)})
    links: list[dict] = []
    for anchor in soup.find_all("a", href=True):
        href = urljoin(url, anchor["href"].strip())
        parsed_link = urlsplit(href)
        if parsed_link.scheme in {"http", "https"} and parsed_link.hostname:
            links.append({"url": href, "text": anchor.get_text(" ", strip=True)})

    local_business = []
    for script in soup.find_all("script", attrs={"type": re.compile("application/ld\\+json", re.I)}):
        try:
            value = json.loads(script.string or script.get_text())
        except (json.JSONDecodeError, TypeError):
            continue
        for item in value if isinstance(value, list) else [value]:
            _collect_local_business(item, local_business)

    page_text = soup.get_text(" ", strip=True)
    return {
        "url": url,
        "title": title,
        "meta_description": description,
        "h1": h1_values,
        "headings": headings,
        "heading_order": heading_order,
        "image_count": image_count,
        "images_with_alt": images_with_alt,
        "canonical": canonical,
        "viewport_present": viewport is not None,
        "links": links,
        "local_business": local_business,
        "page_text": page_text[:100000],
        "response_bytes": len(html.encode("utf-8")),
    }


def _collect_local_business(value: object, found: list[dict]) -> None:
    if isinstance(value, list):
        for item in value:
            _collect_local_business(item, found)
        return
    if not isinstance(value, dict):
        return
    types = value.get("@type", [])
    types = [types] if isinstance(types, str) else types
    local_types = {
        "LocalBusiness", "Organization", "Store", "Restaurant", "MedicalBusiness",
        "ProfessionalService", "HomeAndConstructionBusiness",
    }
    if any(item in local_types for item in types if isinstance(item, str)):
        address = value.get("address")
        if isinstance(address, dict):
            address = ", ".join(
                str(address[key]).strip()
                for key in ("streetAddress", "addressLocality", "addressRegion", "postalCode", "addressCountry")
                if address.get(key)
            )
        found.append({
            "name": value.get("name"),
            "address": address if isinstance(address, str) else None,
            "telephone": value.get("telephone"),
            "url": value.get("url"),
            "type": types,
        })
    graph = value.get("@graph")
    if isinstance(graph, list):
        _collect_local_business(graph, found)


def _check(code: str, label: str, passed: bool | None, detail: str, category: str) -> dict:
    return {"code": code, "name": label, "passed": passed, "status": "No data available" if passed is None else ("Passed" if passed else "Failed"), "detail": detail, "category": category}


def _score(checks: list[dict], weight_by_code: dict[str, int]) -> int | None:
    applicable = [item for item in checks if item["passed"] is not None and item["code"] in weight_by_code]
    denominator = sum(weight_by_code[item["code"]] for item in applicable)
    if not denominator:
        return None
    points = sum(weight_by_code[item["code"]] for item in applicable if item["passed"])
    return round(points / denominator * 100)


def _severity_for(code: str) -> str:
    if code in {"page_unavailable", "https_missing", "broken_internal_link"}:
        return "Critical"
    if code in {"title_missing", "description_missing", "h1_missing", "canonical_invalid", "robots_unavailable", "sitemap_invalid"}:
        return "High"
    if code in {"image_alt_missing", "heading_hierarchy", "mobile_viewport_missing", "url_structure"}:
        return "Medium"
    return "Low"


def _recommendations(checks: list[dict]) -> list[dict]:
    steps = {
        "title_missing": ["Add a descriptive, unique <title> element to the page.", "Keep the title specific to the page content."],
        "title_length": ["Adjust the title length to improve how it appears in search results."],
        "description_missing": ["Add a meta description that accurately summarizes the page.", "Write a distinct description for each important page."],
        "description_length": ["Adjust the meta description length and keep it accurate to the page."],
        "h1_missing": ["Add one clear H1 heading that describes the page's main topic."],
        "image_alt_missing": ["Add concise, descriptive alt text to meaningful images.", "Use an empty alt attribute for decorative images."],
        "canonical_invalid": ["Set the canonical URL to the preferred, reachable page URL.", "Verify the canonical uses the correct host and HTTPS where available."],
        "robots_unavailable": ["Publish a reachable robots.txt at the domain root.", "Check that important pages are not disallowed."],
        "sitemap_invalid": ["Publish a valid XML sitemap and reference it from robots.txt.", "Ensure sitemap URLs use the correct canonical host."],
        "heading_hierarchy": ["Use headings in a logical order without skipping levels."],
        "mobile_viewport_missing": ["Add a responsive viewport meta tag to the page head."],
        "broken_internal_link": ["Update or remove the internal link that returned an error."],
        "url_structure": ["Use readable, descriptive paths and avoid unnecessary query parameters."],
    }
    effort_by_code = {
        "title_missing": "Estimated 15–30 minutes",
        "title_length": "Estimated 15–30 minutes",
        "description_missing": "Estimated 15–30 minutes",
        "description_length": "Estimated 15–30 minutes",
        "h1_missing": "Estimated 15–30 minutes",
        "image_alt_missing": "Estimated 30–60 minutes",
        "canonical_invalid": "Estimated 15–30 minutes",
        "robots_unavailable": "Estimated 15–30 minutes",
        "sitemap_invalid": "Estimated 30–60 minutes",
        "heading_hierarchy": "Estimated 30–60 minutes",
        "broken_internal_link": "Depends on the number of affected links",
        "url_structure": "Depends on the URL changes required",
    }
    output = []
    for item in checks:
        if item["passed"] is False:
            output.append({
                "issue_id": hashlib.sha256(f"{item['code']}:{item['detail']}".encode()).hexdigest()[:20],
                "code": item["code"],
                "title": item["name"],
                "description": item["detail"],
                "severity": _severity_for(item["code"]),
                "priority": _severity_for(item["code"]),
                "steps": steps.get(item["code"], ["Review the affected page and correct the reported issue."]),
                "estimated_effort": effort_by_code.get(item["code"], "Not estimated"),
                "effort_is_estimate": True,
                "resolved": False,
            })
    return output


def _weighted_score_breakdown(checks: list[dict], weights: dict[str, int], explanation: str) -> dict:
    check_by_code = {item["code"]: item for item in checks}
    details = []
    earned = 0
    available = 0
    for code, weight in weights.items():
        check = check_by_code.get(code)
        if check is None:
            continue
        passed = check["passed"]
        details.append({
            "code": code,
            "name": check["name"],
            "status": "Passed" if passed is True else "Failed" if passed is False else "Warning",
            "finding": check["detail"],
            "weight": weight,
            "earned": weight if passed is True else 0 if passed is False else None,
        })
        if passed is not None:
            available += weight
            if passed:
                earned += weight
    score = round(earned / available * 100) if available else None
    return {
        "score": score,
        "earnedPoints": earned if available else None,
        "availablePoints": available or None,
        "formula": f"{earned} / {available} available weighted points × 100 = {score}/100" if available else "Data unavailable: no applicable audit checks were measured.",
        "explanation": explanation,
        "checks": details,
    }


def _measured_score_breakdown(score: int | None, explanation: str) -> dict:
    return {
        "score": score,
        "earnedPoints": score if score is not None else None,
        "availablePoints": 100 if score is not None else None,
        "formula": f"PageSpeed Insights measured score: {score}/100." if score is not None else "Data unavailable.",
        "explanation": explanation,
        "checks": [],
    }


def build_scores(
    checks: list[dict],
    page_speed_score: int | None,
    mobile_performance_score: int | None,
    page_speed_data: dict | None = None,
) -> dict:
    breakdown = {
        "technical": _weighted_score_breakdown(checks, {
            "canonical_valid": 2, "robots_available": 2, "sitemap_valid": 2,
            "heading_hierarchy": 1, "broken_internal_links": 2, "https": 1,
        }, "Weighted mean of the measured canonical, robots.txt, sitemap, heading hierarchy, confirmed broken-link, and HTTPS checks. Warning checks are excluded."),
        "content": _weighted_score_breakdown(checks, {
            "title_present": 2, "title_length": 1, "description_present": 2, "description_length": 1,
            "h1_present": 2, "image_alt": 2,
        }, "Weighted mean of measured title, description, H1, and image ALT checks. A length check is excluded when its element is missing."),
        "onPage": _weighted_score_breakdown(checks, {
            "title_present": 1, "title_length": 1, "description_present": 1, "description_length": 1,
            "h1_present": 2, "image_alt": 1, "url_structure": 1, "internal_links": 1,
        }, "Weighted mean of measured metadata, H1, image ALT, URL structure, and internal-link checks. External-link counts are reported as information and do not award points. Warning checks are excluded."),
        "mobilePerformance": _measured_score_breakdown(
            mobile_performance_score,
            (page_speed_data or {}).get("mobile_detail", "Data unavailable: no mobile PageSpeed Insights measurement was returned."),
        ),
        "websiteSpeed": _measured_score_breakdown(
            page_speed_score,
            (page_speed_data or {}).get("desktop_detail", "Data unavailable: no desktop PageSpeed Insights measurement was returned."),
        ),
    }
    technical = breakdown["technical"]["score"]
    content = breakdown["content"]["score"]
    on_page = breakdown["onPage"]["score"]
    mobile = breakdown["mobilePerformance"]["score"]
    speed = breakdown["websiteSpeed"]["score"]
    components = [value for value in (technical, content, on_page, mobile, speed) if value is not None]
    overall = round(sum(components) / len(components)) if components else None
    breakdown["overall"] = {
        "score": overall,
        "formula": (
            f"Arithmetic mean of {len(components)} available category scores = {overall}/100."
            if components else "Data unavailable: no category scores were measured."
        ),
        "explanation": "Technical SEO, Content SEO, On-Page SEO, Mobile Performance, and Website Speed are averaged equally. Categories with no measured score are excluded, not treated as zero.",
        "includedCategories": [
            key for key in ("technical", "content", "onPage", "mobilePerformance", "websiteSpeed")
            if breakdown[key]["score"] is not None
        ],
    }
    return {
        "overall": overall,
        "technical": technical,
        "content": content,
        "onPage": on_page,
        "mobilePerformance": mobile,
        "websiteSpeed": speed,
        "overall_method": breakdown["overall"]["explanation"],
        "breakdown": breakdown,
    }


def build_seo_checks(pages: list[dict], robots: dict, sitemap: dict, broken_links: list[dict], root_url: str) -> list[dict]:
    root = pages[0] if pages else None
    if not root:
        return [_check("page_unavailable", "Website page", False, "The website page could not be fetched.", "technical")]

    parsed = urlsplit(root_url)
    internal_count = sum(1 for link in root["links"] if urlsplit(link["url"]).hostname == parsed.hostname)
    external_count = len(root["links"]) - internal_count
    heading_sequence = root["heading_order"]
    hierarchy_valid = bool(heading_sequence) and heading_sequence[0] == 1 and all(
        right - left <= 1 for left, right in zip(heading_sequence, heading_sequence[1:])
    )
    canonical_host = urlsplit(root["canonical"]).hostname if root["canonical"] else None
    canonical_valid = bool(root["canonical"] and canonical_host == parsed.hostname)
    path_segments = [segment for segment in parsed.path.split("/") if segment]
    readable_path = not any(len(segment) > 80 for segment in path_segments) and len(parsed.query) < 200
    alt_missing = root["image_count"] - root["images_with_alt"]
    title_length = 30 <= len(root["title"]) <= 60 if root["title"] else None
    title_length_detail = (
        f"Title contains {len(root['title'])} characters; the suggested range is 30–60."
        if root["title"]
        else "Title length could not be evaluated because no non-empty title was found."
    )
    description_length = 70 <= len(root["meta_description"]) <= 160 if root["meta_description"] else None
    description_length_detail = (
        f"Meta description contains {len(root['meta_description'])} characters; the suggested range is 70–160."
        if root["meta_description"]
        else "Meta description length could not be evaluated because no non-empty description was found."
    )
    confirmed_404s = [item for item in broken_links if item.get("status") == 404]
    unverified_links = [
        item for item in broken_links
        if not isinstance(item.get("status"), int) or item.get("status") != 404
    ]
    checks = [
        _check("title_present", "Title tag", bool(root["title"] and root["title"].strip()), "A non-empty HTML title is present." if root["title"] else "No non-empty title tag was found.", "content"),
        _check("title_length", "Title length", title_length, title_length_detail, "content"),
        _check("description_present", "Meta description", bool(root["meta_description"] and root["meta_description"].strip()), "A non-empty meta description is present." if root["meta_description"] else "No non-empty meta description was found.", "content"),
        _check("description_length", "Meta description length", description_length, description_length_detail, "content"),
        _check("h1_present", "H1 heading", len(root["h1"]) == 1, f"Found {len(root['h1'])} H1 headings; one is recommended.", "content"),
        _check("image_alt", "Image ALT text", alt_missing == 0, f"{alt_missing} of {root['image_count']} images have no ALT attribute.", "content"),
        _check("url_structure", "URL structure", readable_path, "URL path and query length were checked.", "onPage"),
        _check("internal_links", "Internal links", internal_count > 0, f"Found {internal_count} internal links on the home page.", "onPage"),
        _check("external_links", "External links", True, f"Found {external_count} external links on the home page.", "onPage"),
        _check("canonical_valid", "Canonical URL", canonical_valid if root["canonical"] else False, f"Canonical URL: {root['canonical'] or 'not present'}.", "technical"),
        _check("robots_available", "robots.txt", robots.get("valid"), robots.get("detail", "No data available"), "technical"),
        _check("sitemap_valid", "Sitemap.xml", sitemap.get("valid"), sitemap.get("detail", "No data available"), "technical"),
        _check("heading_hierarchy", "Heading hierarchy", hierarchy_valid, "Heading levels were checked in document order.", "technical"),
        _check(
            "broken_internal_links",
            "Broken internal links",
            False if confirmed_404s else None if unverified_links else True,
            f"Found {len(confirmed_404s)} internal links returning HTTP 404."
            + (f" Could not confirm {len(unverified_links)} additional links as broken." if unverified_links else ""),
            "technical",
        ),
        _check("https", "HTTPS", parsed.scheme == "https", f"The analyzed page uses {parsed.scheme.upper()}.", "technical"),
        _check("mobile_viewport_missing", "Responsive viewport", root["viewport_present"], "A viewport meta tag is present." if root["viewport_present"] else "No viewport meta tag was found; this is a mobile-responsiveness indicator, not a device performance test.", "mobile"),
    ]
    return checks


def build_technical_audit_response(result: dict) -> dict:
    """Create the focused audit response without overstating uncertain checks."""
    audit = result["technicalAudit"]
    recommendations = {
        item["code"]: item for item in result.get("recommendations", [])
    }
    corrections = {
        "title_present": "Add a descriptive, unique <title> element to the page.",
        "title_length": "Adjust the title length to the suggested 30–60 character range.",
        "description_present": "Add a meta description that accurately summarizes the page.",
        "description_length": "Adjust the meta description to the suggested 70–160 character range.",
        "h1_present": "Use one clear H1 heading that describes the page's main topic.",
        "image_alt": "Add descriptive ALT text to meaningful images; use an empty ALT value for decorative images.",
        "url_structure": "Use a concise, readable page path and avoid unnecessary query parameters.",
        "internal_links": "Add relevant internal links to help visitors and crawlers discover important pages.",
        "external_links": "No correction needed.",
        "canonical_valid": "Set a canonical URL that points to the preferred, reachable page on this site.",
        "robots_available": "Publish a reachable robots.txt file at the domain root.",
        "sitemap_valid": "Publish a well-formed XML sitemap and reference it from robots.txt.",
        "heading_hierarchy": "Arrange headings in order without skipping levels.",
        "broken_internal_links": "Update or remove internal links that return HTTP 404.",
        "https": "Serve the website over HTTPS and redirect HTTP requests to HTTPS.",
        "mobile_viewport_missing": "Add a responsive viewport meta tag to the page.",
    }
    link_results = result.get("brokenLinks", {}).get("links", [])
    links_by_status: dict[object, list[dict]] = {}
    for link in link_results:
        links_by_status.setdefault(link.get("status"), []).append(link)

    checks = []
    score_checks = []
    for check in audit["checks"]:
        code = check["code"]
        passed = check["passed"]
        detail = check["detail"]
        status = "Passed" if passed is True else "Warning" if passed is None else "Failed"
        correction = "No correction needed."

        if code in {"title_length", "description_length"} and passed is False:
            has_value = next(
                (item["passed"] for item in audit["checks"] if item["code"] == (
                    "title_present" if code == "title_length" else "description_present"
                )),
                False,
            )
            status = "Warning" if has_value else "Failed"
        if code == "broken_internal_links":
            missing = links_by_status.get(404, [])
            uncertain = [item for item in link_results if item.get("status") != 404]
            if missing:
                status = "Failed"
                missing_urls = ", ".join(item["url"] for item in missing[:10])
                more_missing = len(missing) - min(len(missing), 10)
                detail = f"{len(missing)} internal link(s) returned HTTP 404: {missing_urls}"
                if more_missing:
                    detail += f" and {more_missing} more."
                if uncertain:
                    detail += f" Could not confirm {len(uncertain)} additional link(s) as broken."
            elif uncertain:
                status = "Warning"
                detail = (
                    f"{len(uncertain)} internal link(s) could not be confirmed as broken; "
                    "non-404 responses and unreachable targets are not counted as HTTP 404."
                )
            else:
                status = "Passed"

        if code in {"robots_available", "sitemap_valid"} and passed is False:
            lowered_detail = detail.lower()
            status_code = next(
                (int(value) for value in re.findall(r"http\s+(\d{3})", lowered_detail)),
                None,
            )
            if "could not be fetched" in lowered_detail or (status_code is not None and status_code != 404):
                status = "Warning"

        recommendation = recommendations.get(code)
        if code == "broken_internal_links":
            recommendation = recommendations.get("broken_internal_link", recommendation)
        if status != "Passed":
            correction = corrections.get(code, correction)
        if recommendation:
            steps = recommendation.get("steps", [])
            if status != "Passed" and steps and steps != ["Review the affected page and correct the reported issue."]:
                correction = " ".join(steps)
        if status == "Warning" and code == "broken_internal_links":
            correction = "Recheck these links manually; the observed result does not confirm an HTTP 404."
        elif status == "Warning" and code == "robots_available":
            correction = "Retry the robots.txt check and verify the site allows the audit request."
        elif status == "Warning" and code == "sitemap_valid":
            correction = "Retry the sitemap check and verify its URL and response."
        elif status == "Warning" and code in {"title_length", "description_length"} and recommendation:
            correction = " ".join(recommendation.get("steps", []))
        if code in {"title_length", "description_length"} and passed is None:
            correction = (
                "Add a non-empty title before evaluating its length."
                if code == "title_length"
                else "Add a non-empty meta description before evaluating its length."
            )

        checks.append({
            "code": code,
            "name": check["name"],
            "status": status,
            "finding": detail,
            "recommendedCorrection": correction,
        })
        score_check = dict(check)
        if status == "Warning":
            score_check["passed"] = None
        score_checks.append(score_check)

    technical_score = _score(score_checks, {
        "canonical_valid": 2, "robots_available": 2, "sitemap_valid": 2,
        "heading_hierarchy": 1, "broken_internal_links": 2, "https": 1,
    })
    return {
        "url": result["url"],
        "score": technical_score,
        "checks": checks,
        "crawl": result["crawl"],
        "source": "Live HTTP crawl and rule-based checks",
    }


def extract_topics(pages: list[dict]) -> list[dict]:
    phrase_counts: Counter[str] = Counter()
    topic_pages: dict[str, set[str]] = {}
    for page in pages:
        headings = [text for level in ("h1", "h2", "h3") for text in page["headings"][level]]
        source_text = " ".join([page["title"] or "", *headings])
        words = re.findall(r"[a-z0-9][a-z0-9'-]{2,}", source_text.lower())
        terms = [word for word in words if word not in STOP_WORDS and not word.isdigit()]
        phrases = set(terms)
        phrases.update(" ".join(terms[index:index + 2]) for index in range(len(terms) - 1))
        for phrase in phrases:
            phrase_counts[phrase] += 1
            topic_pages.setdefault(phrase, set()).add(page["url"])
    return [
        {"topic": phrase, "observed_pages": sorted(topic_pages[phrase]), "source": "Crawled page titles and headings"}
        for phrase, _ in phrase_counts.most_common(30)
    ]


def analyze_local_seo(pages: list[dict], user_business: dict) -> dict:
    user_business = user_business or {}
    business_records = [
        record
        for page in pages
        for record in page.get("local_business", [])
    ]
    fields = ("name", "address", "telephone")
    consistency = {}
    for field in fields:
        observed = [str(record.get(field)).strip() for record in business_records if record.get(field)]
        unique_values = sorted(set(observed))
        consistency[field] = {
            "values": unique_values,
            "consistent": len(unique_values) <= 1 if observed else None,
            "source": "Website JSON-LD structured data",
        }

    comparison = {}
    consistency_field_by_business_field = {
        "business_name": "name",
        "business_address": "address",
        "business_phone": "telephone",
    }
    for field, supplied in user_business.items():
        consistency_field = consistency_field_by_business_field.get(field)
        if not consistency_field or not isinstance(supplied, str) or not supplied.strip():
            continue
        actual_values = consistency.get(consistency_field, {}).get("values", [])
        comparison[field] = {
            "provided": supplied,
            "matches_site": any(
                value.casefold() == supplied.strip().casefold()
                for value in actual_values
            ) if actual_values else None,
        }

    suggestions = []
    location = user_business.get("business_location")
    name = user_business.get("business_name")
    if location:
        if name:
            suggestions.append({"suggestion": f"{name} in {location}", "type": "Local keyword idea", "source": "Generated from user-provided business details; not search-volume data."})
        suggestions.append({"suggestion": f"Services near {location}", "type": "Local landing page idea", "source": "Generated from user-provided location; validate demand before use."})
    required_fields = ("name", "address", "telephone")
    structured_data_valid = bool(business_records) and all(
        all(record.get(field) for field in required_fields)
        for record in business_records
    )
    structured_data_issues = [
        {"record": index + 1, "missingFields": [field for field in required_fields if not record.get(field)]}
        for index, record in enumerate(business_records)
        if any(not record.get(field) for field in required_fields)
    ]
    return {
        "structured_data": {
            "valid": structured_data_valid,
            "records": business_records,
            "issues": structured_data_issues,
            "validationRule": "Checks for name, address, and telephone in detected local business JSON-LD.",
            "source": "Crawled website JSON-LD",
        },
        "consistency": consistency,
        "provided_detail_comparison": comparison,
        "directory_consistency": {"available": False, "detail": "External directory listings are not connected."},
        "suggestions": suggestions,
    }


def derive_id(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:20]


def utc_now() -> datetime:
    return datetime.now(UTC)
