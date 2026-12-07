from math import isfinite

from .browser_manager import BrowserManager


class PerformanceTester:
    """Analyze measured website performance metrics."""

    PAGE_LOAD_LIMIT_MS = 3000
    DOM_LOAD_LIMIT_MS = 2000
    RESOURCE_LIMIT_MS = 1000
    RESOURCE_SIZE_LIMIT = 1024 * 1024
    TOTAL_SIZE_LIMIT = 5 * 1024 * 1024

    @staticmethod
    def valid_number(value):

        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and isfinite(value)
            and value >= 0
        )

    def analyze_metrics(self, metrics, mode="simulated"):

        issues = []

        page_load = metrics.get("page_load_ms")
        dom_load = metrics.get("dom_content_loaded_ms")

        resources = metrics.get("resources", [])

        if (
            self.valid_number(page_load)
            and page_load > self.PAGE_LOAD_LIMIT_MS
        ):

            issues.append({
                "type": "slow_page_load",
                "severity": "medium",
                "message": "Page loading exceeds the configured limit.",
                "evidence": {
                    "actual_ms": page_load,
                    "limit_ms": self.PAGE_LOAD_LIMIT_MS
                },
                "recommendation": (
                    "Review server response time, scripts, "
                    "images and caching."
                )
            })

        if (
            self.valid_number(dom_load)
            and dom_load > self.DOM_LOAD_LIMIT_MS
        ):

            issues.append({
                "type": "slow_dom_loading",
                "severity": "medium",
                "message": "DOM loading exceeds the configured limit.",
                "evidence": {
                    "actual_ms": dom_load,
                    "limit_ms": self.DOM_LOAD_LIMIT_MS
                },
                "recommendation": (
                    "Reduce blocking scripts and unnecessary "
                    "HTML complexity."
                )
            })

        total_bytes = 0
        unknown_sizes = 0
        slow_resources = 0

        for resource in resources:

            duration = resource.get("duration_ms")
            size = resource.get("transfer_size")

            name = str(
                resource.get("name", "Unknown resource")
            )[:500]

            if self.valid_number(size) and size > 0:
                total_bytes += size
            else:
                unknown_sizes += 1

            if (
                self.valid_number(duration)
                and duration > self.RESOURCE_LIMIT_MS
            ):

                slow_resources += 1

                issues.append({
                    "type": "slow_resource",
                    "severity": "medium",
                    "resource": name,
                    "message": "Resource loading is slow.",
                    "evidence": {
                        "duration_ms": duration,
                        "limit_ms": self.RESOURCE_LIMIT_MS
                    },
                    "recommendation": (
                        "Review resource caching, compression "
                        "and delivery."
                    )
                })

            if (
                self.valid_number(size)
                and size > self.RESOURCE_SIZE_LIMIT
            ):

                issues.append({
                    "type": "large_resource",
                    "severity": "low",
                    "resource": name,
                    "message": "Resource exceeds the size limit.",
                    "evidence": {
                        "size_bytes": size,
                        "limit_bytes": self.RESOURCE_SIZE_LIMIT
                    },
                    "recommendation": (
                        "Compress or optimize the resource."
                    )
                })

        if total_bytes > self.TOTAL_SIZE_LIMIT:

            issues.append({
                "type": "large_page_transfer",
                "severity": "medium",
                "message": "Measured resource transfer size is high.",
                "evidence": {
                    "total_bytes": total_bytes,
                    "limit_bytes": self.TOTAL_SIZE_LIMIT
                },
                "recommendation": (
                    "Reduce unnecessary assets and optimize "
                    "images, scripts and stylesheets."
                )
            })

        return {
            "status": "completed",
            "mode": mode,
            "summary": {
                "page_load_ms": page_load,
                "dom_content_loaded_ms": dom_load,
                "resource_count": len(resources),
                "slow_resources": slow_resources,
                "known_transfer_bytes": total_bytes,
                "unknown_or_zero_resource_sizes": unknown_sizes,
                "total_findings": len(issues),
                "medium": sum(
                    i["severity"] == "medium"
                    for i in issues
                ),
                "low": sum(
                    i["severity"] == "low"
                    for i in issues
                )
            },
            "issues": issues
        }

    def test_offline(self, html):

        with BrowserManager() as browser:

            result = browser.test_html(html)

        return {
            "status": "completed",
            "mode": "offline_test",
            "title": result["title"],
            "html_render_time_ms": result["load_time_ms"],
            "browser_launch_time_ms": result.get(
                "browser_launch_time_ms"
            ),
            "total_time_ms": result["total_time_ms"],
            "note": (
                "Offline rendering time is not live website "
                "network performance."
            )
        }
