import pytest

from website_testing import html_fetcher as module


def mock_responses(monkeypatch, responses):

    calls = []

    class FakeGuard:
        def __init__(self, *args, **kwargs):
            pass

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def request(self, url, **kwargs):
            calls.append(url)
            return responses.pop(0)

    monkeypatch.setattr(module, "NetworkGuard", FakeGuard)
    monkeypatch.setattr(module, "SecureHTTPClient", FakeClient)

    return calls


def test_same_domain_redirect(monkeypatch):

    calls = mock_responses(monkeypatch, [
        {
            "status_code": 302,
            "redirect_location": "/about"
        },
        {
            "status_code": 200,
            "html": "<html>Success</html>"
        }
    ])

    result = module.fetch_public_page("https://example.com/")

    assert result["redirect_count"] == 1

    assert calls == [
        "https://example.com/",
        "https://example.com/about"
    ]


@pytest.mark.parametrize("location", [
    "https://another.example/",
    "http://example.com/",
    "https://127.0.0.1/",
    "https://localhost/",
    "/page?token=123"
])
def test_unsafe_redirect(monkeypatch, location):

    calls = mock_responses(monkeypatch, [
        {
            "status_code": 302,
            "redirect_location": location
        }
    ])

    with pytest.raises(ValueError):
        module.fetch_public_page("https://example.com/")

    assert len(calls) == 1


def test_redirect_loop(monkeypatch):

    mock_responses(monkeypatch, [
        {
            "status_code": 302,
            "redirect_location": "/"
        }
    ])

    with pytest.raises(ValueError, match="loop"):
        module.fetch_public_page("https://example.com/")


def test_redirect_limit(monkeypatch):

    mock_responses(monkeypatch, [
        {
            "status_code": 302,
            "redirect_location": f"/page{i}"
        }
        for i in range(4)
    ])

    with pytest.raises(ValueError, match="Too many"):
        module.fetch_public_page("https://example.com/")
