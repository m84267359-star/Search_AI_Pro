from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

from .link_checker import LinkChecker, select_probe_links
from .ui_tester import UITester
from .seo_tester import SEOTester
from .performance_tester import PerformanceTester
from .accessibility_tester import AccessibilityTester
from .security_checker import SecurityChecker
from .screenshot_tester import ScreenshotTester


class WebsiteTestingService:
    """Central service for website testing and report generation."""

    MAX_HTML_BYTES = 1024 * 1024

    def __init__(self):

        self.link_checker = LinkChecker()
        self.ui_tester = UITester()
        self.seo_tester = SEOTester()
        self.performance_tester = PerformanceTester()
        self.accessibility_tester = AccessibilityTester()
        self.security_checker = SecurityChecker()
        self.screenshot_tester = ScreenshotTester()

    def analyze_html(
        self,
        html,
        base_url,
        headers=None,
        performance_metrics=None, progress=None
    ):

        start = perf_counter()

        if not isinstance(html, str) or not html.strip():
            raise ValueError("HTML content is required.")

        if len(html.encode("utf-8")) > self.MAX_HTML_BYTES:
            raise ValueError("HTML size limit exceeded.")

        # WEBSITE_MODULE_PROGRESS_V2
        def emit(message):
            if callable(progress):
                progress(message)

        modules = {}

        emit('Extracting website links')
        modules["links"] = {
            "status": "extracted_only",
            "mode": "static_html_analysis",
            "summary": self.link_checker.extract_links(
                html,
                base_url
            ),
            "issues": [],
            "note": "HTTP link status has not been checked."
        }

        # LINK_COVERAGE_V2
        coverage = select_probe_links(html, base_url)
        coverage.pop("urls", None)
        modules["links"]["coverage"] = coverage

        emit('Analyzing website SEO')
        modules["seo"] = self.seo_tester.analyze(
            html,
            base_url=base_url
        )

        emit('Checking website accessibility')
        modules["accessibility"] = (
            self.accessibility_tester.analyze(html)
        )

        if headers is not None:

            emit("Checking available HTTP security headers")
            modules["security"] = (
                self.security_checker.analyze(
                    base_url,
                    headers,
                    html
                )
            )

        else:

            modules["security"] = {
                "status": "not_tested",
                "reason": "HTTP response headers unavailable.",
                "issues": []
            }

        if performance_metrics is not None:

            modules["performance"] = (
                self.performance_tester.analyze_metrics(
                    performance_metrics,
                    mode="supplied_metrics"
                )
            )

        else:

            modules["performance"] = {
                "status": "not_tested",
                "reason": "Performance metrics unavailable.",
                "issues": []
            }

        modules["responsive_ui"] = {
            "status": "not_tested",
            "issues": []
        }

        modules["screenshots"] = {
            "status": "not_tested",
            "issues": []
        }

        report = {
            "report_id": uuid4().hex,
            "website_url": base_url,
            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "status": "completed",
            "mode": "static_html_analysis",
            "modules": modules,
            "live_website_tested": False
        }

        self.build_summary(report)

        report["execution_time_ms"] = round(
            (perf_counter() - start) * 1000,
            2
        )

        return report

    def run_fixture(
        self,
        html,
        base_url,
        headers=None,
        performance_metrics=None,
        capture_screenshots=False
    ):
        """Run browser checks on trusted developer test HTML only."""

        start = perf_counter()

        report = self.analyze_html(
            html,
            base_url,
            headers=headers,
            performance_metrics=performance_metrics
        )

        report["mode"] = "offline_fixture_test"

        report["modules"]["responsive_ui"] = (
            self.ui_tester.test_responsive(html)
        )

        if capture_screenshots:

            report["modules"]["screenshots"] = (
                self.screenshot_tester.capture(html)
            )

        self.build_summary(report)

        report["execution_time_ms"] = round(
            (perf_counter() - start) * 1000,
            2
        )

        return report

    @staticmethod
    def build_summary(report):

        findings = []

        for module_name, module in report["modules"].items():

            for issue in module.get("issues", []):

                finding = {
                    **issue,
                    "module": module_name
                }

                findings.append(finding)

        summary = {
            "total_findings": len(findings),
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
            "modules_total": len(report["modules"]),
            "modules_completed": 0,
            "modules_partial": 0,
            "modules_not_tested": 0
        }

        for module in report["modules"].values():

            status = module.get("status")

            if status == "completed":
                summary["modules_completed"] += 1

            elif status == "not_tested":
                summary["modules_not_tested"] += 1

            else:
                summary["modules_partial"] += 1

        for finding in findings:

            severity = finding.get("severity", "info")

            if severity not in (
                "high", "medium", "low", "info"
            ):
                severity = "info"

            summary[severity] += 1

        report["summary"] = summary
        report["findings"] = findings

        # FINDING_GROUPS_V1

        groups = {}

        for index, finding in enumerate(findings, start=1):

            key = (
                finding.get("module"),
                finding.get("type"),
                finding.get("severity")
            )

            group = groups.setdefault(key, {
                "module": key[0],
                "type": key[1],
                "severity": key[2],
                "count": 0,
                "finding_ids": []
            })

            group["count"] += 1
            group["finding_ids"].append(f"F{index}")

        priority = {
            "high": 0,
            "medium": 1,
            "low": 2,
            "info": 3
        }

        report["finding_groups"] = sorted(
            groups.values(),
            key=lambda group: (
                priority.get(group["severity"], 4),
                -group["count"]
            )
        )

        report["summary"]["finding_group_count"] = len(groups)

        return report
