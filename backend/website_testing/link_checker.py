from urllib.parse import (
    urljoin,
    urlsplit,
    urldefrag
)

from bs4 import BeautifulSoup


class LinkChecker:

    def __init__(self, max_links=20):
        self.max_links = max(1, min(max_links, 20))

    def extract_links(self, html, base_url):

        soup = BeautifulSoup(html, "html.parser")

        base = urlsplit(base_url)

        internal = []
        external = []
        seen = set()
        skipped = 0

        for element in soup.find_all(
            "a", href=True, limit=500
        ):

            href = element["href"].strip()

            if not href or href.startswith("#"):
                skipped += 1
                continue

            try:
                url = urljoin(base_url, href)
                url, _ = urldefrag(url)
                parsed = urlsplit(url)

                if parsed.scheme not in ("http", "https"):
                    skipped += 1
                    continue

                if (
                    parsed.username is not None
                    or parsed.password is not None
                    or not parsed.hostname
                ):
                    skipped += 1
                    continue

                port = parsed.port or (
                    443 if parsed.scheme == "https" else 80
                )

                base_port = base.port or (
                    443 if base.scheme == "https" else 80
                )

            except ValueError:
                skipped += 1
                continue

            if url in seen:
                continue

            seen.add(url)

            item = {
                "url": url,
                "text": element.get_text(
                    " ", strip=True
                )[:200]
            }

            if (
                parsed.hostname == base.hostname
                and parsed.scheme == base.scheme
                and port == base_port
            ):
                if len(internal) < self.max_links:
                    internal.append(item)

            else:
                if len(external) < 50:
                    external.append(item)

        return {
            "internal_links": internal,
            "external_links": external,
            "internal_count": len(internal),
            "external_count": len(external),
            "skipped": skipped
        }

    @staticmethod
    def classify_status(status):

        if 200 <= status < 300:
            return "working"

        if 300 <= status < 400:
            return "redirect"

        if status in (404, 410):
            return "broken"

        if status in (401, 403):
            return "access_restricted"

        if status == 429:
            return "rate_limited"

        if 500 <= status < 600:
            return "server_error"

        return "needs_review"

    def summarize(self, results):

        summary = {
            "total": len(results),
            "working": 0,
            "broken": 0,
            "redirect": 0,
            "access_restricted": 0,
            "rate_limited": 0,
            "server_error": 0,
            "needs_review": 0
        }

        for result in results:

            status = result.get("status_code")

            if not isinstance(status, int):
                category = "needs_review"
            else:
                category = self.classify_status(status)

            summary[category] += 1

        return summary


    def check_links(self, html, base_url, client):

        extracted = self.extract_links(
            html,
            base_url
        )

        results = []

        for link in extracted["internal_links"]:

            try:
                response = client.request(
                    link["url"],
                    method="HEAD"
                )

                status = response["status_code"]

                results.append({
                    "url": link["url"],
                    "text": link["text"],
                    "status_code": status,
                    "category": self.classify_status(status),
                    "response_time_ms": response.get(
                        "response_time_ms"
                    ),
                    "redirect_location": response.get(
                        "redirect_location"
                    )
                })

                if status == 429:
                    break

            except (OSError, ValueError, TimeoutError):
                results.append({
                    "url": link["url"],
                    "text": link["text"],
                    "status_code": None,
                    "category": "needs_review",
                    "error": "Request failed or blocked by policy"
                })

                break

        return {
            "summary": self.summarize(results),
            "results": results,
            "external_links": extracted["external_links"],
            "unchecked_internal_count": (
                extracted["internal_count"] - len(results)
            )
        }


# SAFE_LINK_SELECTION_V2

def select_probe_links(html, base_url):

    from collections import Counter
    from urllib.parse import unquote

    soup = BeautifulSoup(html, "html.parser")
    base = urlsplit(base_url)

    anchors = soup.find_all("a", href=True, limit=501)

    truncated = len(anchors) > 500
    anchors = anchors[:500]

    eligible = []
    excluded = Counter()
    seen = set()

    for element in anchors:

        href = element["href"].strip()

        if not href or href.startswith("#"):

            excluded["empty_or_fragment"] += 1
            continue

        if (
            len(href) > 2048
            or any(c.isspace() or ord(c) < 32 for c in href)
            or chr(92) in href
        ):

            excluded["unsupported_url"] += 1
            continue

        try:

            url = urljoin(base_url, href)
            parsed = urlsplit(url)

            if parsed.scheme not in ("http", "https"):

                excluded["unsupported_scheme"] += 1
                continue

            if (
                parsed.username is not None
                or parsed.password is not None
            ):

                excluded["credentials_not_allowed"] += 1
                continue

            if parsed.hostname != base.hostname:

                excluded["external_host"] += 1
                continue

            if (
                parsed.scheme != "https"
                or parsed.port not in (None, 443)
            ):

                excluded["unsupported_protocol_or_port"] += 1
                continue

            if parsed.query:

                excluded["query_parameters"] += 1
                continue

            path = parsed.path or "/"

            decoded_path = unquote(path).lower()

            if any(word in decoded_path for word in (
                "logout", "signout", "delete", "remove",
                "unsubscribe", "admin"
            )):

                excluded["sensitive_path"] += 1
                continue

            url = parsed._replace(
                netloc=parsed.hostname,
                path=path,
                fragment=""
            ).geturl()

            if len(url) > 2048:

                excluded["unsupported_url"] += 1
                continue

            if url in seen:

                excluded["duplicate"] += 1
                continue

            seen.add(url)
            eligible.append(url)

        except ValueError:

            excluded["invalid_url"] += 1

    return {
        "discovered": len(anchors),
        "eligible": len(eligible),
        "excluded": sum(excluded.values()),
        "exclusion_reasons": dict(excluded),
        "selected": min(len(eligible), 6),
        "scan_truncated": truncated,
        "urls": eligible[:6]
    }
