from services.live_progress import publish_progress
from urllib.parse import urlsplit
from time import perf_counter

from flask import jsonify, request, Response
from flask_login import login_required, current_user
from werkzeug.exceptions import RequestEntityTooLarge

from database.website_testing_migration import report_session
from .website_testing_service import WebsiteTestingService
from .html_fetcher import HTMLFetchError
from .docker_fetcher import fetch_html
from .ai_analysis import attach_ai_analysis
from .http_performance import HTTPPerformanceTester
from .link_report import attach_link_results


def register_website_testing_routes(
    app,
    csrf_required,
    limiter,
    ai_model=None
):

    def user_id():
        return int(current_user.id)

    @app.post("/api/website-testing/run")
    @login_required
    @csrf_required
    @limiter.limit("5 per minute")
    def website_testing_run():

        # WEBSITE_LIVE_PROGRESS_V2
        publish_progress("Validating website URL")
        request.max_content_length = 256 * 1024

        try:
            data = request.get_json(silent=True)

        except RequestEntityTooLarge:
            return jsonify(
                error="Request size limit exceeded"
            ), 413

        if not isinstance(data, dict):
            return jsonify(error="Invalid request"), 400

        if (
            "url" not in data
            or not set(data).issubset({"browser_audit", 
                "url", "html", "check_links",
                "ai_analysis"
            })
        ):
            return jsonify(
                error="Enter a URL with optional HTML"
            ), 400

        url = data.get("url")
        html = data.get("html")

        if not isinstance(url, str):
            return jsonify(error="Invalid URL"), 400

        url = url.strip()

        if (
            not url
            or len(url) > 2048
            or any(c.isspace() or ord(c) < 32 for c in url)
            or "\\" in url
        ):
            return jsonify(error="Invalid URL"), 400

        if "://" not in url:
            url = "https://" + url

        try:
            parsed = urlsplit(url)
            url = parsed._replace(fragment="").geturl()
            parsed = urlsplit(url)

            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("Invalid URL")

            parsed.port

        except ValueError:
            return jsonify(
                error="Invalid URL or unsupported URL parameters"
            ), 400

        # AUTOMATIC_HTML_FETCH_V1

        automatic = "html" not in data

        browser_requested = data.get("browser_audit", False)

        if type(browser_requested) is not bool:

            return jsonify(
                error="Invalid browser testing option"
            ), 400

        if browser_requested and not automatic:

            return jsonify(
                error="Browser testing requires URL mode"
            ), 400

        enable_ai = data.get("ai_analysis", False)

        if type(enable_ai) is not bool:
            return jsonify(
                error="Invalid AI analysis option"
            ), 400

        if not automatic and data.get("check_links"):
            return jsonify(
                error="Link verification requires URL mode"
            ), 400

        check_links = data.get("check_links", False)

        if type(check_links) is not bool:
            return jsonify(error="Invalid testing option"), 400
        fetched = None
        started = perf_counter()

        if automatic:

            if request.remote_addr not in ("127.0.0.1", "::1"):
                return jsonify(
                    error="Automatic fetching is local development only"
                ), 403

            try:
                publish_progress("Fetching website HTML")
                fetched = fetch_html(url, check_links=check_links)
                publish_progress("Website response received")
                html = fetched["html"]
                url = fetched["url"]

            except HTMLFetchError as exc:
                return jsonify(error=str(exc)), 400

        if not isinstance(html, str) or not html.strip():
            return jsonify(error="HTML content is required"), 400

        limit = 1024 * 1024 if automatic else 100000

        if len(html.encode("utf-8")) > limit:
            return jsonify(error="HTML size limit exceeded"), 413

        try:

            publish_progress("Preparing website analysis")
            service = WebsiteTestingService()

            report = service.analyze_html(
                html,
                base_url=url,
                headers=fetched["headers"] if fetched else None, progress=publish_progress
            )

            if automatic:
                report["mode"] = "live_http_static_analysis"
                report["source_fetched_live"] = True
                report["http_status"] = fetched["status_code"]
                report["http_response_time_ms"] = fetched["response_time_ms"]
                report["html_bytes"] = fetched["html_bytes"]

                # HTTP_PERFORMANCE_REPORT_V1

                publish_progress("Analyzing HTTP performance")
                report["modules"]["performance"] = (
                    HTTPPerformanceTester.analyze(fetched)
                )

                service.build_summary(report)

                report["execution_time_ms"] = round(
                    (perf_counter() - started) * 1000, 2
                )

            # LINK_REPORT_INTEGRATION_V1

            if automatic and check_links:
                attach_link_results(
                    report,
                    fetched["link_observations"]
                )
                service.build_summary(report)

            # WEBSITE_AI_ANALYSIS_V1

            # WEBSITE_BROWSER_API_V1

            if automatic and browser_requested:

                from .browser_integration import attach_live_browser_audit

                report = attach_live_browser_audit(
                    report,
                    progress=publish_progress
                )
            else:
                report["browser_audit"] = {
                    "status": "disabled"
                }

            if enable_ai:

                publish_progress("Generating Gemini AI recommendations")
                attach_ai_analysis(report, ai_model)

                report["execution_time_ms"] = round(
                    (perf_counter() - started) * 1000,
                    2
                )

            else:

                report["ai_analysis"] = {
                    "status": "disabled",
                    "recommendations": []
                }

            publish_progress("Saving website testing report")
            with report_session() as db:

                db.save_report(
                    user_id(),
                    report
                )

                saved_report = db.get_report(
                    user_id(),
                    report["report_id"]
                )

        except ValueError:
            return jsonify(
                error="Unable to process report"
            ), 400

        publish_progress("Website testing report saved successfully")
        return jsonify(saved_report), 201


    @app.get("/api/website-testing/history")
    @login_required
    @limiter.limit("30 per minute")
    def website_testing_history():

        with report_session(read_only=True) as db:

            history = db.list_reports(
                user_id(),
                limit=50
            )

        return jsonify(history=history)


    @app.get("/api/website-testing/history/<report_id>")
    @login_required
    @limiter.limit("30 per minute")
    def website_testing_detail(report_id):

        try:

            with report_session(read_only=True) as db:

                report = db.get_report(
                    user_id(),
                    report_id
                )

        except ValueError:
            return jsonify(error="Invalid report ID"), 400

        if report is None:
            return jsonify(error="Report not found"), 404

        return jsonify(report)


    @app.delete("/api/website-testing/history/<report_id>")
    @login_required
    @csrf_required
    @limiter.limit("10 per minute")
    def website_testing_delete(report_id):

        try:

            with report_session() as db:

                deleted = db.delete_report(
                    user_id(),
                    report_id
                )

        except ValueError:
            return jsonify(error="Invalid report ID"), 400

        if not deleted:
            return jsonify(error="Report not found"), 404

        return jsonify(ok=True)


    @app.get("/api/website-testing/statistics")
    @login_required
    @limiter.limit("30 per minute")
    def website_testing_statistics():

        with report_session(read_only=True) as db:

            stats = db.get_statistics(
                user_id()
            )

        return jsonify(stats)


    # WEBSITE_SCREENSHOT_API_V1

    @app.get(
        "/api/website-testing/history/<report_id>/screenshot/<device>"
    )
    @login_required
    @limiter.limit("60 per minute")
    def website_testing_screenshot(report_id, device):

        import base64

        from .screenshot_report import DEVICES, validate_image

        if device not in DEVICES:
            return jsonify(error="Invalid device"), 400

        try:

            with report_session(read_only=True) as db:

                report = db.get_report(
                    user_id(),
                    report_id
                )

        except ValueError:
            return jsonify(error="Invalid report ID"), 400

        if report is None:
            return jsonify(error="Report not found"), 404

        screenshot = (
            report.get("modules", {})
            .get("screenshots", {})
            .get("screenshots", {})
            .get(device)
        )

        if not screenshot:
            return jsonify(error="Screenshot not found"), 404

        screenshot = validate_image(
            {
                **screenshot,
                "status": "captured"
            },
            device
        )

        if screenshot is None:
            return jsonify(error="Invalid screenshot"), 404

        raw = base64.b64decode(
            screenshot["image_base64"],
            validate=True
        )

        response = Response(
            raw,
            mimetype="image/jpeg"
        )

        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"

        return response


    # WEBSITE_PDF_DOWNLOAD_V1

    @app.get(
        "/api/website-testing/history/<report_id>/pdf"
    )
    @login_required
    @limiter.limit("5 per minute")
    def website_testing_pdf(report_id):

        from io import BytesIO
        from flask import send_file
        from .report_generator import WebsiteReportGenerator

        try:

            with report_session(read_only=True) as db:

                report = db.get_report(
                    user_id(),
                    report_id
                )

        except ValueError:

            return jsonify(
                error="Invalid report ID"
            ), 400

        if report is None:

            return jsonify(
                error="Report not found"
            ), 404

        try:

            generator = WebsiteReportGenerator()

            pdf = generator.generate(report)

        except Exception:

            return jsonify(
                error="Unable to generate PDF report"
            ), 500

        response = send_file(
            BytesIO(pdf),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=(
                f"Agentic_Nexus_Website_Report_{report_id[:12]}.pdf"
            ),
            conditional=False,
            max_age=0
        )

        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"

        return response


    # WEBSITE_TELEGRAM_DELIVERY_V1

    @app.get(
        "/api/website-testing/history/<report_id>/telegram"
    )
    @login_required
    @limiter.limit("30 per minute")
    def website_telegram_status(report_id):

        from .telegram_delivery import delivery_status

        try:

            return jsonify(
                delivery_status(user_id(), report_id)
            )

        except ValueError:
            return jsonify(error="Report not found"), 404

        except Exception:
            return jsonify(
                error="Telegram report delivery unavailable"
            ), 503


    @app.post(
        "/api/website-testing/history/<report_id>/telegram"
    )
    @login_required
    @csrf_required
    @limiter.limit("5 per hour")
    def website_telegram_send(report_id):

        from .telegram_delivery import send_report
        from notifications.telegram_service import TelegramError

        request.max_content_length = 4096

        data = request.get_json(silent=True)

        if (
            not isinstance(data, dict)
            or set(data) != {"confirmed"}
            or data.get("confirmed") is not True
        ):
            return jsonify(
                error="Telegram delivery confirmation required"
            ), 400

        try:

            result = send_report(
                user_id(),
                report_id
            )

            return jsonify(result)

        except ValueError as exc:

            return jsonify(error=str(exc)), 400

        except TelegramError as exc:

            return jsonify(error=str(exc)), 502

        except Exception:

            return jsonify(
                error="Telegram report delivery unavailable"
            ), 503
