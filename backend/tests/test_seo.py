from backend.app.seo import (
    analyze_html,
    analyze_local_seo,
    build_technical_audit_response,
    build_scores,
    build_seo_checks,
    extract_topics,
    _recommendations,
)


def test_html_analysis_extracts_page_elements_and_topics():
    page = analyze_html(
        "https://example.com/",
        """
        <html><head><title>Garden Design Services for Local Homes</title>
        <meta name="description" content="Professional garden design and planting services.">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <link rel="canonical" href="https://example.com/"></head>
        <body><h1>Garden Design</h1><h2>Planting Services</h2>
        <img src="/garden.jpg" alt="Garden with native plants">
        <a href="/contact">Contact</a><a href="https://other.example/">Reference</a></body></html>
        """,
    )

    assert page["title"] == "Garden Design Services for Local Homes"
    assert page["meta_description"] == "Professional garden design and planting services."
    assert page["h1"] == ["Garden Design"]
    assert page["image_count"] == page["images_with_alt"] == 1
    assert page["viewport_present"] is True
    assert len(page["links"]) == 2
    assert extract_topics([page])


def test_empty_alt_attribute_is_not_reported_as_missing():
    page = analyze_html(
        "https://example.com/",
        '<html><body><h1>Home</h1><img src="/decorative.svg" alt=""></body></html>',
    )
    checks = build_seo_checks(
        [page],
        {"valid": True, "detail": "robots parsed"},
        {"valid": True, "detail": "Sitemap XML is well-formed."},
        [],
        "https://example.com/",
    )
    image_check = next(item for item in checks if item["code"] == "image_alt")

    assert image_check["passed"] is True
    assert "0 of 1 images" in image_check["detail"]


def test_score_uses_only_available_measured_components():
    score = build_scores([], page_speed_score=None, mobile_performance_score=None)

    assert score["overall"] is None
    assert score["websiteSpeed"] is None
    assert score["mobilePerformance"] is None
    assert score["breakdown"]["websiteSpeed"]["formula"] == "Data unavailable."
    assert score["breakdown"]["overall"]["includedCategories"] == []


def test_score_breakdown_shows_transparent_weighted_calculation():
    checks = [
        {"code": "title_present", "name": "Title tag", "passed": True, "detail": "Present."},
        {"code": "title_length", "name": "Title length", "passed": None, "detail": "Not measurable."},
        {"code": "description_present", "name": "Meta description", "passed": False, "detail": "Missing."},
    ]

    scores = build_scores(checks, page_speed_score=None, mobile_performance_score=None)
    content = scores["breakdown"]["content"]

    assert content["availablePoints"] == 4
    assert content["earnedPoints"] == 2
    assert content["score"] == 50
    assert "2 / 4 available weighted points × 100 = 50/100" == content["formula"]
    assert scores["breakdown"]["overall"]["includedCategories"] == ["content"]


def test_seo_checks_report_missing_sitemap_and_heading_hierarchy():
    page = analyze_html(
        "https://example.com/",
        "<html><head><title>Garden design</title></head><body><h2>Services</h2></body></html>",
    )
    checks = build_seo_checks(
        [page],
        {"valid": True, "detail": "robots parsed"},
        {"valid": False, "detail": "Sitemap not found"},
        [],
        "https://example.com/",
    )

    by_code = {check["code"]: check for check in checks}
    assert by_code["sitemap_valid"]["passed"] is False
    assert by_code["heading_hierarchy"]["passed"] is False


def test_unreachable_internal_link_is_not_scored_as_broken():
    page = analyze_html(
        "https://example.com/",
        '<html><head><link rel="canonical" href="https://example.com/"></head><body><h1>Home</h1></body></html>',
    )
    checks = build_seo_checks(
        [page],
        {"valid": True, "detail": "robots parsed"},
        {"valid": True, "detail": "Sitemap XML is well-formed."},
        [{"url": "https://example.com/slow", "status": "unreachable"}],
        "https://example.com/",
    )
    broken_link_check = next(item for item in checks if item["code"] == "broken_internal_links")

    assert broken_link_check["passed"] is None
    assert "Could not confirm 1 additional links as broken" in broken_link_check["detail"]
    score = build_scores(checks, page_speed_score=None, mobile_performance_score=None)
    broken_link_score = next(
        item for item in score["breakdown"]["technical"]["checks"]
        if item["code"] == "broken_internal_links"
    )
    assert broken_link_score["earned"] is None


