from unittest.mock import Mock, patch

import pytest

from backend.website_testing.secure_http_client import SecureHTTPClient


@pytest.fixture
def guard():

    guard = Mock()

    guard.timeout_seconds = 60

    from time import monotonic
    guard.started_at = monotonic()

    guard.validate_request.return_value = {
        "valid": True,
        "url": "https://example.com/",
        "hostname": "example.com",
        "scheme": "https",
        "port": 443,
        "ip_addresses": ["93.184.216.34"]
    }

    return guard


@pytest.mark.parametrize("status", [
    200, 301, 403, 404, 429, 500, 503
])
def test_http_status(guard, status):

    with patch(
        "backend.website_testing.secure_http_client.socket.socket"
    ) as socket_mock, patch(
        "backend.website_testing.secure_http_client.ssl.create_default_context"
    ) as ssl_mock, patch(
        "backend.website_testing.secure_http_client.http.client.HTTPConnection"
    ) as connection_mock:

        connection = connection_mock.return_value

        response = connection.getresponse.return_value
        response.status = status
        response.reason = "Test response"
        response.getheader.return_value = None

        client = SecureHTTPClient(guard)

        result = client.request(
            "https://example.com/"
        )

        assert result["status_code"] == status

        socket_mock.return_value.connect.assert_called_once_with(
            ("93.184.216.34", 443)
        )

        ssl_mock.return_value.wrap_socket.assert_called_once_with(
            socket_mock.return_value,
            server_hostname="example.com"
        )

        connection.request.assert_called_once()
        connection.close.assert_called_once()
        response.close.assert_called_once()


def test_private_ip_blocked(guard):

    guard.validate_request.return_value[
        "ip_addresses"
    ] = ["127.0.0.1"]

    with patch(
        "backend.website_testing.secure_http_client.socket.socket"
    ) as socket_mock:

        client = SecureHTTPClient(guard)

        with pytest.raises(ValueError):
            client.request("https://example.com/")

        socket_mock.assert_not_called()


def test_expired_time_budget(guard):

    guard.started_at -= 120

    client = SecureHTTPClient(guard)

    with pytest.raises(TimeoutError):
        client.request("https://example.com/")


def test_redirect_not_followed(guard):

    with patch(
        "backend.website_testing.secure_http_client.socket.socket"
    ), patch(
        "backend.website_testing.secure_http_client.ssl.create_default_context"
    ), patch(
        "backend.website_testing.secure_http_client.http.client.HTTPConnection"
    ) as connection_mock:

        connection = connection_mock.return_value

        response = connection.getresponse.return_value
        response.status = 302
        response.reason = "Found"

        response.getheader.side_effect = lambda name: {
            "Location": "http://127.0.0.1",
            "Content-Type": "text/html"
        }.get(name)

        client = SecureHTTPClient(guard)

        result = client.request(
            "https://example.com/"
        )

        assert result["status_code"] == 302

        assert result["redirect_location"] == (
            "http://127.0.0.1"
        )

        connection.request.assert_called_once()


def test_connection_cleanup_on_failure(guard):

    with patch(
        "backend.website_testing.secure_http_client.socket.socket"
    ) as socket_mock, patch(
        "backend.website_testing.secure_http_client.http.client.HTTPConnection"
    ) as connection_mock:

        socket_mock.return_value.connect.side_effect = (
            TimeoutError("Connection timed out")
        )

        client = SecureHTTPClient(guard)

        with pytest.raises(TimeoutError):
            client.request("https://example.com/")

        socket_mock.return_value.close.assert_called_once()
        connection_mock.return_value.close.assert_called_once()
