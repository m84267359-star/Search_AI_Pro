from copy import deepcopy
from time import perf_counter

from .docker_browser_fetcher import (
    run_browser_audit,
    BrowserWorkerError
)

from .browser_report import attach_browser_results


def attach_live_browser_audit(report, progress=None):

    started = perf_counter()

    def emit(message):

        if callable(progress):
            progress(message)

    emit("Running browser testing and screenshots")

    # BROWSER_AVAILABILITY_REASON_V1

    from .docker_browser_fetcher import CONTROLLED_TARGETS
    from .html_fetcher import normalize_url

    try:

        target = normalize_url(report["website_url"])

        if target not in CONTROLLED_TARGETS:

            reason = (
                "Browser testing is currently limited to "
                "controlled test websites. "
                "Static HTTP analysis remains available."
            )

            report["browser_audit"] = {
                "status": "unavailable",
                "reason": reason
            }

            report["modules"]["responsive_ui"]["note"] = reason

            report["modules"]["screenshots"]["note"] = (
                "Screenshots were not captured because "
                "this URL is outside the browser allowlist."
            )

            report["browser_execution_time_ms"] = round(
                (perf_counter() - started) * 1000, 2
            )

            emit("Browser worker unavailable: " + reason)

            return report

        audit = run_browser_audit(
            report["website_url"]
        )

        candidate = deepcopy(report)

        attach_browser_results(
            candidate,
            audit
        )

        measured = candidate["modules"][
            "responsive_ui"
        ].get("summary", {}).get(
            "devices_measured", 0
        )

        if measured:

            candidate["live_website_tested"] = True

            candidate["mode"] = (
                "restricted_live_website_analysis"
            )

        candidate["browser_audit"] = {
            "status": "completed" if measured == 3 else "partial",
            "devices_measured": measured
        }

        report = candidate

        emit("Browser testing and screenshot processing finished")

    except BrowserWorkerError:

        report["browser_audit"] = {
            "status": "unavailable"
        }

        report["modules"]["responsive_ui"]["note"] = (
            "Isolated browser worker is unavailable."
        )

        report["modules"]["screenshots"]["note"] = (
            "Live screenshot capture unavailable."
        )

        emit("Browser worker unavailable")

    except Exception:

        report["browser_audit"] = {
            "status": "failed"
        }

        report["modules"]["responsive_ui"]["note"] = (
            "Browser testing results could not be processed."
        )

        emit("Browser audit failed")

    report["browser_execution_time_ms"] = round(
        (perf_counter() - started) * 1000,
        2
    )

    return report
