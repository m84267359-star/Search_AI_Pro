import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup


class SecurityChecker:
    """Perform passive security configuration analysis."""

    def analyze(self, url, headers, html=""):

        headers = {
            str(key).lower(): str(value).strip()
            for key, value in headers.items()
        }

        issues = []
        https = urlsplit(url).scheme.lower() == "https"

        def add_issue(issue_type, severity, message, recommendation):
            issues.append({
                "type": issue_type,
                "severity": severity,
                "message": message,
                "recommendation": recommendation
            })

        # HTTPS

        if not https:
            add_issue(
                "https_not_used",
                "medium",
                "The supplied page URL does not use HTTPS.",
                "Configure HTTPS for the website."
            )

        # Content Security Policy

        csp = headers.get("content-security-policy", "")

        if not csp:
            add_issue(
                "missing_csp",
                "medium",
                "No enforcing CSP response header was found.",
                "Review and configure a suitable Content Security Policy."
            )

        # HSTS

        hsts = headers.get("strict-transport-security", "")

        if https:
            match = re.search(
                r"(?:^|;)\s*max-age\s*=\s*(\d+)\s*(?:;|$)",
                hsts,
                re.IGNORECASE
            )

            if not match or int(match.group(1)) == 0:
                add_issue(
                    "missing_or_inactive_hsts",
                    "medium",
                    "An active HSTS policy was not detected.",
                    "Review HSTS after confirming HTTPS compatibility."
                )

        # Clickjacking protection

        frame_options = headers.get(
            "x-frame-options", ""
        ).upper()

        frame_ancestors = bool(
            re.search(
                r"(?:^|;)\s*frame-ancestors\s+\S",
                csp,
                re.IGNORECASE
            )
        )

        if (
            frame_options not in ("DENY", "SAMEORIGIN")
            and not frame_ancestors
        ):
            add_issue(
                "missing_frame_protection",
                "medium",
                "No recognized framing protection was found.",
                "Review CSP frame-ancestors or X-Frame-Options."
            )

        # MIME sniffing

        if headers.get(
            "x-content-type-options", ""
        ).lower() != "nosniff":

            add_issue(
                "missing_nosniff",
                "low",
                "The nosniff header was not detected.",
                "Configure X-Content-Type-Options: nosniff."
            )

        # Referrer Policy

        if not headers.get("referrer-policy"):
            add_issue(
                "missing_referrer_policy",
                "info",
                "No explicit Referrer-Policy header was found.",
                "Review the required referrer privacy policy."
            )

        # Permissions Policy

        if not headers.get("permissions-policy"):
            add_issue(
                "missing_permissions_policy",
                "info",
                "No Permissions-Policy header was found.",
                "Review which browser features the website requires."
            )

        # Server information

        if headers.get("server") or headers.get("x-powered-by"):
            add_issue(
                "server_information_exposed",
                "info",
                "Server or framework information headers are present.",
                "Review whether unnecessary software details can be removed."
            )

        # Potential mixed content

        mixed_content = []

        if https and html:

            soup = BeautifulSoup(html, "html.parser")

            resource_tags = {
                "script": "src",
                "img": "src",
                "iframe": "src",
                "audio": "src",
                "video": "src",
                "source": "src",
                "embed": "src",
                "object": "data",
                "link": "href"
            }

            for tag in soup.find_all(list(resource_tags)):

                if tag.name == "link":
                    if "stylesheet" not in tag.get("rel", []):
                        continue

                attribute = resource_tags[tag.name]
                source = tag.get(attribute, "").strip()

                if not source:
                    continue

                try:
                    resolved = urljoin(url, source)
                    parsed = urlsplit(resolved)
                except ValueError:
                    continue

                if parsed.scheme.lower() == "http":

                    mixed_content.append({
                        "element": tag.name,
                        "url": resolved[:1000]
                    })

                if len(mixed_content) >= 100:
                    break

        if mixed_content:
            add_issue(
                "potential_mixed_content",
                "medium",
                f"{len(mixed_content)} insecure resource references found.",
                "Review HTTP resources and use HTTPS where supported."
            )

        summary = {
            "https": https,
            "csp_present": bool(csp),
            "hsts_present": bool(hsts),
            "frame_protection_present": (
                frame_options in ("DENY", "SAMEORIGIN")
                or frame_ancestors
            ),
            "mixed_content_count": len(mixed_content),
            "total_findings": len(issues),
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0
        }

        for issue in issues:
            summary[issue["severity"]] += 1

        return {
            "status": "completed",
            "mode": "passive_security_analysis",
            "summary": summary,
            "issues": issues,
            "mixed_content": mixed_content,
            "security_verified": False
        }
