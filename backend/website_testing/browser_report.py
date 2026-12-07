class BrowserReportAnalyzer:

    @staticmethod
    def analyze(audit):

        findings = []
        devices = audit.get("devices", {})

        summary = {
            "devices_tested": len(devices),
            "devices_measured": 0,
            "layout_issues": 0,
            "javascript_errors": 0,
            "console_errors": 0,
            "console_warnings": 0,
            "network_errors": 0,
            "http_errors": 0,
            "blocked_requests": 0
        }

        def add(device, issue_type, severity, message, fix):

            findings.append({
                "device": device,
                "type": issue_type,
                "severity": severity,
                "message": message,
                "recommendation": fix
            })

        for device, data in devices.items():

            layout = data.get("layout", {})

            if layout and not data.get("navigation_error"):
                summary["devices_measured"] += 1

            if data.get("navigation_error"):

                add(
                    device,
                    "browser_navigation_incomplete",
                    "info",
                    data["navigation_error"],
                    "Review network restrictions and retest."
                )

            if layout.get("horizontal_overflow"):

                summary["layout_issues"] += 1

                add(
                    device,
                    "horizontal_overflow",
                    "medium",
                    (
                        f"Document width is "
                        f"{layout['document_width']}px, "
                        f"but viewport width is "
                        f"{layout['viewport_width']}px."
                    ),
                    (
                        "Review fixed widths, responsive CSS, "
                        "images and container overflow."
                    )
                )

            for error in data.get("javascript_errors", []):

                summary["javascript_errors"] += 1

                add(
                    device,
                    "javascript_error",
                    "medium",
                    error,
                    "Investigate JavaScript execution and dependencies."
                )

            for error in data.get("console_errors", []):

                summary["console_errors"] += 1

                add(
                    device,
                    "console_error",
                    "medium",
                    error,
                    "Review the browser console and reproduce the issue."
                )

            for warning in data.get("console_warnings", []):

                summary["console_warnings"] += 1

                add(
                    device,
                    "console_warning",
                    "info",
                    warning,
                    "Review the browser warning."
                )

            for error in data.get("network_errors", []):

                summary["network_errors"] += 1

                add(
                    device,
                    "network_request_failed",
                    "info",
                    f"{error['url']}: {error['error']}",
                    (
                        "Check resource availability and "
                        "testing network restrictions."
                    )
                )

            for error in data.get("http_errors", []):

                summary["http_errors"] += 1

                code = error["status_code"]

                add(
                    device,
                    "browser_http_error",
                    "medium" if code in (404, 410) or code >= 500 else "info",
                    f"{error['url']} returned HTTP {code}.",
                    "Review the HTTP response and verify the resource."
                )

            summary["blocked_requests"] += data.get(
                "blocked_requests", 0
            )

        return {
            "status": "partial" if devices else "not_tested",
            "mode": "restricted_live_browser",
            "summary": summary,
            "devices": devices,
            "issues": findings,
            "note": (
                "Restricted browser observations. "
                "Third-party resources and unsafe requests "
                "may be blocked. Error counts can overlap "
                "across devices. Manual verification required."
            )
        }


def attach_browser_results(report, audit):

    # SCREENSHOT_REPORT_INTEGRATION_V1

    from .screenshot_report import attach_screenshot_results

    attach_screenshot_results(report, audit)

    clean_audit = {
        **audit,
        "devices": {
            device: {
                key: value
                for key, value in data.items()
                if key != "screenshot"
            }
            for device, data in audit.get("devices", {}).items()
        }
    }

    result = BrowserReportAnalyzer.analyze(clean_audit)

    report["modules"]["responsive_ui"] = result

    performance = report["modules"]["performance"]

    performance["browser_metrics"] = {
        device: data.get("performance", {})
        for device, data in audit.get("devices", {}).items()
    }

    performance["browser_performance_tested"] = any(
        bool(metrics)
        for metrics in performance["browser_metrics"].values()
    )

    if performance["browser_performance_tested"]:

        performance["status"] = "partial"

        performance["note"] = (
            performance.get("note", "")
            + " | Restricted browser timing metrics collected."
        ).strip(" |")

    from .website_testing_service import WebsiteTestingService

    WebsiteTestingService.build_summary(report)

    return report
