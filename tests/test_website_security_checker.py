import pytest

from backend.website_testing.security_checker import SecurityChecker


def analyze(headers=None, html="", url="https://example.com"):

    return SecurityChecker().analyze(
        url,
        headers or {},
        html
    )


def issue_types(result):

    return {
        issue["type"]
        for issue in result["issues"]
    }


@pytest.mark.parametrize("expected", [
    "missing_csp",
    "missing_or_inactive_hsts",
    "missing_frame_protection",
    "missing_nosniff",
    "missing_referrer_policy",
    "missing_permissions_policy"
])
def test_missing_headers(expected):

    assert expected in issue_types(analyze())


def test_http_url():

    result = analyze(url="http://example.com")

    assert "https_not_used" in issue_types(result)


def test_hsts_disabled():

    result = analyze({
        "Strict-Transport-Security": "max-age=0"
    })

    assert "missing_or_inactive_hsts" in issue_types(result)


def test_frame_ancestors():

    result = analyze({
        "Content-Security-Policy": "frame-ancestors 'none'"
    })

    assert "missing_frame_protection" not in issue_types(result)


def test_frame_options():

    result = analyze({
        "X-Frame-Options": "DENY"
    })

    assert "missing_frame_protection" not in issue_types(result)


def test_server_information():

    result = analyze({
        "Server": "Test Server"
    })

    assert "server_information_exposed" in issue_types(result)


def test_mixed_content():

    result = analyze(
        html='<script src="http://example.com/app.js"></script>'
    )

    assert result["summary"]["mixed_content_count"] == 1


def test_secure_resource():

    result = analyze(
        html='<img src="https://example.com/logo.png">'
    )

    assert result["summary"]["mixed_content_count"] == 0


def test_relative_resource():

    result = analyze(
        html='<img src="/logo.png">'
    )

    assert result["summary"]["mixed_content_count"] == 0


def test_normal_http_link():

    result = analyze(
        html='<a href="http://example.com">Website</a>'
    )

    assert result["summary"]["mixed_content_count"] == 0


def test_complete_security_headers():

    result = analyze({
        "Content-Security-Policy":
            "default-src 'self'; frame-ancestors 'none'",
        "Strict-Transport-Security":
            "max-age=31536000",
        "X-Frame-Options": "DENY",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=()"
    })

    assert result["summary"]["total_findings"] == 0

    assert result["security_verified"] is False


def test_report_only_csp():

    result = analyze({
        "Content-Security-Policy-Report-Only":
            "default-src 'self'"
    })

    assert "missing_csp" in issue_types(result)
