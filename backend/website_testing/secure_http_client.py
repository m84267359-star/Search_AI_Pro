import http.client
import socket
import ssl
import ipaddress

from time import monotonic
from urllib.parse import urlsplit, quote

from .network_guard import NetworkGuard
from .url_validator import is_public_ip


class SecureHTTPClient:

    def __init__(self, guard, timeout=10):
        self.guard = guard
        self.timeout = timeout

    def request(self, url, method="GET", *, include_html=False, https_only=False):

        method = method.upper()

        target = self.guard.validate_request(
            url, method
        )

        start = monotonic()

        hostname = target["hostname"]
        address = target["ip_addresses"][0]
        port = target["port"]

        if not is_public_ip(address):
            raise ValueError("Unsafe destination blocked.")

        if include_html or https_only:
            ip = ipaddress.ip_address(address)

            if ip.version != 4 or not ip.is_global or ip.is_multicast:
                raise ValueError("Unsupported destination.")

            if target["scheme"] != "https" or port != 443:
                raise ValueError("HTTPS is required.")

        parsed = urlsplit(target["url"])

        path = quote(
            parsed.path or "/",
            safe="/%:@!$&'()*+,;=-._~"
        )

        if parsed.query:
            path += "?" + quote(
                parsed.query,
                safe="/%?:@!$&'()*+,;=-._~"
            )

        remaining = (
            self.guard.timeout_seconds
            - (monotonic() - self.guard.started_at)
        )

        if remaining <= 0:
            raise TimeoutError("Testing time limit exceeded.")

        timeout = min(self.timeout, remaining)

        connection = http.client.HTTPConnection(
            hostname,
            port,
            timeout=timeout
        )

        sock = None

        try:
            ip = ipaddress.ip_address(address)

            family = (
                socket.AF_INET6
                if ip.version == 6
                else socket.AF_INET
            )

            sock = socket.socket(
                family,
                socket.SOCK_STREAM
            )

            sock.settimeout(timeout)
            sock.connect((address, port))

            if target["scheme"] == "https":

                context = ssl.create_default_context()

                sock = context.wrap_socket(
                    sock,
                    server_hostname=hostname
                )

            connection.sock = sock

            connection.auto_open = 0

            connection.request(
                method,
                path,
                headers={
                    "Host": hostname,
                    "User-Agent": "Agentic-Nexus-Website-Audit/1.0",
                    "Accept-Encoding": "identity",
                    "Connection": "close"
                }
            )

            response = connection.getresponse()

            result = {
                "url": target["url"],
                "status_code": response.status,
                "reason": response.reason,
                "redirect_location": response.getheader(
                    "Location"
                ),
                "content_type": response.getheader(
                    "Content-Type"
                ),
                "response_time_ms": round(
                    (monotonic() - start) * 1000,
                    2
                )
            }

            # BOUNDED_HTML_FETCH_V1
            try:
                if include_html and response.status not in (
                    301, 302, 303, 307, 308
                ):
                    # HTTP_PERFORMANCE_METRICS_V1

                    download_start = monotonic()

                    result.update(
                        self.read_html_response(response)
                    )

                    result["html_download_time_ms"] = round(
                        (monotonic() - download_start) * 1000,
                        2
                    )

                    result["http_total_time_ms"] = round(
                        (monotonic() - start) * 1000,
                        2
                    )
            finally:
                response.close()

            return result

        finally:
            connection.close()

            if sock is not None:
                sock.close()


    @staticmethod
    def read_html_response(response):

        max_bytes = 1024 * 1024

        if response.status != 200:
            raise ValueError("Website did not return HTTP 200.")

        content_type = response.getheader("Content-Type", "")

        if content_type.split(";")[0].strip().lower() not in (
            "text/html", "application/xhtml+xml"
        ):
            raise ValueError("Response is not HTML.")

        encoding = response.getheader("Content-Encoding", "identity")

        if encoding.strip().lower() not in ("", "identity"):
            raise ValueError("Unsupported response encoding.")

        length = response.getheader("Content-Length")

        if length is not None:
            if not length.isdigit() or int(length) > max_bytes:
                raise ValueError("Website HTML size limit exceeded.")

        body = response.read(max_bytes + 1)

        if len(body) > max_bytes:
            raise ValueError("Website HTML size limit exceeded.")

        charset = response.headers.get_content_charset() or "utf-8"

        if charset.lower() not in (
            "utf-8", "utf8", "ascii", "iso-8859-1",
            "latin-1", "windows-1252"
        ):
            raise ValueError("Unsupported character encoding.")

        html = body.decode(charset, errors="replace")

        if len(html.encode("utf-8")) > max_bytes:
            raise ValueError("Decoded HTML size limit exceeded.")

        allowed_headers = {
            "content-type",
            "content-security-policy",
            "strict-transport-security",
            "x-frame-options",
            "x-content-type-options",
            "referrer-policy",
            "permissions-policy",
            "server",
            "x-powered-by"
        }

        headers = {
            name.lower(): value[:8192]
            for name, value in response.getheaders()
            if name.lower() in allowed_headers
        }

        return {
            "html": html,
            "headers": headers,
            "html_bytes": len(body)
        }
