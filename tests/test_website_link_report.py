import pytest

from website_testing.link_report import attach_link_results


@pytest.mark.parametrize(
    "code,method,category",
    [
        (200, "HEAD", "working"),
        (404, "GET", "broken"),
        (404, "HEAD", "unverified"),
        (410, "GET", "broken"),
        (403, "HEAD", "restricted"),
        (301, "HEAD", "redirects"),
        (500, "HEAD", "server_errors"),
        (429, "HEAD", "rate_limited"),
        (None, None, "unverified")
    ]
)
def test_link_classification(code, method, category):

    report = {
        "website_url": "https://example.com/",
        "modules": {
            "links": {"issues": []}
        }
    }

    attach_link_results(report, [{
        "url": "https://example.com/test",
        "status_code": code,
        "verification_method": method
    }])

    result = report["modules"]["links"]

    assert result["verification_summary"][category] == 1

    assert result["checked_links"][0]["result"] == category

    expected = int(category in ("broken", "server_errors"))

    assert len(result["issues"]) == expected
