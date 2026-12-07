import pytest

from backend.website_testing.link_checker import LinkChecker


def test_internal_links():

    checker = LinkChecker()

    result = checker.extract_links(
        '<a href="/about">About</a>',
        "https://example.com"
    )

    assert result["internal_count"] == 1


def test_external_links():

    checker = LinkChecker()

    result = checker.extract_links(
        '<a href="https://other-example.com">External</a>',
        "https://example.com"
    )

    assert result["external_count"] == 1


def test_duplicate_links():

    checker = LinkChecker()

    result = checker.extract_links(
        '<a href="/about">About</a>'
        '<a href="/about">Duplicate</a>',
        "https://example.com"
    )

    assert result["internal_count"] == 1


def test_unsupported_links():

    checker = LinkChecker()

    result = checker.extract_links(
        '<a href="mailto:test@example.com">Email</a>'
        '<a href="javascript:void(0)">Button</a>',
        "https://example.com"
    )

    assert result["internal_count"] == 0
    assert result["skipped"] == 2


def test_fragment_removal():

    checker = LinkChecker()

    result = checker.extract_links(
        '<a href="/about#section">About</a>',
        "https://example.com"
    )

    assert result["internal_links"][0]["url"] == (
        "https://example.com/about"
    )


def test_link_limit():

    checker = LinkChecker(max_links=2)

    html = "".join(
        f'<a href="/page{i}">Page {i}</a>'
        for i in range(10)
    )

    result = checker.extract_links(
        html,
        "https://example.com"
    )

    assert result["internal_count"] == 2


@pytest.mark.parametrize("status, expected", [
    (200, "working"),
    (301, "redirect"),
    (302, "redirect"),
    (403, "access_restricted"),
    (404, "broken"),
    (410, "broken"),
    (429, "rate_limited"),
    (500, "server_error"),
    (503, "server_error")
])
def test_status_classification(status, expected):

    assert LinkChecker.classify_status(status) == expected


def test_summary():

    checker = LinkChecker()

    result = checker.summarize([
        {"status_code": 200},
        {"status_code": 404},
        {"status_code": 500},
        {"status_code": 301}
    ])

    assert result["total"] == 4
    assert result["working"] == 1
    assert result["broken"] == 1
    assert result["server_error"] == 1
    assert result["redirect"] == 1


def test_different_origin():

    checker = LinkChecker()

    result = checker.extract_links(
        '<a href="http://example.com/about">HTTP</a>'
        '<a href="https://example.com:8080">Port</a>',
        "https://example.com"
    )

    assert result["internal_count"] == 0
    assert result["external_count"] == 2
