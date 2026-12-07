from urllib.parse import urlsplit

from website_testing.seo_tester import SEOTester
from website_testing.accessibility_tester import AccessibilityTester
from website_testing.performance_tester import PerformanceTester
from website_testing.security_checker import SecurityChecker


MAX_HTML_BYTES = 100_000
MAX_FINDINGS = 50


def validate_html(html):

    if not isinstance(html, str) or not html.strip():
        raise ValueError("HTML content is required.")

    if len(html.encode("utf-8")) > MAX_HTML_BYTES:
        raise ValueError("HTML size limit exceeded.")


def limit_result(result):

    issues = result.get("issues", [])

    result["returned_findings"] = min(
        len(issues), MAX_FINDINGS
    )

    result["truncated"] = len(issues) > MAX_FINDINGS

    result["issues"] = issues[:MAX_FINDINGS]

    return result


def analyze_website_seo(
    html: str,
    base_url: str = "https://example.com"
) -> dict:
    """Analyze supplied HTML for SEO issues without network access."""

    validate_html(html)

    result = SEOTester().analyze(
        html,
        base_url=base_url
    )

    return limit_result(result)


def check_website_accessibility(
    html: str
) -> dict:
    """Analyze supplied HTML for basic accessibility issues."""

    validate_html(html)

    result = AccessibilityTester().analyze(html)

    return limit_result(result)


def analyze_page_performance(
    page_load_ms: float,
    dom_content_loaded_ms: float,
    resources: list[dict] | None = None
) -> dict:
    """Analyze supplied performance measurements without loading a website."""

    resources = resources or []

    if len(resources) > 100:
        raise ValueError("Maximum 100 resources allowed.")

    cleaned_resources = []

    for resource in resources:

        cleaned_resources.append({
            "name": str(
                resource.get("name", "Unknown")
            )[:200],
            "duration_ms": resource.get("duration_ms"),
            "transfer_size": resource.get("transfer_size")
        })

    metrics = {
        "page_load_ms": page_load_ms,
        "dom_content_loaded_ms": dom_content_loaded_ms,
        "resources": cleaned_resources
    }

    result = PerformanceTester().analyze_metrics(
        metrics,
        mode="supplied_metrics"
    )

    return limit_result(result)


def check_http_headers(
    url: str,
    headers: dict[str, str],
    html: str = ""
) -> dict:
    """Analyze supplied HTTP headers without making network requests."""

    parsed = urlsplit(url)

    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ValueError("Invalid website URL.")

    if len(headers) > 100:
        raise ValueError("Too many HTTP headers.")

    if sum(
        len(k) + len(v)
        for k, v in headers.items()
    ) > 32000:
        raise ValueError("Header size limit exceeded.")

    if html:
        validate_html(html)

    result = SecurityChecker().analyze(
        url,
        headers,
        html
    )

    return limit_result(result)


def register_website_tools(mcp):

    mcp.tool()(analyze_website_seo)

    mcp.tool()(check_website_accessibility)

    mcp.tool()(analyze_page_performance)

    mcp.tool()(check_http_headers)

    # WEBSITE_BROWSER_MCP_V1
    from .website_browser_tools import register_website_browser_tools
    register_website_browser_tools(mcp)


WEBSITE_TOOLS = {
    "analyze_website_seo",
    "check_website_accessibility",
    "analyze_page_performance",
    "check_http_headers"
}


# WEBSITE_VALIDATION_COMPLETE_V2

from .website_browser_tools import (
    TOOL_NAMES,
    validate_browser_tool_args
)

WEBSITE_TOOLS.update(TOOL_NAMES)


def validate_website_tool_args(name, args):

    if name in TOOL_NAMES:

        validate_browser_tool_args(name, args)

        return


    from math import isfinite

    schemas = {
        "analyze_website_seo": (
            {"html"}, {"base_url"}
        ),
        "check_website_accessibility": (
            {"html"}, set()
        ),
        "analyze_page_performance": (
            {"page_load_ms", "dom_content_loaded_ms"},
            {"resources"}
        ),
        "check_http_headers": (
            {"url", "headers"}, {"html"}
        )
    }

    if name not in schemas or not isinstance(args, dict):
        raise ValueError("Invalid website tool")

    required, optional = schemas[name]

    if not required.issubset(args):
        raise ValueError("Missing arguments")

    if not set(args).issubset(required | optional):
        raise ValueError("Unknown arguments")

    if "html" in args:
        if not isinstance(args["html"], str):
            raise ValueError("Invalid HTML")

        if args["html"] or name != "check_http_headers":
            validate_html(args["html"])

    for key in ("url", "base_url"):

        if key in args:

            value = args[key]

            if not isinstance(value, str) or len(value) > 2048:
                raise ValueError("Invalid URL")

            parsed = urlsplit(value)

            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
            ):
                raise ValueError("Invalid URL")

    def validate_number(value):

        if (
            type(value) not in (int, float)
            or not 0 <= value <= 10**12
            or not isfinite(value)
        ):
            raise ValueError("Invalid numeric value")

    for key in ("page_load_ms", "dom_content_loaded_ms"):

        if key in args:
            validate_number(args[key])

    resources = args.get("resources", [])

    if resources is not None:

        if not isinstance(resources, list) or len(resources) > 100:
            raise ValueError("Invalid resources")

        for resource in resources:

            if not isinstance(resource, dict):
                raise ValueError("Invalid resource")

            if set(resource) - {
                "name", "duration_ms", "transfer_size"
            }:
                raise ValueError("Unknown resource field")

            if "name" in resource:
                if (
                    not isinstance(resource["name"], str)
                    or len(resource["name"]) > 200
                ):
                    raise ValueError("Invalid resource name")

            for key in ("duration_ms", "transfer_size"):

                if resource.get(key) is not None:
                    validate_number(resource[key])

    if "headers" in args:

        headers = args["headers"]

        if not isinstance(headers, dict) or len(headers) > 100:
            raise ValueError("Invalid headers")

        if not all(
            isinstance(k, str) and isinstance(v, str)
            for k, v in headers.items()
        ):
            raise ValueError("Invalid header values")

        if sum(len(k) + len(v) for k, v in headers.items()) > 32000:
            raise ValueError("Header size limit exceeded")
