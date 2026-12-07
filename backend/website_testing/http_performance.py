import math


class HTTPPerformanceTester:

    @staticmethod
    def analyze(response):

        metrics = {}

        keys = (
            "response_time_ms",
            "html_download_time_ms",
            "http_total_time_ms",
            "html_bytes",
            "status_code",
            "redirect_count"
        )

        for key in keys:

            value = response.get(key)

            if (
                type(value) in (int, float)
                and math.isfinite(value)
                and value >= 0
            ):
                metrics[key] = value

        issues = []

        response_time = metrics.get("response_time_ms")
        total_time = metrics.get("http_total_time_ms")
        html_bytes = metrics.get("html_bytes")

        if response_time is not None and response_time > 1500:

            issues.append({
                "type": "slow_http_response",
                "severity": "medium",
                "message": (
                    f"HTTP response took {response_time} ms."
                ),
                "recommendation": (
                    "Investigate server response time, "
                    "database queries and caching."
                ),
                "metric": response_time,
                "threshold": 1500
            })

        if total_time is not None and total_time > 3000:

            issues.append({
                "type": "slow_http_request",
                "severity": "medium",
                "message": (
                    f"HTTP request took {total_time} ms."
                ),
                "recommendation": (
                    "Investigate response generation "
                    "and HTML transfer time."
                ),
                "metric": total_time,
                "threshold": 3000
            })

        if html_bytes is not None and html_bytes > 500 * 1024:

            issues.append({
                "type": "large_html_document",
                "severity": "low",
                "message": (
                    f"HTML document size is "
                    f"{html_bytes / 1024:.2f} KB."
                ),
                "recommendation": (
                    "Reduce unnecessary HTML markup "
                    "and inline content."
                )
            })

        parts = []

        if response_time is not None:
            parts.append(
                f"HTTP response: {response_time:.2f} ms"
            )

        if "html_download_time_ms" in metrics:
            parts.append(
                f"HTML download: "
                f"{metrics['html_download_time_ms']:.2f} ms"
            )

        if total_time is not None:
            parts.append(
                f"HTTP request: {total_time:.2f} ms"
            )

        if html_bytes is not None:
            parts.append(
                f"HTML size: {html_bytes / 1024:.2f} KB"
            )

        if "redirect_count" in metrics:
            parts.append(
                f"Redirects: {metrics['redirect_count']}"
            )

        parts.append(
            "Single HTTP observation. Browser rendering "
            "and resource loading are not measured."
        )

        return {
            "status": "partial" if metrics else "not_tested",
            "mode": "live_http_performance",
            "metrics": metrics,
            "issues": issues,
            "note": " | ".join(parts),
            "browser_performance_tested": False
        }
