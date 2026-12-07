from urllib.parse import urlsplit


def attach_link_results(report, observations):

    if not isinstance(observations, list) or len(observations) > 6:
        raise ValueError("Invalid link observations.")

    summary = {
        "attempted": 0,
        "working": 0,
        "broken": 0,
        "redirects": 0,
        "restricted": 0,
        "server_errors": 0,
        "rate_limited": 0,
        "unverified": 0
    }

    issues = []
    checked_links = []

    base = urlsplit(report["website_url"])

    for observation in observations:

        if not isinstance(observation, dict):
            raise ValueError("Invalid observation.")

        url = observation.get("url")
        code = observation.get("status_code")
        method = observation.get("verification_method")

        if not isinstance(url, str) or len(url) > 2048:
            raise ValueError("Invalid link URL.")

        parsed = urlsplit(url)

        if (
            parsed.scheme != "https"
            or parsed.hostname != base.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 443)
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Invalid link destination.")

        if code is not None and (
            type(code) is not int or not 100 <= code <= 599
        ):
            raise ValueError("Invalid HTTP status.")

        summary["attempted"] += 1

        if code is None:
            category = "unverified"

        elif 200 <= code <= 299:
            category = "working"

        elif 300 <= code <= 399:
            category = "redirects"

        elif code in (401, 403):
            category = "restricted"

        elif code == 429:
            category = "rate_limited"

        elif code in (404, 410) and method == "GET":
            category = "broken"

            issues.append({
                "type": "broken_link",
                "severity": "medium",
                "message": f"{url} returned HTTP {code} on GET.",
                "recommendation": "Correct or replace this link.",
                "url": url,
                "status_code": code
            })

        elif 500 <= code <= 599:
            category = "server_errors"

            issues.append({
                "type": "link_server_error",
                "severity": "medium",
                "message": f"{url} returned HTTP {code}.",
                "recommendation": "Investigate the server response and retest.",
                "url": url,
                "status_code": code
            })

        else:
            category = "unverified"

        summary[category] += 1

        checked_links.append({
            "url": url,
            "status_code": code,
            "method": method,
            "result": category
        })

    module = report["modules"]["links"]

    module.update({
        "status": "partial" if checked_links else "extracted_only",
        "mode": "bounded_live_http_check",
        "verification_summary": summary,
        "checked_links": checked_links,
        "issues": issues,
        "note": (
            f"{summary['attempted']} internal links attempted; "
            f"{summary['working']} working; "
            f"{summary['broken']} broken; "
            f"{summary['server_errors']} server errors. "
            "Maximum 6 links. External links and redirect "
            "destinations are not tested."
        )
    })

    # LINK_COVERAGE_REPORT_V2
    # NEXUS_LINK_FAILURE_REPORT_V1
    reason_labels = {
        "tls_error": "TLS connection or certificate error",
        "timeout": "Link request timed out",
        "network_error": "Network connection failed",
        "policy_or_validation_error": "Network policy or URL validation blocked the request",
        "request_failed": "Link request failed"
    }
    reasons = []
    for observation, checked in zip(observations, checked_links):
        if checked["status_code"] is None:
            code = observation.get("failure_reason")
            label = reason_labels.get(code) if isinstance(code, str) else None
            if label:
                checked["failure_reason"] = label
                reasons.append(label)
    if reasons:
        module["note"] += " Unverified link: " + "; ".join(dict.fromkeys(reasons)) + "."

    coverage = module.get("coverage")
    if isinstance(coverage, dict):
        coverage["attempted"] = summary["attempted"]
        coverage["unchecked_eligible"] = max(0, coverage.get("eligible", 0) - summary["attempted"])
        module["note"] += (
            f" {coverage.get('discovered', 0)} anchor links scanned; "
            f"{coverage.get('eligible', 0)} unique eligible URLs; "
            f"{coverage.get('excluded', 0)} excluded anchor links; "
            f"{coverage['unchecked_eligible']} eligible URLs not attempted."
        )

    return report
