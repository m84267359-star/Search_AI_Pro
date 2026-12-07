import os
from urllib.parse import urlsplit

from .html_fetcher import normalize_url
from .live_screenshot import LiveScreenshotCapture


class LiveBrowserAudit:

    DEVICES = {
        "desktop": {"width": 1440, "height": 900},
        "tablet": {"width": 768, "height": 1024},
        "mobile": {"width": 390, "height": 844}
    }

    MAX_EVENTS = 30
    MAX_REQUESTS = 50

    @staticmethod
    def clean_text(value):

        return "".join(
            c for c in str(value)
            if c.isprintable()
        )[:500]

    @staticmethod
    def clean_url(value):

        parsed = urlsplit(value)

        return parsed._replace(
            query="",
            fragment=""
        ).geturl()[:2048]

    def run(self, url):

        if os.getenv("NEXUS_BROWSER_WORKER_ENABLED") != "1":
            raise RuntimeError(
                "Live browser worker is not enabled."
            )

        proxy = os.getenv("NEXUS_BROWSER_EGRESS_PROXY")

        if not proxy:
            raise RuntimeError(
                "Restricted browser network proxy is required."
            )

        from playwright.sync_api import sync_playwright

        url = normalize_url(url)

        results = {}

        with sync_playwright() as playwright:

            browser = playwright.chromium.launch(
                headless=True,
                chromium_sandbox=True,
                proxy={"server": proxy}
            )

            try:

                for device, viewport in self.DEVICES.items():

                    results[device] = self.test_device(
                        browser,
                        url,
                        viewport
                    )

            finally:
                browser.close()

        return {
            "mode": "restricted_live_browser",
            "devices": results
        }

    def test_device(self, browser, url, viewport):

        javascript_errors = []
        console_errors = []
        console_warnings = []
        network_errors = []
        http_errors = []

        blocked = set()
        request_count = 0
        blocked_count = 0

        target = urlsplit(url)

        def append_event(collection, value):

            if len(collection) < self.MAX_EVENTS:
                collection.append(value)

        context = browser.new_context(
            viewport=viewport,
            service_workers="block",
            accept_downloads=False,
            ignore_https_errors=False,
            is_mobile=viewport["width"] == 390,
            has_touch=viewport["width"] == 390
        )

        context.set_default_timeout(5000)
        context.set_default_navigation_timeout(10000)

        def handle_route(route):

            nonlocal request_count, blocked_count

            request = route.request
            request_count += 1

            parsed = urlsplit(request.url)

            try:

                allowed = (
                    request.method in ("GET", "HEAD")
                    and parsed.scheme == "https"
                    and parsed.hostname == target.hostname
                    and parsed.port in (None, 443)
                    and parsed.username is None
                    and parsed.password is None
                    and request_count <= self.MAX_REQUESTS
                    and request.resource_type in (
                        "document", "stylesheet", "script",
                        "image", "font", "xhr", "fetch"
                    )
                )

            except ValueError:
                allowed = False

            if not allowed:

                blocked.add(request)
                blocked_count += 1

                route.abort("blockedbyclient")
                return

            route.continue_()

        context.route("**/*", handle_route)

        context.route_web_socket(
            "**/*",
            lambda websocket: websocket.close()
        )

        page = context.new_page()

        context.on(
            "page",
            lambda popup: popup.close()
            if popup != page else None
        )

        def on_console(message):

            if message.type == "error":

                append_event(
                    console_errors,
                    self.clean_text(message.text)
                )

            elif message.type == "warning":

                append_event(
                    console_warnings,
                    self.clean_text(message.text)
                )

        def on_page_error(error):

            append_event(
                javascript_errors,
                self.clean_text(error)
            )

        def on_request_failed(request):

            if request in blocked:
                return

            append_event(network_errors, {
                "url": self.clean_url(request.url),
                "error": self.clean_text(request.failure),
                "resource_type": request.resource_type
            })

        def on_response(response):

            if response.status >= 400:

                append_event(http_errors, {
                    "url": self.clean_url(response.url),
                    "status_code": response.status
                })

        page.on("console", on_console)
        page.on("pageerror", on_page_error)
        page.on("requestfailed", on_request_failed)
        page.on("response", on_response)

        layout = {}
        performance = {}
        navigation_error = None
        screenshot = {
            "status": "not_captured"
        }

        try:

            page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=10000
            )

            page.wait_for_timeout(1000)

            if urlsplit(page.url).hostname != target.hostname:
                raise RuntimeError(
                    "Unexpected navigation destination."
                )

            layout = page.evaluate("""
                () => ({
                    viewport_width:
                        document.documentElement.clientWidth,

                    document_width:
                        document.documentElement.scrollWidth,

                    horizontal_overflow:
                        document.documentElement.scrollWidth >
                        document.documentElement.clientWidth + 2
                })
            """)

            performance = page.evaluate("""
                () => {
                    const nav =
                        performance.getEntriesByType(
                            'navigation'
                        )[0];

                    if (!nav) return {};

                    return {
                        dom_content_loaded_ms:
                            nav.domContentLoadedEventEnd,

                        page_load_ms:
                            nav.loadEventEnd || null,

                        resource_count:
                            performance.getEntriesByType(
                                'resource'
                            ).length
                    };
                }
            """)

        except Exception:

            navigation_error = (
                "Browser navigation or measurement incomplete."
            )

        finally:

            # LIVE_SCREENSHOT_CAPTURE_V1

            try:

                if not navigation_error:

                    screenshot = LiveScreenshotCapture.capture(
                        page,
                        viewport
                    )

            finally:
                context.close()

        return {
            "viewport": viewport,
            "screenshot": screenshot,
            "layout": layout,
            "performance": performance,
            "javascript_errors": javascript_errors,
            "console_errors": console_errors,
            "console_warnings": console_warnings,
            "network_errors": network_errors,
            "http_errors": http_errors,
            "request_count": request_count,
            "blocked_requests": blocked_count,
            "navigation_error": navigation_error
        }
