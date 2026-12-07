import pytest

from unittest.mock import Mock

from mcp_tools.website_tools import (
    analyze_website_seo,
    check_website_accessibility,
    analyze_page_performance,
    check_http_headers,
    register_website_tools
)


def test_seo_tool():

    result = analyze_website_seo(
        "<html></html>"
    )

    assert result["status"] == "completed"
    assert result["summary"]["total_findings"] > 0


def test_accessibility_tool():

    result = check_website_accessibility(
        "<button></button>"
    )

    assert any(
        issue["type"] == "unnamed_button"
        for issue in result["issues"]
    )


def test_performance_tool():

    result = analyze_page_performance(
        4500,
        2800
    )

    assert result["summary"]["total_findings"] == 2


def test_security_headers_tool():

    result = check_http_headers(
        "https://example.com",
        {}
    )

    assert result["summary"]["total_findings"] > 0


def test_empty_html():

    with pytest.raises(ValueError):

        analyze_website_seo("")


def test_html_limit():

    with pytest.raises(ValueError):

        check_website_accessibility(
            "A" * 100001
        )


def test_resource_limit():

    with pytest.raises(ValueError):

        analyze_page_performance(
            1000,
            500,
            [{"name": "app.js"}] * 101
        )


def test_registration():

    mcp = Mock()

    register_website_tools(mcp)

    assert mcp.tool.call_count == 8

    expected = {
        "analyze_website_seo",
        "check_website_accessibility",
        "analyze_page_performance",
        "check_http_headers",
        "check_broken_links",
        "check_page_errors",
        "check_responsive_layout",
        "capture_website_screenshot"
    }

    registered = {
        call.args[0].__name__
        for call in mcp.tool.return_value.call_args_list
    }

    assert registered == expected


def test_finding_limit():

    result = check_website_accessibility(
        "<button></button>" * 100
    )

    assert len(result["issues"]) == 50

    assert result["truncated"] is True


def test_invalid_url():

    with pytest.raises(ValueError):

        check_http_headers(
            "file:///test.html",
            {}
        )
