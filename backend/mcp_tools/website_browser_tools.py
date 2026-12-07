import math

from urllib.parse import urlsplit


TOOL_NAMES = {
    "check_broken_links",
    "check_page_errors",
    "check_responsive_layout",
    "capture_website_screenshot"
}

DEVICES = {
    "desktop": (1440, 900),
    "tablet": (768, 1024),
    "mobile": (390, 844)
}


def validate_device(device):

    if device not in DEVICES:
        raise ValueError("Invalid device.")

    return device


def clean_text(value, limit=300):

    if not isinstance(value, str):
        raise ValueError("Expected text.")

    return "".join(
        c for c in value if c.isprintable()
    )[:limit]


def check_broken_links(observations: list[dict]) -> dict:
    """Classify supplied HTTP link observations without network requests."""

    validate_browser_tool_args("check_broken_links", locals())

    if not isinstance(observations, list) or len(observations) > 20:
        raise ValueError("Maximum 20 link observations.")

    results = []

    summary = {
        "working": 0,
        "broken": 0,
        "redirect": 0,
        "restricted": 0,
        "server_error": 0,
        "rate_limited": 0,
        "unverified": 0
    }

    for item in observations:

        if not isinstance(item, dict):
            raise ValueError("Invalid observation.")

        url = clean_text(item.get("url", ""), 2048)
        status = item.get("status_code")
        method = item.get("method", "HEAD")

        if status is not None and (
            type(status) is not int or not 100 <= status <= 599
        ):
            raise ValueError("Invalid HTTP status.")

        if method not in ("GET", "HEAD"):
            raise ValueError("Invalid HTTP method.")

        if status is None:
            result = "unverified"

        elif 200 <= status <= 299:
            result = "working"

        elif 300 <= status <= 399:
            result = "redirect"

        elif status in (401, 403):
            result = "restricted"

        elif status in (404, 410) and method == "GET":
            result = "broken"

        elif status == 429:
            result = "rate_limited"

        elif 500 <= status <= 599:
            result = "server_error"

        else:
            result = "unverified"

        summary[result] += 1

        results.append({
            "url": url,
            "status_code": status,
            "method": method,
            "result": result
        })

    return {
        "mode": "supplied_observations",
        "live_tested": False,
        "summary": summary,
        "results": results
    }


def check_page_errors(
    javascript_errors: list[str],
    console_errors: list[str],
    network_errors: list[str]
) -> dict:
    """Analyze supplied browser errors without launching a browser."""

    validate_browser_tool_args("check_page_errors", locals())

    findings = []

    groups = {
        "javascript_error": javascript_errors,
        "console_error": console_errors,
        "network_error": network_errors
    }

    for category, errors in groups.items():

        if not isinstance(errors, list) or len(errors) > 20:
            raise ValueError("Maximum 20 errors per category.")

        for error in errors:

            message = clean_text(error)

            findings.append({
                "type": category,
                "severity": (
                    "info" if category == "network_error"
                    else "medium"
                ),
                "message": message
            })

    return {
        "mode": "supplied_browser_errors",
        "live_tested": False,
        "total_errors": len(findings),
        "javascript_errors": len(javascript_errors),
        "console_errors": len(console_errors),
        "network_errors": len(network_errors),
        "findings": findings
    }


def check_responsive_layout(
    device: str,
    viewport_width: int,
    document_width: int
) -> dict:
    """Analyze supplied viewport and document width measurements."""

    validate_browser_tool_args("check_responsive_layout", locals())

    validate_device(device)

    for value in (viewport_width, document_width):

        if type(value) is not int or not 1 <= value <= 100000:
            raise ValueError("Invalid width measurement.")

    overflow = document_width > viewport_width + 2

    return {
        "mode": "supplied_layout_measurements",
        "live_tested": False,
        "device": device,
        "viewport_width": viewport_width,
        "document_width": document_width,
        "horizontal_overflow": overflow,
        "overflow_pixels": max(
            0, document_width - viewport_width
        ),
        "status": "issue_detected" if overflow else "no_overflow",
        "recommendation": (
            "Review responsive CSS and fixed-width elements."
            if overflow else
            "No horizontal overflow detected in supplied measurements."
        )
    }


