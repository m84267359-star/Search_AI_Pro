import json
import sys

from urllib.parse import urlsplit

from .html_fetcher import fetch_public_page, normalize_url
from .network_guard import NetworkGuard
from .secure_http_client import SecureHTTPClient
from .link_checker import LinkChecker, select_probe_links


class SafeLinkClient:

    def __init__(self, base_url):

        self.hostname = urlsplit(base_url).hostname
        self.observations = []

        self.guard = NetworkGuard(
            base_url,
            max_requests=12,
            max_redirects=0,
            timeout_seconds=15
        )

        self.client = SecureHTTPClient(
            self.guard,
            timeout=3
        )

    # LINK_EVIDENCE_V1

    def request(self, url, method="HEAD"):

        if len(self.observations) >= 6:
            raise ValueError("Link testing limit reached.")

        if (
            not isinstance(url, str)
            or len(url) > 2048
            or any(c.isspace() or ord(c) < 32 for c in url)
            or chr(92) in url
        ):
            raise ValueError("Unsupported link.")

        url = normalize_url(url)

        path = urlsplit(url).path.lower()

        if any(word in path for word in (
            "logout", "signout", "delete",
            "remove", "unsubscribe", "admin"
        )):
            raise ValueError("Sensitive link skipped.")

        try:
            result = self._request(url, method)

        except Exception as exc:
            # NEXUS_LINK_FAILURE_REASON_V1
            import ssl

            if isinstance(exc, ssl.SSLError):
                reason = "tls_error"
            elif isinstance(exc, TimeoutError):
                reason = "timeout"
            elif isinstance(exc, OSError):
                reason = "network_error"
            elif isinstance(exc, ValueError):
                reason = "policy_or_validation_error"
            else:
                reason = "request_failed"

            self.observations.append({
                "url": url,
                "status_code": None,
                "verification_method": None,
                "failure_reason": reason
            })
            raise

        self.observations.append({
            "url": url,
            "status_code": result["status_code"],
            "verification_method": result["verification_method"]
        })

        return result

    def _request(self, url, method="HEAD"):

        url = normalize_url(url)

        if urlsplit(url).hostname != self.hostname:
            raise ValueError("External link testing blocked.")

        result = self.client.request(
            url,
            method="HEAD",
            https_only=True
        )

        if result["status_code"] in (404, 405, 410, 501):

            result = self.client.request(
                url,
                method="GET",
                https_only=True
            )

            result["verification_method"] = "GET"

        else:
            result["verification_method"] = "HEAD"

        return result


def check_page_links(url):

    page = fetch_public_page(url)

    # LINK_SELECTION_WORKER_V2

    selection = select_probe_links(
        page["html"],
        page["url"]
    )

    client = SafeLinkClient(page["url"])

    for link_url in selection["urls"]:

        try:

            result = client.request(
                link_url,
                method="HEAD"
            )

            if result["status_code"] == 429:
                break

        except (OSError, ValueError, TimeoutError):
            break

    return {
        "website_url": page["url"],
        "page": page,
        "observations": client.observations,
        "network_statistics": client.guard.get_statistics()
    }


if __name__ == "__main__":

    try:

        data = json.loads(sys.stdin.read(8192))

        result = check_page_links(data["url"])

        print(json.dumps(result, ensure_ascii=True))

    except Exception as exc:

        print(
            type(exc).__name__ + ": Link testing failed.",
            file=sys.stderr
        )

        raise SystemExit(1) from None
