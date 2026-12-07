import pytest

from unittest.mock import patch

from backend.website_testing.website_testing_service import WebsiteTestingService


HTML = """
<html lang="en">
<head>
    <title>Nexus Test</title>
</head>
<body>
    <h1>Website Test</h1>
    <a href="/home">Home</a>
</body>
</html>
"""


def test_report_creation():

    report = WebsiteTestingService().analyze_html(
        HTML,
        "https://example.com"
    )

    assert report["status"] == "completed"
    assert report["report_id"]
    assert report["created_at"]
    assert report["live_website_tested"] is False


def test_modules_available():

    report = WebsiteTestingService().analyze_html(
        HTML,
        "https://example.com"
    )

    assert len(report["modules"]) == 7


def test_link_extraction():

    report = WebsiteTestingService().analyze_html(
        HTML,
        "https://example.com"
    )

    links = report["modules"]["links"]

    assert links["status"] == "extracted_only"
    assert links["summary"]["internal_count"] == 1


def test_missing_headers():

    report = WebsiteTestingService().analyze_html(
        HTML,
        "https://example.com"
    )

    assert report["modules"]["security"]["status"] == (
        "not_tested"
    )


def test_supplied_headers():

    report = WebsiteTestingService().analyze_html(
        HTML,
        "https://example.com",
        headers={"Content-Type": "text/html"}
    )

    assert report["modules"]["security"]["status"] == (
        "completed"
    )


def test_performance_metrics():

    report = WebsiteTestingService().analyze_html(
        HTML,
        "https://example.com",
        performance_metrics={"page_load_ms": 5000}
    )

    assert any(
        issue["type"] == "slow_page_load"
        for issue in report["findings"]
    )


def test_summary_count():

    report = WebsiteTestingService().analyze_html(
        HTML,
        "https://example.com"
    )

    summary = report["summary"]

    assert summary["total_findings"] == len(
        report["findings"]
    )

    assert summary["total_findings"] == (
        summary["high"]
        + summary["medium"]
        + summary["low"]
        + summary["info"]
    )


def test_finding_source():

    report = WebsiteTestingService().analyze_html(
        HTML,
        "https://example.com"
    )

    assert all(
        "module" in issue
        for issue in report["findings"]
    )


def test_empty_html():

    with pytest.raises(ValueError):

        WebsiteTestingService().analyze_html(
            "",
            "https://example.com"
        )


def test_html_size_limit():

    service = WebsiteTestingService()

    with pytest.raises(ValueError):

        service.analyze_html(
            "A" * (service.MAX_HTML_BYTES + 1),
            "https://example.com"
        )


def test_fixture_integration():

    service = WebsiteTestingService()

    with patch.object(
        service.ui_tester,
        "test_responsive",
        return_value={
            "status": "completed",
            "issues": [{
                "type": "horizontal_overflow",
                "severity": "medium"
            }]
        }
    ):

        report = service.run_fixture(
            HTML,
            "https://example.com"
        )

    assert report["mode"] == "offline_fixture_test"

    assert any(
        issue["module"] == "responsive_ui"
        for issue in report["findings"]
    )


def test_screenshot_integration():

    service = WebsiteTestingService()

    with patch.object(
        service.ui_tester,
        "test_responsive",
        return_value={
            "status": "completed",
            "issues": []
        }
    ), patch.object(
        service.screenshot_tester,
        "capture",
        return_value={
            "status": "completed",
            "total_screenshots": 3
        }
    ):

        report = service.run_fixture(
            HTML,
            "https://example.com",
            capture_screenshots=True
        )

    assert report["modules"]["screenshots"][
        "total_screenshots"
    ] == 3
