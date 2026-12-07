import socket
from unittest.mock import patch

import pytest

from backend.website_testing.url_validator import (
    validate_url,
    URLValidationError
)


def dns_record(address):
    family = socket.AF_INET6 if ":" in address else socket.AF_INET

    return (
        family,
        socket.SOCK_STREAM,
        6,
        "",
        (address, 443)
    )


def test_valid_public_domain():
    with patch(
        "socket.getaddrinfo",
        return_value=[dns_record("93.184.216.34")]
    ):
        result = validate_url("https://example.com")

    assert result["valid"] is True
    assert result["hostname"] == "example.com"


def test_automatic_https():
    with patch(
        "socket.getaddrinfo",
        return_value=[dns_record("93.184.216.34")]
    ):
        result = validate_url("example.com")

    assert result["url"] == "https://example.com/"


@pytest.mark.parametrize("url", [
    "",
    "http://localhost",
    "http://127.0.0.1",
    "http://192.168.1.1",
    "http://10.0.0.1",
    "http://169.254.169.254",
    "http://[::1]",
    "ftp://example.com",
    "file:///etc/passwd",
    "https://example.local",
    "https://example.com:8080",
    "https://user:password@example.com"
])
def test_invalid_urls(url):
    with pytest.raises(URLValidationError):
        validate_url(url)


@pytest.mark.parametrize("address", [
    "127.0.0.1",
    "192.168.1.1",
    "10.0.0.1",
    "169.254.169.254",
    "::1",
    "fc00::1",
    "fe80::1"
])
def test_unsafe_dns_addresses(address):
    with patch(
        "socket.getaddrinfo",
        return_value=[dns_record(address)]
    ):
        with pytest.raises(URLValidationError):
            validate_url("https://example.com")


def test_mixed_public_and_private_dns():
    with patch(
        "socket.getaddrinfo",
        return_value=[
            dns_record("93.184.216.34"),
            dns_record("192.168.1.1")
        ]
    ):
        with pytest.raises(URLValidationError):
            validate_url("https://example.com")


def test_dns_failure():
    with patch(
        "socket.getaddrinfo",
        side_effect=socket.gaierror("DNS failed")
    ):
        with pytest.raises(URLValidationError):
            validate_url("https://example.com")
