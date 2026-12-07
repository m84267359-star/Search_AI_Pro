import socket
from unittest.mock import patch

import pytest

from backend.website_testing.network_guard import (
    NetworkGuard,
    NetworkSecurityError
)


def dns_record(address):
    return (
        socket.AF_INET,
        socket.SOCK_STREAM,
        6,
        "",
        (address, 443)
    )


@pytest.fixture
def guard():

    with patch(
        "socket.getaddrinfo",
        return_value=[dns_record("93.184.216.34")]
    ):
        yield NetworkGuard("https://example.com")


def test_valid_request(guard):

    result = guard.validate_request(
        "https://example.com/about"
    )

    assert result["valid"] is True
    assert guard.request_count == 1


def test_head_request(guard):

    result = guard.validate_request(
        "https://example.com",
        method="HEAD"
    )

    assert result["valid"] is True


@pytest.mark.parametrize("method", [
    "POST", "PUT", "DELETE", "PATCH"
])
def test_unsafe_methods(guard, method):

    with pytest.raises(NetworkSecurityError):
        guard.validate_request(
            "https://example.com",
            method=method
        )


def test_private_destination(guard):

    with pytest.raises(NetworkSecurityError):
        guard.validate_request(
            "http://127.0.0.1"
        )


def test_external_domain(guard):

    with pytest.raises(NetworkSecurityError):
        guard.validate_request(
            "https://another-example.com"
        )


def test_https_downgrade(guard):

    with pytest.raises(NetworkSecurityError):
        guard.validate_request(
            "http://example.com"
        )


def test_valid_redirect(guard):

    result = guard.validate_redirect(
        "https://example.com",
        "/about"
    )

    assert result["url"] == "https://example.com/about"
    assert guard.redirect_count == 1


def test_unsafe_redirect(guard):

    with pytest.raises(NetworkSecurityError):
        guard.validate_redirect(
            "https://example.com",
            "http://127.0.0.1"
        )


def test_dns_change(guard):

    with patch(
        "socket.getaddrinfo",
        return_value=[dns_record("8.8.8.8")]
    ):
        with pytest.raises(NetworkSecurityError):
            guard.validate_request(
                "https://example.com"
            )


def test_request_limit(guard):

    guard.max_requests = 1

    guard.validate_request("https://example.com")

    with pytest.raises(NetworkSecurityError):
        guard.validate_request(
            "https://example.com/about"
        )


def test_redirect_limit(guard):

    guard.max_redirects = 1

    guard.validate_redirect(
        "https://example.com",
        "/about"
    )

    with pytest.raises(NetworkSecurityError):
        guard.validate_redirect(
            "https://example.com/about",
            "/contact"
        )


def test_timeout(guard):

    guard.started_at -= 120

    with pytest.raises(NetworkSecurityError):
        guard.validate_request(
            "https://example.com"
        )


def test_statistics(guard):

    guard.validate_request("https://example.com")

    stats = guard.get_statistics()

    assert stats["requests"] == 1
    assert stats["redirects"] == 0
    assert stats["max_requests"] == 50