def test_technical_audit_marks_unverified_links_as_warning_and_excludes_them_from_score():
    checks = [
        {"code": "canonical_valid", "name": "Canonical URL", "passed": True, "detail": "Canonical URL is valid."},
        {"code": "robots_available", "name": "robots.txt", "passed": True, "detail": "robots.txt is reachable."},
        {"code": "sitemap_valid", "name": "Sitemap.xml", "passed": True, "detail": "Sitemap XML is valid."},
        {"code": "heading_hierarchy", "name": "Heading hierarchy", "passed": True, "detail": "Headings are ordered."},
        {"code": "broken_internal_links", "name": "Broken internal links", "passed": True, "detail": "Could not confirm 1 additional links as broken."},
        {"code": "https", "name": "HTTPS", "passed": True, "detail": "HTTPS is in use."},
    ]
    result = {
        "url": "https://example.com/",
        "technicalAudit": {"score": 100, "checks": checks},
        "recommendations": [],
        "brokenLinks": {"links": [{"url": "https://example.com/slow", "status": "unreachable"}]},
        "crawl": {"pagesAnalyzed": 1},
    }

    audit = build_technical_audit_response(result)
    broken_link_check = next(item for item in audit["checks"] if item["code"] == "broken_internal_links")

    assert broken_link_check["status"] == "Warning"
    assert "not counted as HTTP 404" in broken_link_check["finding"]
    assert "Recheck" in broken_link_check["recommendedCorrection"]
    assert audit["score"] == 100


def test_technical_audit_marks_confirmed_http_404_as_failed():
    checks = [
        {"code": "broken_internal_links", "name": "Broken internal links", "passed": False, "detail": "Found 1 internal links returning HTTP 404."},
    ]
    result = {
        "url": "https://example.com/",
        "technicalAudit": {"score": 0, "checks": checks},
        "recommendations": [{
            "code": "broken_internal_link",
            "steps": ["Update or remove the internal link that returned an error."],
        }],
        "brokenLinks": {"links": [{"url": "https://example.com/missing", "status": 404}]},
        "crawl": {"pagesAnalyzed": 1},
    }

    audit = build_technical_audit_response(result)
    broken_link_check = audit["checks"][0]

    assert broken_link_check["status"] == "Failed"
    assert "HTTP 404" in broken_link_check["finding"]
    assert "Update or remove" in broken_link_check["recommendedCorrection"]
    assert audit["score"] == 0


def test_local_business_data_requires_business_fields():
    page = analyze_html(
        "https://example.com/",
        """
        <script type="application/ld+json">
        {"@type":"LocalBusiness","name":"Garden Co","address":{"streetAddress":"1 Main Street"}}
        </script>
        """,
    )
    result = analyze_local_seo([page], {"business_location": "Example City"})

    assert result["structured_data"]["valid"] is False
    assert "telephone" in result["structured_data"]["issues"][0]["missingFields"]
    assert all("Example City" in item["suggestion"] for item in result["suggestions"])


def test_local_business_location_is_used_for_suggestions_not_address_comparison():
    page = analyze_html(
        "https://example.com/",
        """
        <script type="application/ld+json">
        {"@type":"LocalBusiness","name":"Garden Co","address":{"streetAddress":"1 Main Street"}}
        </script>
        """,
    )

    result = analyze_local_seo(
        [page],
        {
            "business_location": "Example City",
            "business_address": "Example City",
        },
    )

    assert "business_location" not in result["provided_detail_comparison"]
    assert result["provided_detail_comparison"]["business_address"]["matches_site"] is False
    assert any("Example City" in item["suggestion"] for item in result["suggestions"])


def test_local_business_analysis_tolerates_missing_optional_details_and_page_data():
    result = analyze_local_seo([{"url": "https://example.com/"}], {})

    assert result["structured_data"]["records"] == []
    assert result["provided_detail_comparison"] == {}
    assert result["suggestions"] == []


def test_recommendations_are_derived_from_failed_checks():
    page = analyze_html("https://example.com/", "<html><body></body></html>")
    checks = build_seo_checks(
        [page],
        {"valid": True, "detail": "robots parsed"},
        {"valid": True, "detail": "sitemap parsed"},
        [],
        "https://example.com/",
    )

    recommendations = _recommendations(checks)

    assert any(item["code"] == "title_present" for item in checks if item["passed"] is False)
    assert any(item["priority"] == "High" and item["steps"] for item in recommendations)
