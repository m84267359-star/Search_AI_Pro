from time import monotonic
from urllib.parse import urljoin

from .url_validator import (
    validate_url,
    URLValidationError
)


class NetworkSecurityError(ValueError):
    """Raised when a request violates the network policy."""


class NetworkGuard:

    def __init__(
        self,
        target_url,
        max_requests=50,
        max_redirects=5,
        timeout_seconds=60
    ):
        self.target = validate_url(target_url)

        self.max_requests = max_requests
        self.max_redirects = max_redirects
        self.timeout_seconds = timeout_seconds

        self.request_count = 0
        self.redirect_count = 0

        self.started_at = monotonic()

        self.approved_addresses = {
            self.target["hostname"]: set(
                self.target["ip_addresses"]
            )
        }

    def check_time_limit(self):

        elapsed = monotonic() - self.started_at

        if elapsed >= self.timeout_seconds:
            raise NetworkSecurityError(
                "Website testing time limit exceeded."
            )

    def validate_request(self, url, method="GET"):

        self.check_time_limit()

        if method.upper() not in ("GET", "HEAD"):
            raise NetworkSecurityError(
                "Only read-only HTTP methods are allowed."
            )

        if self.request_count >= self.max_requests:
            raise NetworkSecurityError(
                "Maximum request limit exceeded."
            )

        try:
            result = validate_url(url)

        except URLValidationError as exc:
            raise NetworkSecurityError(str(exc)) from exc

        hostname = result["hostname"]

        if hostname != self.target["hostname"]:
            raise NetworkSecurityError(
                "Requests outside the target domain are blocked."
            )

        if (
            self.target["scheme"] == "https"
            and result["scheme"] != "https"
        ):
            raise NetworkSecurityError(
                "HTTPS downgrade is not allowed."
            )

        addresses = set(result["ip_addresses"])

        approved = self.approved_addresses[hostname]

        if addresses != approved:
            raise NetworkSecurityError(
                "DNS address change detected."
            )

        self.request_count += 1

        return result

    def validate_redirect(self, current_url, location):

        self.check_time_limit()

        if self.redirect_count >= self.max_redirects:
            raise NetworkSecurityError(
                "Maximum redirect limit exceeded."
            )

        if not location or not isinstance(location, str):
            raise NetworkSecurityError(
                "Invalid redirect destination."
            )

        target_url = urljoin(current_url, location)

        result = self.validate_request(target_url)

        self.redirect_count += 1

        return result

    def get_statistics(self):

        return {
            "target": self.target["url"],
            "requests": self.request_count,
            "redirects": self.redirect_count,
            "max_requests": self.max_requests,
            "max_redirects": self.max_redirects,
            "elapsed_seconds": round(
                monotonic() - self.started_at, 2
            )
        }
