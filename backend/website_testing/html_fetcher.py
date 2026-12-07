import json
import os
import subprocess
import sys

from pathlib import Path
from urllib.parse import urlsplit, urljoin

from .network_guard import NetworkGuard
from .secure_http_client import SecureHTTPClient


class HTMLFetchError(ValueError):
    pass


def normalize_url(url):

    parsed = urlsplit(url)

    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.port not in (None, 443)
    ):
        raise HTMLFetchError("Only approved HTTPS URLs are supported.")

    return parsed._replace(
        netloc=parsed.hostname.lower(),
        path=parsed.path or "/",
        fragment=""
    ).geturl()


def fetch_html(url):

    url = normalize_url(url)

    approved = {
        normalize_url(value.strip())
        for value in os.getenv(
            "NEXUS_WEBSITE_FETCH_URLS", ""
        ).split(",")
        if value.strip()
    }

    if url not in approved:
        raise HTMLFetchError(
            "Automatic fetching is not enabled for this URL."
        )

    backend = Path(__file__).resolve().parents[1]

    environment = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in {
            "SYSTEMROOT", "WINDIR", "PATH",
            "TEMP", "TMP", "HOME", "USERPROFILE"
        }
    }

    environment["PYTHONIOENCODING"] = "utf-8"

    try:

        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "website_testing.html_fetcher"
            ],
            input=json.dumps({"url": url}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=str(backend),
            env=environment,
            timeout=25,
            check=False
        )

    except subprocess.TimeoutExpired:
        raise HTMLFetchError("Website fetching timed out.") from None

    if completed.returncode != 0:
        raise HTMLFetchError(
            "Website fetching failed or was blocked."
        )

    return json.loads(completed.stdout)


def fetch_public_page(url):

    url = normalize_url(url)

    original_host = urlsplit(url).hostname
    visited = set()

    guard = NetworkGuard(
        url,
        max_requests=4,
        max_redirects=3,
        timeout_seconds=25
    )

    client = SecureHTTPClient(guard, timeout=10)

    for redirect_count in range(4):

        if url in visited:
            raise HTMLFetchError("Redirect loop detected.")

        visited.add(url)

        result = client.request(
            url,
            include_html=True
        )

        if result["status_code"] == 200:
            result["redirect_count"] = redirect_count
            return result

        if result["status_code"] not in (
            301, 302, 303, 307, 308
        ):
            raise HTMLFetchError("Unsupported HTTP response.")

        if redirect_count >= 3:
            raise HTMLFetchError("Too many redirects.")

        location = result.get("redirect_location")

        if (
            not isinstance(location, str)
            or not location
            or len(location) > 2048
            or any(c.isspace() or ord(c) < 32 for c in location)
            or chr(92) in location
        ):
            raise HTMLFetchError("Invalid redirect.")

        destination = normalize_url(
            urljoin(url, location)
        )

        if urlsplit(destination).hostname != original_host:
            raise HTMLFetchError(
                "Cross-domain redirect blocked."
            )

        url = destination

    raise HTMLFetchError("Website fetching failed.")


def worker():

    data = json.loads(sys.stdin.read(8192))

    result = fetch_public_page(data["url"])

    print(json.dumps(result))


if __name__ == "__main__":

    try:
        worker()

    except Exception:
        raise SystemExit(1) from None