def capture_website_screenshot(
    url: str,
    device: str = "desktop"
) -> dict:
    """Prepare a screenshot request. Live capture requires isolated worker."""

    validate_browser_tool_args("capture_website_screenshot", locals())

    validate_device(device)

    if (
        not isinstance(url, str)
        or len(url) > 2048
        or any(c.isspace() or ord(c) < 32 for c in url)
        or chr(92) in url
    ):
        raise ValueError("Invalid website URL.")

    parsed = urlsplit(url)

    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Unsupported website URL.")

    width, height = DEVICES[device]

    return {
        "status": "worker_not_enabled",
        "live_tested": False,
        "captured": False,
        "device": device,
        "width": width,
        "height": height,
        "message": "Live screenshot capture requires the isolated browser worker."
    }


def register_website_browser_tools(mcp):

    mcp.tool()(check_broken_links)
    mcp.tool()(check_page_errors)
    mcp.tool()(check_responsive_layout)
    mcp.tool()(capture_website_screenshot)


# WEBSITE_BROWSER_VALIDATION_V1

def validate_browser_tool_args(name, args):

    schemas = {
        "check_broken_links": (
            {"observations"}, set()
        ),
        "check_page_errors": (
            {
                "javascript_errors",
                "console_errors",
                "network_errors"
            },
            set()
        ),
        "check_responsive_layout": (
            {
                "device",
                "viewport_width",
                "document_width"
            },
            set()
        ),
        "capture_website_screenshot": (
            {"url"}, {"device"}
        )
    }

    if name not in schemas or not isinstance(args, dict):
        raise ValueError("Invalid browser tool.")

    required, optional = schemas[name]

    if not required.issubset(args):
        raise ValueError("Missing arguments.")

    if set(args) - required - optional:
        raise ValueError("Unknown arguments.")

    if "device" in args:

        device = args["device"]

        if not isinstance(device, str) or device not in DEVICES:
            raise ValueError("Invalid device.")

    if name == "check_broken_links":

        observations = args["observations"]

        if not isinstance(observations, list) or len(observations) > 20:
            raise ValueError("Invalid link observations.")

        for item in observations:

            if not isinstance(item, dict):
                raise ValueError("Invalid observation.")

            if set(item) - {"url", "status_code", "method"}:
                raise ValueError("Unknown observation field.")

            if not {"url", "status_code"}.issubset(item):
                raise ValueError("Missing observation fields.")

            url = item["url"]

            if not isinstance(url, str) or not 1 <= len(url) <= 2048:
                raise ValueError("Invalid URL.")

            parsed = urlsplit(url)

            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
            ):
                raise ValueError("Invalid URL.")

            status = item["status_code"]

            if status is not None and (
                type(status) is not int
                or not 100 <= status <= 599
            ):
                raise ValueError("Invalid HTTP status.")

            if item.get("method", "HEAD") not in ("GET", "HEAD"):
                raise ValueError("Invalid HTTP method.")

    elif name == "check_page_errors":

        for key in required:

            errors = args[key]

            if not isinstance(errors, list) or len(errors) > 20:
                raise ValueError("Invalid error list.")

            if not all(
                isinstance(error, str)
                and len(error) <= 1000
                for error in errors
            ):
                raise ValueError("Invalid error message.")

    elif name == "check_responsive_layout":

        for key in ("viewport_width", "document_width"):

            value = args[key]

            if type(value) is not int or not 1 <= value <= 100000:
                raise ValueError("Invalid width measurement.")

    elif name == "capture_website_screenshot":

        url = args["url"]

        if (
            not isinstance(url, str)
            or not 1 <= len(url) <= 2048
            or any(c.isspace() or ord(c) < 32 for c in url)
            or chr(92) in url
        ):
            raise ValueError("Invalid screenshot URL.")

        parsed = urlsplit(url)

        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 443)
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Unsupported screenshot URL.")
