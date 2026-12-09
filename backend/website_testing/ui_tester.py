from time import perf_counter

from .browser_manager import BrowserManager


class UITester:
    """Analyze responsive layouts using trusted offline HTML."""

    DEVICES = {
        "desktop": {
            "width": 1440,
            "height": 900
        },
        "tablet": {
            "width": 768,
            "height": 1024
        },
        "mobile": {
            "width": 390,
            "height": 844
        }
    }

    def analyze_result(self, device, result):

        issues = []


        layout = result["layout"]

        if layout["horizontal_overflow"]:

            overflow = max(
                0,
                layout["document_width"]
                - layout["viewport_width"]
            )

            issues.append({
                "type": "horizontal_overflow",
                "severity": "medium",
                "device": device,
                "message": "Page exceeds viewport width.",
                "evidence": {
                    "viewport_width": layout["viewport_width"],
                    "document_width": layout["document_width"],
                    "overflow_pixels": overflow
                },
                "recommendation": (
                    "Review fixed-width elements and "
                    "responsive CSS breakpoints."
                )
            })

        for error in result.get("javascript_errors", []):

            issues.append({
                "type": "javascript_error",
                "severity": "medium",
                "device": device,
                "message": error,
                "recommendation": (
                    "Review the JavaScript error and "
                    "identify affected functionality."
                )
            })

        for error in result.get("console_errors", []):

            issues.append({
                "type": "console_error",
                "severity": "medium",
                "device": device,
                "message": error,
                "recommendation": (
                    "Investigate the browser console error."
                )
            })

        for warning in result.get("console_warnings", []):

            issues.append({
                "type": "console_warning",
                "severity": "low",
                "device": device,
                "message": warning,
                "recommendation": (
                    "Review browser compatibility and warnings."
                )
            })

        for request in result.get("failed_requests", []):

            issues.append({
                "type": "resource_request_blocked",
                "severity": "info",
                "device": device,
                "message": "Resource request failed or was blocked.",
                "evidence": request,
                "recommendation": (
                    "Verify the resource in an authorized "
                    "online testing environment."
                )
            })

        return issues

    def test_responsive(
        self,
        html,
        devices=None
    ):

        if devices is None:
            devices = list(self.DEVICES)

        if not devices:
            raise ValueError("Select at least one device.")

        devices = list(dict.fromkeys(devices))

        for device in devices:
            if device not in self.DEVICES:
                raise ValueError(
                    f"Unsupported device: {device}"
                )

        start = perf_counter()

        results = []
        all_issues = []

        with BrowserManager() as browser:

            for device in devices:

                size = self.DEVICES[device]

                result = browser.test_html(
                    html,
                    width=size["width"],
                    height=size["height"]
                )

                issues = self.analyze_result(
                    device,
                    result
                )

                all_issues.extend(issues)

                results.append({
                    "device": device,
                    "viewport": size.copy(),
                    "title": result["title"],
                    "load_time_ms": result["load_time_ms"],
                    "layout": result["layout"],
                    "issue_count": len(issues),
                    "issues": issues,
                    "status": (
                        "issues_found"
                        if any(
                            issue["severity"] != "info"
                            for issue in issues
                        )
                        else "passed"
                    )
                })

            browser_launches = browser.launch_count

        summary = {
            "devices_tested": len(results),
            "devices_passed": sum(
                r["status"] == "passed"
                for r in results
            ),
            "devices_with_issues": sum(
                r["status"] == "issues_found"
                for r in results
            ),
            "total_findings": len(all_issues),
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0
        }

        for issue in all_issues:
            summary[issue["severity"]] += 1

        return {
            "status": "completed",
            "mode": "offline_test",
            "summary": summary,
            "devices": results,
            "issues": all_issues,
            "browser_launches": browser_launches,
            "total_time_ms": round(
                (perf_counter() - start) * 1000,
                2
            )
        }
